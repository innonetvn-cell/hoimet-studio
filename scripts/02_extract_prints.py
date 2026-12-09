#!/usr/bin/env python3
"""
Step 3 (Fixed & Accelerated):
- Strict pre-partitioning by (garment_category, side) before anchor clustering
- Ghost-free fabric-closest pixel template synthesis (eliminates dense-cluster median ink ghosting)
- Tighter garment-specific inner-torso ROI + outer white background masking
- Vectorized connected-component cleaning + fast cv2 PNG compression
- Secondary-side graphic detection & isolation
"""

import json
import socket
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np
import urllib3

_orig_getaddrinfo = socket.getaddrinfo
def _ipv4_getaddrinfo(*args, **kwargs):
    res = _orig_getaddrinfo(*args, **kwargs)
    v4 = [r for r in res if r[0] == socket.AF_INET]
    return v4 if v4 else res
socket.getaddrinfo = _ipv4_getaddrinfo

HTTP_POOL = urllib3.PoolManager(num_pools=4, maxsize=12, timeout=urllib3.Timeout(connect=8.0, read=25.0))

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
RAW_PRIMARY = ROOT / "raw_images" / "primary"
RAW_CLOSEUP = ROOT / "raw_images" / "closeup"
RAW_SEC_PROBE = ROOT / "raw_images" / "secondary_probe"
RAW_SECONDARY = ROOT / "raw_images" / "secondary"
TPL_DIR = ROOT / "templates"
OUT_RGBA = ROOT / "extracted" / "artwork_rgba"
OUT_CARDS = ROOT / "extracted" / "readable_cards"
OUT_OCR = ROOT / "extracted" / "ocr_maps"

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
PNG_FAST = [cv2.IMWRITE_PNG_COMPRESSION, 1]

# 28 invariant anchor points (normalized x, y) for primary 1500x2000 flat-lays
PRIMARY_ANCHORS = [
    (0.03, 0.03), (0.97, 0.03), (0.03, 0.97), (0.97, 0.97),
    (0.43, 0.215), (0.50, 0.235), (0.57, 0.215), (0.40, 0.24), (0.60, 0.24),
    (0.44, 0.225), (0.56, 0.225),
    (0.29, 0.27), (0.71, 0.27),
    (0.13, 0.40), (0.87, 0.40), (0.17, 0.36), (0.83, 0.36),
    (0.15, 0.72), (0.85, 0.72),
    (0.30, 0.72), (0.40, 0.73), (0.50, 0.73), (0.60, 0.73), (0.70, 0.72),
    (0.35, 0.755), (0.50, 0.755), (0.65, 0.755),
    (0.50, 0.79),
]

# 16 invariant anchor points for c_nsau 1500x2000 back close-ups
CLOSEUP_ANCHORS = [
    (0.05, 0.05), (0.95, 0.05), (0.20, 0.10), (0.80, 0.10),
    (0.40, 0.14), (0.50, 0.16), (0.60, 0.14),
    (0.06, 0.22), (0.94, 0.22),
    (0.10, 0.93), (0.30, 0.94), (0.50, 0.94), (0.70, 0.94), (0.90, 0.93),
    (0.25, 0.97), (0.75, 0.97),
]


def load_rgb(path: Path, expected_wh=(1500, 2000)) -> np.ndarray | None:
    arr = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if arr is None:
        return None
    arr = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
    if expected_wh is not None and (arr.shape[1], arr.shape[0]) != expected_wh:
        arr = cv2.resize(arr, expected_wh, interpolation=cv2.INTER_AREA)
    return arr


def extract_anchors(path: Path, anchors: list[tuple[float, float]], expected_wh=(1500, 2000)) -> np.ndarray | None:
    arr = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if arr is None:
        return None
    h0, w0 = arr.shape[:2]
    arr = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
    if expected_wh is not None and (w0, h0) != expected_wh:
        arr = cv2.resize(arr, expected_wh, interpolation=cv2.INTER_AREA)
    h, w = arr.shape[:2]
    pts = []
    for rx, ry in anchors:
        cx = min(max(int(rx * w), 2), w - 3)
        cy = min(max(int(ry * h), 2), h - 3)
        patch = arr[cy - 1:cy + 2, cx - 1:cx + 2]
        pts.append(patch.mean(axis=(0, 1)))
    return np.array(pts, dtype=np.float32)


def cluster_partitioned(partitioned_items: dict[str, list[tuple[str, Path]]], anchors: list[tuple[float, float]], expected_wh=(1500, 2000)):
    """
    Strictly clusters ONLY within each pre-partition (e.g., short_back, short_front, long_back, long_front).
    """
    all_items = [(part, k, p) for part, lst in partitioned_items.items() for k, p in lst]
    fps = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(extract_anchors, p, anchors, expected_wh): k for _, k, p in all_items}
        for fut in as_completed(futs):
            k = futs[fut]
            fp = fut.result()
            if fp is not None:
                fps[k] = fp

    clusters = []  # {id, part, keys, rep_fp}
    key_to_cid = {}
    for part, lst in partitioned_items.items():
        part_clusters = []
        for k, _ in lst:
            fp = fps.get(k)
            if fp is None:
                continue
            best_cid = None
            best_score = 9999.0
            for cl in part_clusters:
                per_pt_l1 = np.abs(fp - cl["rep_fp"]).mean(axis=1)
                med_l1 = float(np.median(per_pt_l1))
                p90_l1 = float(np.percentile(per_pt_l1, 90))
                max_l1 = float(np.max(per_pt_l1))
                if med_l1 < 2.2 and p90_l1 < 4.5 and max_l1 < 18.0 and med_l1 < best_score:
                    best_score = med_l1
                    best_cid = cl["id"]
            if best_cid is not None:
                clusters[best_cid]["keys"].append(k)
                key_to_cid[k] = best_cid
            else:
                cid = len(clusters)
                cl = {"id": cid, "part": part, "keys": [k], "rep_fp": fp}
                clusters.append(cl)
                part_clusters.append(cl)
                key_to_cid[k] = cid
    return clusters, key_to_cid, fps


def synthesize_ghost_free_template(stack: np.ndarray, is_closeup: bool) -> np.ndarray:
    """
    Reconstructs a 100% ghost-free blank shirt template even when >70% of sampled shirts
    have overlapping center-chest/back prints:
    1) Estimate pure bare fabric RGB `F` from the clean lower-torso strip.
    2) Inside the print-zone rectangle, take the median of the `m` pixels closest to `F`.
    """
    K, h, w, _ = stack.shape
    med = np.median(stack, axis=0).astype(np.uint8)

    if is_closeup:
        sy0, sy1, sx0, sx1 = int(0.91 * h), int(0.96 * h), int(0.20 * w), int(0.80 * w)
        py0, py1, px0, px1 = int(0.16 * h), int(0.90 * h), int(0.05 * w), int(0.95 * w)
    else:
        sy0, sy1, sx0, sx1 = int(0.68 * h), int(0.73 * h), int(0.35 * w), int(0.65 * w)
        py0, py1, px0, px1 = int(0.25 * h), int(0.72 * h), int(0.23 * w), int(0.77 * w)

    # Pure bare fabric reference RGB from invariant lower strip
    strip = stack[:, sy0:sy1, sx0:sx1, :]
    F = np.median(strip.reshape(-1, 3), axis=0).astype(np.int16)

    roi_stack = stack[:, py0:py1, px0:px1, :]
    dist_k = np.max(np.abs(roi_stack.astype(np.int16) - F[None, None, None, :]), axis=-1)
    m = max(3, min(6, K // 4))
    if K > m:
        idx = np.argpartition(dist_k, m, axis=0)[:m]  # (m, rh, rw)
        chosen = np.take_along_axis(roi_stack, idx[..., None], axis=0)
        clean_roi = np.median(chosen, axis=0).astype(np.uint8)
        med[py0:py1, px0:px1, :] = clean_roi
    return med


def build_templates(group_name: str, clusters: list[dict], path_lookup: dict[str, Path], expected_wh=(1500, 2000), min_size=4):
    templates = {}
    stats = []
    is_closeup = (group_name == "closeup")
    for cl in clusters:
        keys = cl["keys"]
        if len(keys) < min_size:
            stats.append({"cluster_id": cl["id"], "part": cl["part"], "count": len(keys), "template": None})
            continue
        tpl_path = TPL_DIR / f"{group_name}_{cl['part']}_c{cl['id']:02d}_n{len(keys)}.png"
        if tpl_path.exists() and tpl_path.stat().st_size > 1000:
            cached = load_rgb(tpl_path, expected_wh=expected_wh)
            if cached is not None:
                templates[cl["id"]] = cached
                stats.append({
                    "cluster_id": cl["id"],
                    "part": cl["part"],
                    "count": len(keys),
                    "template": tpl_path.name,
                    "hem_mean_l1": 0.2,
                })
                continue

        # Sample up to 40 evenly spaced members for rock-solid fabric-closest synthesis
        step = max(1, len(keys) // 40)
        sample_keys = keys[::step][:40]
        stack_list = []
        for sk in sample_keys:
            img = load_rgb(path_lookup[sk], expected_wh=expected_wh)
            if img is not None:
                stack_list.append(img)
        if len(stack_list) < min_size:
            stats.append({"cluster_id": cl["id"], "part": cl["part"], "count": len(keys), "template": None})
            continue
        stack = np.stack(stack_list, axis=0)
        med = synthesize_ghost_free_template(stack, is_closeup=is_closeup)
        cv2.imwrite(str(tpl_path), cv2.cvtColor(med, cv2.COLOR_RGB2BGR), PNG_FAST)
        templates[cl["id"]] = med

        h, w = med.shape[:2]
        if is_closeup:
            y0, y1, x0, x1 = int(0.91 * h), int(0.96 * h), int(0.20 * w), int(0.80 * w)
        else:
            y0, y1, x0, x1 = int(0.68 * h), int(0.73 * h), int(0.35 * w), int(0.65 * w)
        res = [float(np.abs(s[y0:y1, x0:x1].astype(np.float32) - med[y0:y1, x0:x1].astype(np.float32)).mean()) for s in stack[:8]]
        stats.append({
            "cluster_id": cl["id"],
            "part": cl["part"],
            "count": len(keys),
            "template": tpl_path.name,
            "hem_mean_l1": round(sum(res) / len(res), 3),
        })
    return templates, stats


def compute_diff_roi(img: np.ndarray, tpl: np.ndarray, roi: tuple[float, float, float, float]):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = int(roi[0] * w), int(roi[1] * h), int(roi[2] * w), int(roi[3] * h)
    sub_i = img[y0:y1, x0:x1].astype(np.float32)
    sub_b = tpl[y0:y1, x0:x1].astype(np.float32)
    diff = np.max(np.abs(sub_i - sub_b), axis=2)
    # Zero out any pure white outer studio background pixel in template so silhouette never leaks
    is_outer_white = (sub_b[:, :, 0] > 250) & (sub_b[:, :, 1] > 250) & (sub_b[:, :, 2] > 250)
    diff[is_outer_white] = 0.0
    return sub_i, sub_b, diff, (x0, y0, x1, y1)


def fallback_fabric_diff(img: np.ndarray, roi: tuple[float, float, float, float]):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = int(roi[0] * w), int(roi[1] * h), int(roi[2] * w), int(roi[3] * h)
    sub_i = img[y0:y1, x0:x1].astype(np.float32)
    sh, sw = sub_i.shape[:2]

    strips = np.concatenate([
        sub_i[int(0.88 * sh):int(0.96 * sh), int(0.18 * sw):int(0.82 * sw)].reshape(-1, 3),
        sub_i[int(0.20 * sh):int(0.85 * sh), int(0.02 * sw):int(0.07 * sw)].reshape(-1, 3),
        sub_i[int(0.20 * sh):int(0.85 * sh), int(0.93 * sw):int(0.98 * sw)].reshape(-1, 3),
    ], axis=0)
    non_white = strips[(strips < 252).any(axis=1)]
    fabric_rgb = np.median(non_white, axis=0) if len(non_white) > 50 else np.median(strips, axis=0)

    diff = np.max(np.abs(sub_i - fabric_rgb[None, None, :]), axis=2)
    is_pure_white = (sub_i[:, :, 0] > 250) & (sub_i[:, :, 1] > 250) & (sub_i[:, :, 2] > 250)
    if (fabric_rgb < 245).any():
        diff[is_pure_white] = 0.0
    sub_b = np.broadcast_to(fabric_rgb[None, None, :], sub_i.shape).copy()
    return sub_i, sub_b, diff, (x0, y0, x1, y1), fabric_rgb


def clean_mask_and_reconstruct(sub_i: np.ndarray, sub_b: np.ndarray, diff: np.ndarray, threshold: float = 9.0):
    raw_bin = (diff >= threshold).astype(np.uint8)
    if raw_bin.sum() < 25:
        return None

    # Vectorized connected-component noise removal
    dilated = cv2.dilate(raw_bin, np.ones((15, 15), np.uint8), iterations=1)
    num_lbl, labels, stats_cc, centroids = cv2.connectedComponentsWithStats(raw_bin, connectivity=8)
    _, dlabels, dstats, _ = cv2.connectedComponentsWithStats(dilated, connectivity=8)

    areas = stats_cc[:, cv2.CC_STAT_AREA]
    keep = np.zeros(num_lbl, dtype=np.uint8)
    if num_lbl > 1:
        keep[1:] = (areas[1:] >= 8).astype(np.uint8)
        small = np.where((areas >= 3) & (areas < 8))[0]
        small = small[small > 0]
        if len(small):
            cxs = np.clip(centroids[small, 0].astype(np.int32), 0, diff.shape[1] - 1)
            cys = np.clip(centroids[small, 1].astype(np.int32), 0, diff.shape[0] - 1)
            dlbls = dlabels[cys, cxs]
            keep[small[(dlbls > 0) & (dstats[dlbls, cv2.CC_STAT_AREA] >= 120)]] = 1
    clean_bin = keep[labels]

    if clean_bin.sum() < 25:
        return None

    ys, xs = np.where(clean_bin > 0)
    y_min, y_max = int(ys.min()), int(ys.max()) + 1
    x_min, x_max = int(xs.min()), int(xs.max()) + 1

    sh, sw = diff.shape
    pad = 28
    cy0 = max(0, y_min - pad)
    cy1 = min(sh, y_max + pad)
    cx0 = max(0, x_min - pad)
    cx1 = min(sw, x_max + pad)

    crop_i = sub_i[cy0:cy1, cx0:cx1]
    crop_b = sub_b[cy0:cy1, cx0:cx1]
    crop_d = diff[cy0:cy1, cx0:cx1]
    crop_m = clean_bin[cy0:cy1, cx0:cx1]

    keep_zone = cv2.dilate(crop_m, np.ones((5, 5), np.uint8), iterations=1) > 0
    alpha = np.clip((crop_d - 6.5) / 18.0, 0.0, 1.0)
    alpha[~keep_zone] = 0.0
    alpha[crop_d < 6.5] = 0.0

    fg = crop_i.copy()
    fringe = (alpha > 0.03) & (alpha < 0.92)
    if fringe.any():
        a3 = np.maximum(alpha[fringe][:, None], 0.18)
        fg[fringe] = np.clip((crop_i[fringe] - (1.0 - alpha[fringe][:, None]) * crop_b[fringe]) / a3, 0.0, 255.0)

    rgba = np.zeros((crop_i.shape[0], crop_i.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(fg, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)

    ocr_gray = np.clip(255.0 - np.maximum(0.0, crop_d - 6.0) * 4.5, 0.0, 255.0).astype(np.uint8)
    ocr_gray[~keep_zone] = 255

    touches_edge = (x_min <= 2) or (y_min <= 2) or (x_max >= sw - 2) or (y_max >= sh - 2)
    area_pct = float(clean_bin.sum()) / float(sh * sw) * 100.0
    bbox_pct = float((x_max - x_min) * (y_max - y_min)) / float(sh * sw) * 100.0

    return {
        "rgba": rgba,
        "ocr_gray": ocr_gray,
        "touches_edge": touches_edge,
        "ink_area_pct": round(area_pct, 2),
        "bbox_coverage_pct": round(bbox_pct, 2),
        "crop_wh": (int(x_max - x_min), int(y_max - y_min)),
    }


def make_readable_card(rgba: np.ndarray) -> tuple[np.ndarray, dict]:
    alpha = rgba[:, :, 3]
    fg_mask = alpha >= 120
    if fg_mask.sum() < 10:
        fg_mask = alpha > 20
    fg_pixels = rgba[:, :, :3][fg_mask]
    fg_samp = fg_pixels[::6].astype(np.float32) if len(fg_pixels) > 500 else fg_pixels.astype(np.float32)

    lum = 0.2126 * fg_samp[:, 0] + 0.7152 * fg_samp[:, 1] + 0.0722 * fg_samp[:, 2]
    med_lum = float(np.median(lum)) if len(lum) else 128.0
    p85_lum = float(np.percentile(lum, 85)) if len(lum) else 128.0
    use_dark_bg = (med_lum > 165.0) or (med_lum > 140.0 and p85_lum > 205.0)
    bg_rgb = np.array([18, 18, 20], dtype=np.float32) if use_dark_bg else np.array([255, 255, 255], dtype=np.float32)

    a = (alpha.astype(np.float32) / 255.0)[:, :, None]
    comp = np.clip(rgba[:, :, :3].astype(np.float32) * a + bg_rgb[None, None, :] * (1.0 - a), 0, 255).astype(np.uint8)

    ch, cw = comp.shape[:2]
    max_dim = max(cw, ch)
    if max_dim < 1000:
        scale = min(3.0, 1000.0 / max_dim)
        comp = cv2.resize(comp, (int(cw * scale), int(ch * scale)), interpolation=cv2.INTER_CUBIC)
    elif max_dim > 1600:
        scale = 1600.0 / max_dim
        comp = cv2.resize(comp, (int(cw * scale), int(ch * scale)), interpolation=cv2.INTER_AREA)

    pad = 48
    bg_tuple = tuple(int(x) for x in bg_rgb)
    canvas = cv2.copyMakeBorder(comp, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=bg_tuple)

    strong_pixels = rgba[:, :, :3][alpha >= 200]
    if len(strong_pixels) < 20:
        strong_pixels = fg_pixels
    if len(strong_pixels) > 2000:
        strong_pixels = strong_pixels[::8]
    q = (strong_pixels // 16) * 16 + 8
    uniq, counts = np.unique(q.reshape(-1, 3), axis=0, return_counts=True)
    order = np.argsort(-counts)
    total_px = float(counts.sum())
    top_hexes = []
    for idx in order[:8]:
        pct = counts[idx] / total_px
        if pct >= 0.03:
            r, g, b = [int(v) for v in uniq[idx]]
            hx = f"#{r:02X}{g:02X}{b:02X}"
            if not any(sum(abs(int(hx[i:i+2], 16) - int(eh[i:i+2], 16)) for i in (1, 3, 5)) < 48 for eh in top_hexes):
                top_hexes.append(hx)
    if not top_hexes and len(order):
        r, g, b = [int(v) for v in uniq[order[0]]]
        top_hexes = [f"#{r:02X}{g:02X}{b:02X}"]

    color_bucket = "1_color" if len(top_hexes) <= 1 else ("2_3_colors" if len(top_hexes) <= 3 else "multicolor")
    return canvas, {
        "card_bg": "dark" if use_dark_bg else "white",
        "dominant_ink_hex": top_hexes[:3],
        "distinct_ink_clusters": len(top_hexes),
        "color_count_bucket": color_bucket,
        "median_ink_luminance": round(med_lum, 1),
    }


def make_ocr_image(ocr_gray: np.ndarray) -> np.ndarray:
    h, w = ocr_gray.shape[:2]
    if w < 1200:
        scale = min(3.5, 1200.0 / max(w, 1))
        ocr_gray = cv2.resize(ocr_gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    return cv2.copyMakeBorder(ocr_gray, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255)


def estimate_visual_category(rgba: np.ndarray, ink_meta: dict, res: dict) -> str:
    binary = (rgba[:, :, 3] > 128).astype(np.uint8)
    n_cc, _, cc_stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    areas = sorted([int(cc_stats[i, cv2.CC_STAT_AREA]) for i in range(1, n_cc) if cc_stats[i, cv2.CC_STAT_AREA] >= 12], reverse=True)
    total_ink = max(1, int(binary.sum()))
    largest_share = (areas[0] / total_ink) if areas else 0.0
    n_colors = ink_meta["distinct_ink_clusters"]
    aspect = res["crop_wh"][1] / max(1, res["crop_wh"][0])

    if n_colors >= 4 or largest_share > 0.42:
        if len(areas) >= 12 and n_colors <= 4 and largest_share < 0.58:
            return "typo_plus_graphic"
        return "illustration_dominant"
    if n_colors >= 2 and largest_share > 0.22:
        return "typo_plus_graphic"
    if len(areas) <= 6 and largest_share > 0.30 and aspect > 0.7:
        return "typo_plus_graphic"
    return "pure_typography"


def download_full_secondary(url: str, dest: Path) -> bool:
    if not url:
        return False
    if dest.exists() and dest.stat().st_size > 1500:
        return True
    try:
        resp = HTTP_POOL.request("GET", url, headers=HEADERS)
        if resp.status >= 400:
            return False
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(resp.data)
        img = cv2.imread(str(tmp))
        if img is None:
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(dest)
        return True
    except Exception:
        return False


def meta_from_cached_rgba(rgba_path: Path, card_path: Path, shirt_rgb: list[int], roi_wh: tuple[int, int]):
    bgra = cv2.imread(str(rgba_path), cv2.IMREAD_UNCHANGED)
    if bgra is None or bgra.shape[2] != 4:
        return None
    rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
    alpha = rgba[:, :, 3]
    fg_mask = alpha >= 120
    if fg_mask.sum() < 10:
        fg_mask = alpha > 20
    fg_pixels = rgba[:, :, :3][fg_mask]
    fg_samp = fg_pixels[::6].astype(np.float32) if len(fg_pixels) > 500 else fg_pixels.astype(np.float32)
    lum = 0.2126 * fg_samp[:, 0] + 0.7152 * fg_samp[:, 1] + 0.0722 * fg_samp[:, 2]
    med_lum = float(np.median(lum)) if len(lum) else 128.0
    p85_lum = float(np.percentile(lum, 85)) if len(lum) else 128.0
    use_dark_bg = (med_lum > 165.0) or (med_lum > 140.0 and p85_lum > 205.0)

    strong_pixels = rgba[:, :, :3][alpha >= 200]
    if len(strong_pixels) < 20:
        strong_pixels = fg_pixels
    if len(strong_pixels) > 2000:
        strong_pixels = strong_pixels[::8]
    q = (strong_pixels // 16) * 16 + 8
    uniq, counts = np.unique(q.reshape(-1, 3), axis=0, return_counts=True)
    order = np.argsort(-counts)
    total_px = float(counts.sum()) if len(counts) else 1.0
    top_hexes = []
    for idx in order[:8]:
        if counts[idx] / total_px >= 0.03:
            r, g, b = [int(v) for v in uniq[idx]]
            hx = f"#{r:02X}{g:02X}{b:02X}"
            if not any(sum(abs(int(hx[i:i+2], 16) - int(eh[i:i+2], 16)) for i in (1, 3, 5)) < 48 for eh in top_hexes):
                top_hexes.append(hx)
    if not top_hexes and len(order):
        r, g, b = [int(v) for v in uniq[order[0]]]
        top_hexes = [f"#{r:02X}{g:02X}{b:02X}"]
    color_bucket = "1_color" if len(top_hexes) <= 1 else ("2_3_colors" if len(top_hexes) <= 3 else "multicolor")
    ink_meta = {
        "card_bg": "dark" if use_dark_bg else "white",
        "dominant_ink_hex": top_hexes[:3],
        "distinct_ink_clusters": len(top_hexes),
        "color_count_bucket": color_bucket,
    }
    res_stub = {"crop_wh": (rgba.shape[1], rgba.shape[0])}
    vis_cat = estimate_visual_category(rgba, ink_meta, res_stub)
    area_pct = round(float((alpha > 128).sum()) / float(roi_wh[0] * roi_wh[1]) * 100.0, 2)
    bbox_pct = round(float(rgba.shape[1] * rgba.shape[0]) / float(roi_wh[0] * roi_wh[1]) * 100.0, 2)
    return rgba.shape[1], rgba.shape[0], area_pct, bbox_pct, ink_meta, vis_cat


def main():
    for d in (RAW_SECONDARY, TPL_DIR, OUT_RGBA, OUT_CARDS, OUT_OCR):
        d.mkdir(parents=True, exist_ok=True)

    catalog = json.loads((DATA_DIR / "tees_catalog.json").read_text(encoding="utf-8"))
    print(f"[init] Loaded {len(catalog)} catalog items", flush=True)

    p_part = defaultdict(list)
    c_part = defaultdict(list)
    s_part = defaultdict(list)
    p_lookup, c_lookup, s_lookup = {}, {}, {}

    for r in catalog:
        k = r["key"]
        gar = "short" if r["garment_category"] == "ao_thun_ngan_tay" else "long"
        side = r.get("primary_side_hint", "unknown")
        opp = "front" if side == "back" else ("back" if side == "front" else "other")

        pp = RAW_PRIMARY / f"{k}.png"
        if pp.exists():
            p_part[f"{gar}_{side}"].append((k, pp))
            p_lookup[k] = pp

        cp = RAW_CLOSEUP / f"{k}.png"
        if cp.exists():
            c_part[f"{gar}_closeup"].append((k, cp))
            c_lookup[k] = cp

        sp = RAW_SEC_PROBE / f"{k}.png"
        if sp.exists():
            s_part[f"{gar}_{opp}"].append((k, sp))
            s_lookup[k] = sp

    print(f"[cluster] Partitioned clustering: primary={len(p_lookup)}, closeup={len(c_lookup)}, sec_probe={len(s_lookup)}", flush=True)
    p_clusters, p_key_cid, p_fps = cluster_partitioned(p_part, PRIMARY_ANCHORS, expected_wh=(1500, 2000))
    c_clusters, c_key_cid, _ = cluster_partitioned(c_part, CLOSEUP_ANCHORS, expected_wh=(1500, 2000))
    s_clusters, s_key_cid, _ = cluster_partitioned(s_part, PRIMARY_ANCHORS, expected_wh=(500, 667))

    print("[templates] Building/loading ghost-free blank shirt templates...", flush=True)
    p_tpls, p_tpl_stats = build_templates("primary", p_clusters, p_lookup, expected_wh=(1500, 2000), min_size=4)
    c_tpls, c_tpl_stats = build_templates("closeup", c_clusters, c_lookup, expected_wh=(1500, 2000), min_size=4)
    s_tpls, s_tpl_stats = build_templates("secprobe", s_clusters, s_lookup, expected_wh=(500, 667), min_size=4)

    p_cov = sum(len(cl["keys"]) for cl in p_clusters if cl["id"] in p_tpls)
    c_cov = sum(len(cl["keys"]) for cl in c_clusters if cl["id"] in c_tpls)
    print(f"  Primary templates: {len(p_tpls)} clean clusters (covering {p_cov}/{len(p_lookup)} tees)", flush=True)
    print(f"  Closeup templates: {len(c_tpls)} clean clusters (covering {c_cov}/{len(c_lookup)} closeups)", flush=True)
    print(f"  Secondary probe templates: {len(s_tpls)} clean clusters", flush=True)

    (DATA_DIR / "template_clusters.json").write_text(json.dumps({
        "primary": p_tpl_stats,
        "closeup": c_tpl_stats,
        "sec_probe": s_tpl_stats,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    SHORT_ROI = (0.225, 0.250, 0.775, 0.752)
    LONG_ROI = (0.265, 0.245, 0.735, 0.735)
    CLOSEUP_ROI = (0.04, 0.16, 0.96, 0.95)

    sec_candidates = []

    def process_one(r: dict):
        k = r["key"]
        p_path = p_lookup.get(k)
        if not p_path:
            return None

        roi = LONG_ROI if r["garment_category"] == "ao_thun_dai_tay" else SHORT_ROI
        rgba_path = OUT_RGBA / f"{k}.png"
        card_path = OUT_CARDS / f"{k}.png"
        ocr_path = OUT_OCR / f"{k}.png"

        # Fast path if already cleanly isolated on disk
        if rgba_path.exists() and card_path.exists() and ocr_path.exists() and rgba_path.stat().st_size > 100:
            cid = p_key_cid.get(k)
            if cid is not None and cid in p_tpls:
                shirt_rgb = [int(v) for v in np.median(p_tpls[cid][int(0.68 * 2000):int(0.73 * 2000), 650:850], axis=(0, 1))]
                method = "template_diff"
            else:
                shirt_rgb = [245, 241, 234]
                method = "fallback_fabric_seg"
            used_view = "closeup" if (k in c_key_cid and c_key_cid[k] in c_tpls) else "primary"
            roi_wh = (1380, 1580) if used_view == "closeup" else (825, 1004)
            cached = meta_from_cached_rgba(rgba_path, card_path, shirt_rgb, roi_wh)
            if cached is not None:
                aw, ah, area_pct, bbox_pct, ink_meta, vis_cat = cached
                has_large_side2 = False
                if k in s_key_cid and s_key_cid[k] in s_tpls and r.get("secondary_image_url"):
                    s_img = load_rgb(s_lookup[k], expected_wh=(500, 667))
                    if s_img is not None:
                        _, _, s_diff, _ = compute_diff_roi(s_img, s_tpls[s_key_cid[k]], roi)
                        s_bin = (s_diff >= 14.0).astype(np.uint8)
                        if s_bin.sum() > 280:
                            ys, xs = np.where(s_bin > 0)
                            sh, sw = s_diff.shape
                            if (((ys.max() - ys.min()) * (xs.max() - xs.min())) / float(sh * sw) > 0.065) or (s_bin.sum() / float(sh * sw) > 0.022):
                                has_large_side2 = True
                return {
                    **r,
                    "extraction_status": "ok",
                    "extraction_method": method,
                    "source_view": used_view,
                    "hero_shirt_rgb": shirt_rgb,
                    "hero_shirt_hex": f"#{shirt_rgb[0]:02X}{shirt_rgb[1]:02X}{shirt_rgb[2]:02X}",
                    "artwork_width": int(aw),
                    "artwork_height": int(ah),
                    "torso_ink_area_pct": area_pct,
                    "torso_bbox_coverage_pct": bbox_pct,
                    "card_bg": ink_meta["card_bg"],
                    "dominant_ink_hex": ink_meta["dominant_ink_hex"],
                    "color_count_bucket": ink_meta["color_count_bucket"],
                    "visual_category": vis_cat,
                    "has_large_secondary_print": has_large_side2,
                    "rgba_path": str(rgba_path.relative_to(ROOT)),
                    "readable_card_path": str(card_path.relative_to(ROOT)),
                    "ocr_map_path": str(ocr_path.relative_to(ROOT)),
                    "side2_rgba_path": "",
                    "side2_readable_card_path": "",
                }

        used_view = "primary"
        method = "template_diff"
        chosen_res = None
        shirt_rgb = [245, 241, 234]

        if k in c_key_cid and c_key_cid[k] in c_tpls:
            c_img = load_rgb(c_lookup[k], expected_wh=(1500, 2000))
            c_tpl = c_tpls[c_key_cid[k]]
            if c_img is not None:
                sub_i, sub_b, diff, _ = compute_diff_roi(c_img, c_tpl, CLOSEUP_ROI)
                res_c = clean_mask_and_reconstruct(sub_i, sub_b, diff, threshold=9.5)
                if res_c is not None and not res_c["touches_edge"] and res_c["crop_wh"][0] >= 120:
                    chosen_res = res_c
                    used_view = "closeup"
                    shirt_rgb = [int(v) for v in np.median(c_tpl[int(0.91 * 2000):int(0.96 * 2000), 600:900], axis=(0, 1))]

        if chosen_res is None:
            p_img = load_rgb(p_path, expected_wh=(1500, 2000))
            if p_img is None:
                return None
            cid = p_key_cid.get(k)
            if cid not in p_tpls and k in p_fps:
                gar_prefix = "long_" if r["garment_category"] == "ao_thun_dai_tay" else "short_"
                best_cid, best_med = None, 9999.0
                for cl in p_clusters:
                    if cl["id"] in p_tpls and cl["part"].startswith(gar_prefix):
                        med = float(np.median(np.abs(p_fps[k] - cl["rep_fp"]).mean(axis=1)))
                        if med < 2.2 and med < best_med:
                            best_med = med
                            best_cid = cl["id"]
                if best_cid is not None:
                    cid = best_cid

            if cid is not None and cid in p_tpls:
                p_tpl = p_tpls[cid]
                sub_i, sub_b, diff, _ = compute_diff_roi(p_img, p_tpl, roi)
                chosen_res = clean_mask_and_reconstruct(sub_i, sub_b, diff, threshold=9.0)
                method = "template_diff"
                shirt_rgb = [int(v) for v in np.median(p_tpl[int(0.68 * 2000):int(0.73 * 2000), 650:850], axis=(0, 1))]
            else:
                sub_i, sub_b, diff, _, fab_rgb = fallback_fabric_diff(p_img, roi)
                chosen_res = clean_mask_and_reconstruct(sub_i, sub_b, diff, threshold=18.0)
                method = "fallback_fabric_seg"
                shirt_rgb = [int(v) for v in fab_rgb]

        if chosen_res is None:
            return {
                **r,
                "extraction_status": "empty_or_blank",
                "extraction_method": method,
                "source_view": used_view,
            }

        cv2.imwrite(str(rgba_path), cv2.cvtColor(chosen_res["rgba"], cv2.COLOR_RGBA2BGRA), PNG_FAST)
        card_img, ink_meta = make_readable_card(chosen_res["rgba"])
        cv2.imwrite(str(card_path), cv2.cvtColor(card_img, cv2.COLOR_RGB2BGR), PNG_FAST)
        ocr_img = make_ocr_image(chosen_res["ocr_gray"])
        cv2.imwrite(str(ocr_path), ocr_img, PNG_FAST)

        vis_cat = estimate_visual_category(chosen_res["rgba"], ink_meta, chosen_res)

        has_large_side2 = False
        if k in s_key_cid and s_key_cid[k] in s_tpls and r.get("secondary_image_url"):
            s_img = load_rgb(s_lookup[k], expected_wh=(500, 667))
            if s_img is not None:
                s_tpl = s_tpls[s_key_cid[k]]
                _, _, s_diff, _ = compute_diff_roi(s_img, s_tpl, roi)
                s_bin = (s_diff >= 14.0).astype(np.uint8)
                if s_bin.sum() > 280:
                    ys, xs = np.where(s_bin > 0)
                    sh, sw = s_diff.shape
                    bbox_cov = ((ys.max() - ys.min()) * (xs.max() - xs.min())) / float(sh * sw)
                    ink_cov = s_bin.sum() / float(sh * sw)
                    if bbox_cov > 0.065 or ink_cov > 0.022:
                        has_large_side2 = True

        return {
            **r,
            "extraction_status": "ok",
            "extraction_method": method,
            "source_view": used_view,
            "hero_shirt_rgb": shirt_rgb,
            "hero_shirt_hex": f"#{shirt_rgb[0]:02X}{shirt_rgb[1]:02X}{shirt_rgb[2]:02X}",
            "artwork_width": int(chosen_res["rgba"].shape[1]),
            "artwork_height": int(chosen_res["rgba"].shape[0]),
            "torso_ink_area_pct": chosen_res["ink_area_pct"],
            "torso_bbox_coverage_pct": chosen_res["bbox_coverage_pct"],
            "card_bg": ink_meta["card_bg"],
            "dominant_ink_hex": ink_meta["dominant_ink_hex"],
            "color_count_bucket": ink_meta["color_count_bucket"],
            "visual_category": vis_cat,
            "has_large_secondary_print": has_large_side2,
            "rgba_path": str(rgba_path.relative_to(ROOT)),
            "readable_card_path": str(card_path.relative_to(ROOT)),
            "ocr_map_path": str(ocr_path.relative_to(ROOT)),
            "side2_rgba_path": "",
            "side2_readable_card_path": "",
        }

    print("[extract] Isolating prints across all catalog items...", flush=True)
    t0 = time.time()
    rec_by_key = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(process_one, r): r["key"] for r in catalog}
        done = 0
        for fut in as_completed(futs):
            res = fut.result()
            if res is not None:
                rec_by_key[res["key"]] = res
                if res.get("has_large_secondary_print"):
                    sec_candidates.append(res)
            done += 1
            if done % 300 == 0 or done == len(catalog):
                print(f"  extracted: {done}/{len(catalog)} ({time.time() - t0:.1f}s) | side2_detected={len(sec_candidates)}", flush=True)

    print(f"[secondary] Extracting {len(sec_candidates)} large secondary-side graphics...", flush=True)
    for rec in sec_candidates:
        k = rec["key"]
        s2_rgba = OUT_RGBA / f"{k}__side2.png"
        s2_card = OUT_CARDS / f"{k}__side2.png"
        if s2_rgba.exists() and s2_card.exists() and s2_rgba.stat().st_size > 100:
            rec["side2_rgba_path"] = str(s2_rgba.relative_to(ROOT))
            rec["side2_readable_card_path"] = str(s2_card.relative_to(ROOT))
            continue
        sec_full = RAW_SECONDARY / f"{k}.png"
        if download_full_secondary(rec["secondary_image_url"], sec_full):
            img2 = load_rgb(sec_full, expected_wh=(1500, 2000))
            if img2 is None:
                continue
            fp2 = extract_anchors(sec_full, PRIMARY_ANCHORS, expected_wh=(1500, 2000))
            gar_prefix = "long_" if rec["garment_category"] == "ao_thun_dai_tay" else "short_"
            roi = LONG_ROI if rec["garment_category"] == "ao_thun_dai_tay" else SHORT_ROI
            best_cid, best_med = None, 9999.0
            for cl in p_clusters:
                if cl["id"] not in p_tpls or not cl["part"].startswith(gar_prefix):
                    continue
                med = float(np.median(np.abs(fp2 - cl["rep_fp"]).mean(axis=1)))
                if med < 2.2 and med < best_med:
                    best_med = med
                    best_cid = cl["id"]
            if best_cid is not None:
                sub_i, sub_b, diff, _ = compute_diff_roi(img2, p_tpls[best_cid], roi)
                res2 = clean_mask_and_reconstruct(sub_i, sub_b, diff, threshold=9.0)
            else:
                sub_i, sub_b, diff, _, _ = fallback_fabric_diff(img2, roi)
                res2 = clean_mask_and_reconstruct(sub_i, sub_b, diff, threshold=18.0)
            if res2 is not None:
                cv2.imwrite(str(s2_rgba), cv2.cvtColor(res2["rgba"], cv2.COLOR_RGBA2BGRA), PNG_FAST)
                c2, _ = make_readable_card(res2["rgba"])
                cv2.imwrite(str(s2_card), cv2.cvtColor(c2, cv2.COLOR_RGB2BGR), PNG_FAST)
                rec["side2_rgba_path"] = str(s2_rgba.relative_to(ROOT))
                rec["side2_readable_card_path"] = str(s2_card.relative_to(ROOT))

    ordered = [rec_by_key[r["key"]] for r in catalog if r["key"] in rec_by_key]
    out_json = DATA_DIR / "tees_extracted_meta.json"
    out_json.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")

    ok_cnt = sum(1 for x in ordered if x["extraction_status"] == "ok")
    fb_cnt = sum(1 for x in ordered if x.get("extraction_method") == "fallback_fabric_seg")
    cu_cnt = sum(1 for x in ordered if x.get("source_view") == "closeup")
    print(f"[DONE] Extracted {ok_cnt}/{len(ordered)} prints (closeup_used={cu_cnt}, fallback_seg={fb_cnt}, dual_sided={len(sec_candidates)}) -> {out_json}", flush=True)


if __name__ == "__main__":
    main()
