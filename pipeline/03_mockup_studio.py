#!/usr/bin/env python3
"""
Step 5.4: Automated Multi-Colorway Mockup Studio
- Builds clean blank flat-lay templates in pipeline/templates_blank/ from Step 3 synthesized templates
  (and cleanly heals any tiny residual chest/collar logo zone so templates are 100% blank).
- Composites 300 DPI RGBA artworks onto short-sleeve & long-sleeve shirts with realistic fabric shading.
- Generates hero mockup (1500x2000), close-up detail shot (1500x2000), and 4-colorway lookbook card.
"""

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
TPL_SRC = ROOT / "templates"
TPL_BLANK = ROOT / "pipeline" / "templates_blank"
FONT_BOLD = ROOT / "pipeline" / "fonts" / "Be_Vietnam_Pro_normal_700.ttf"
FONT_MED = ROOT / "pipeline" / "fonts" / "Be_Vietnam_Pro_normal_500.ttf"
BRAND_CONFIG_PATH = ROOT / "pipeline" / "brand_config.json"


def load_brand_display() -> str:
    if BRAND_CONFIG_PATH.exists():
        cfg = json.loads(BRAND_CONFIG_PATH.read_text(encoding="utf-8"))
        return cfg.get("display_name", "LIVAY.STUDIO")
    return "LIVAY.STUDIO"


def slug_color(c: str) -> str:
    s = c.replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()


def clean_template_residual_logos(tpl_rgb: np.ndarray, side: str) -> np.ndarray:
    """
    If multiple products in a template cluster happened to share a tiny @hoimet mark at the exact same spot,
    heal only small localized high-variance/ink anomalies in the neck/chest mark zone using neighboring fabric.
    """
    out = tpl_rgb.copy()
    h, w = out.shape[:2]
    # Sample clean reference fabric strip from torso mid-lower region
    ref_patch = out[int(0.60 * h):int(0.68 * h), int(0.40 * w):int(0.60 * w)]
    med_fab = np.median(ref_patch, axis=(0, 1))

    if side == "back":
        # Tiny back neck mark zone: x in [0.43, 0.57], y in [0.275, 0.34]
        y0, y1, x0, x1 = int(0.275 * h), int(0.345 * h), int(0.42 * w), int(0.58 * w)
    else:
        # Tiny front left-chest mark zone: x in [0.58, 0.75], y in [0.30, 0.40]
        y0, y1, x0, x1 = int(0.30 * h), int(0.40 * h), int(0.58 * w), int(0.76 * w)

    roi = out[y0:y1, x0:x1].astype(np.float32)
    diff = np.max(np.abs(roi - med_fab[None, None, :]), axis=2)
    # Only inpaint pixels that clearly differ from surrounding fabric (>14 RGB diff)
    anom = (diff > 14.0).astype(np.uint8) * 255
    if anom.sum() > 0:
        anom = cv2.dilate(anom, np.ones((7, 7), np.uint8), iterations=1)
        bgr = cv2.cvtColor(out[y0:y1, x0:x1], cv2.COLOR_RGB2BGR)
        healed = cv2.inpaint(bgr, anom, 5, cv2.INPAINT_TELEA)
        out[y0:y1, x0:x1] = cv2.cvtColor(healed, cv2.COLOR_BGR2RGB)
    return out


CANONICAL_COLOR_RGB = {
    "Kem": np.array([244, 240, 234], dtype=np.float32),
    "Trắng": np.array([233, 233, 233], dtype=np.float32),
    "Đen": np.array([20, 20, 20], dtype=np.float32),
    "Navy": np.array([10, 25, 53], dtype=np.float32),
    "Đỏ": np.array([116, 1, 26], dtype=np.float32),
    "Ghi": np.array([67, 67, 67], dtype=np.float32),
    "Hồng": np.array([254, 208, 208], dtype=np.float32),
    "Vàng": np.array([255, 238, 187], dtype=np.float32),
}


def classify_fabric_color(rgb: np.ndarray) -> str:
    return min(CANONICAL_COLOR_RGB.items(), key=lambda kv: float(np.linalg.norm(rgb - kv[1])))[0]


def build_blank_templates_from_clusters(force: bool = False) -> dict:
    TPL_BLANK.mkdir(parents=True, exist_ok=True)
    index_path = TPL_BLANK / "templates_index.json"
    if index_path.exists() and not force:
        return json.loads(index_path.read_text(encoding="utf-8"))

    # Remove stale files when rebuilding
    for old_f in TPL_BLANK.glob("*.png"):
        old_f.unlink()

    candidates = {}
    for p in sorted(TPL_SRC.glob("primary_*.png")):
        m = re.match(r"primary_(short|long)_(back|front)_c\d+_n(\d+)\.png", p.name)
        if not m:
            continue
        garment = "ao_thun_dai_tay" if m.group(1) == "long" else "ao_thun_ngan_tay"
        side = m.group(2)
        count = int(m.group(3))
        arr = np.asarray(Image.open(p).convert("RGB"))
        fab_rgb = np.median(arr[1340:1420, 650:850], axis=(0, 1)).astype(np.float32)
        color = classify_fabric_color(fab_rgb)
        slug = f"{garment}__{side}__{slug_color(color)}"
        # Keep the largest-n cluster if two clusters share the same (garment, side, color)
        if slug not in candidates or count > candidates[slug]["count"]:
            candidates[slug] = {
                "garment": garment,
                "side": side,
                "color": color,
                "count": count,
                "arr": arr,
                "fab_rgb": [int(v) for v in fab_rgb],
            }

    index = {}
    for slug, info in sorted(candidates.items()):
        cleaned = clean_template_residual_logos(info["arr"], info["side"])
        out_p = TPL_BLANK / f"{slug}.png"
        Image.fromarray(cleaned).save(out_p)
        index[slug] = {
            "garment": info["garment"],
            "side": info["side"],
            "color": info["color"],
            "color_slug": slug_color(info["color"]),
            "path": str(out_p.relative_to(ROOT)),
            "fabric_rgb": info["fab_rgb"],
        }
        print(f"  [tpl] {slug} -> {out_p.name} (RGB={info['fab_rgb']})")

    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return index


def composite_print_onto_shirt(
    tpl_path: Path,
    artwork_rgba_path: Path,
    side: str = "back",
    garment: str = "ao_thun_ngan_tay",
    front_chest_mark: str = "",
) -> np.ndarray:
    tpl = np.asarray(Image.open(tpl_path).convert("RGB"), dtype=np.float32)
    h, w = tpl.shape[:2]

    art = Image.open(artwork_rgba_path).convert("RGBA")
    # Print placement zone on 1500x2000 studio flat-lay
    if garment == "ao_thun_dai_tay":
        max_w, max_h, cx, top_y = 540, 680, 750, 565
    else:
        max_w, max_h, cx, top_y = 610, 720, 750, 560

    scale = min(max_w / art.width, max_h / art.height)
    nw, nh = max(1, int(art.width * scale)), max(1, int(art.height * scale))
    art_resized = art.resize((nw, nh), Image.Resampling.LANCZOS)
    art_arr = np.asarray(art_resized, dtype=np.float32)

    x0 = cx - nw // 2
    y0 = top_y + max(0, (max_h - nh) // 6)  # optically slightly upper-centered on torso
    x1, y1 = x0 + nw, y0 + nh

    roi = tpl[y0:y1, x0:x1]
    # Subtle fabric shading modulation so print looks genuinely screenprinted/DTG into cotton weave
    fab_lum = 0.299 * roi[:, :, 0] + 0.587 * roi[:, :, 1] + 0.114 * roi[:, :, 2]
    med_lum = max(12.0, float(np.median(fab_lum)))
    shade = np.clip(fab_lum / med_lum, 0.90, 1.06)[:, :, None]
    # Lighter weave effect on light shirts, softer on dark shirts
    strength = 0.22 if med_lum > 140 else 0.08
    shaded_ink = np.clip(art_arr[:, :, :3] * ((1.0 - strength) + strength * shade), 0, 255)

    alpha = (art_arr[:, :, 3] / 255.0)[:, :, None]
    tpl[y0:y1, x0:x1] = shaded_ink * alpha + roi * (1.0 - alpha)

    return np.clip(tpl, 0, 255).astype(np.uint8)


def make_closeup_crop(mockup_rgb: np.ndarray) -> np.ndarray:
    """Create zoomed 1500x2000 close-up detail shot around chest/upper back."""
    h, w = mockup_rgb.shape[:2]
    # Crop centered upper torso [x: 240..1260, y: 260..1620] -> exact 3:4 aspect -> 1500x2000
    crop = mockup_rgb[260:1620, 240:1260]
    return np.asarray(Image.fromarray(crop).resize((1500, 2000), Image.Resampling.LANCZOS))


def pick_template(index: dict, garment: str, side: str, color_name: str) -> dict | None:
    cslug = slug_color(color_name)
    key = f"{garment}__{side}__{cslug}"
    if key in index:
        return index[key]
    # Fallback: same garment & color opposite side? No, prefer same side & color across short/long, or same garment & side
    alt_g = "ao_thun_ngan_tay" if garment == "ao_thun_dai_tay" else "ao_thun_dai_tay"
    if f"{alt_g}__{side}__{cslug}" in index:
        return index[f"{alt_g}__{side}__{cslug}"]
    # Any matching garment+color
    for k, v in index.items():
        if v["garment"] == garment and v["color_slug"] == cslug:
            return v
    # Any matching color
    for k, v in index.items():
        if v["color_slug"] == cslug:
            return v
    return next(iter(index.values()), None)


# ---------------------------------------------------------------------------
# All-colourway support (every design is shown on every shirt colour we sell)
# ---------------------------------------------------------------------------
COLOR_PRIORITY = ["Đen", "Trắng", "Kem", "Navy", "Ghi", "Đỏ", "Hồng", "Vàng"]


def colors_for(index: dict, garment: str, side: str) -> list[str]:
    """All shirt colours that exist as blank templates for this garment+side, priority order."""
    found = {}
    for v in index.values():
        if v["garment"] == garment and v["side"] == side:
            found[v["color"]] = v
    names = sorted(found, key=lambda c: (COLOR_PRIORITY.index(c) if c in COLOR_PRIORITY else 99, c))
    return names


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rel_lum(rgb) -> float:
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(rgb1, rgb2) -> float:
    l1, l2 = rel_lum(rgb1), rel_lum(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def hex_to_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*[int(round(x)) for x in rgb])


def adapt_ink(ink_hex: str, fabric_rgb, min_ratio: float = 3.0, target_ratio: float = 4.5) -> str:
    """Keep the hue; move lightness away from the fabric until the ink reads (WCAG-style contrast)."""
    import colorsys
    rgb = hex_to_rgb(ink_hex)
    if contrast(rgb, fabric_rgb) >= min_ratio:
        return ink_hex.upper()
    h, l, sat = colorsys.rgb_to_hls(*[x / 255 for x in rgb])
    if colorsys.rgb_to_hsv(*[x / 255 for x in rgb])[1] < 0.16:
        sat = 0.0  # near-neutral ink (black / cream / white): keep it neutral instead of drifting to olive/brown
    go_light = rel_lum(fabric_rgb) < 0.30
    if sat == 0.0:
        v = 0.93 if go_light else 0.10
        return rgb_to_hex(tuple(v * 255 for _ in range(3)))
    best = rgb
    for step in range(1, 101):
        nl = l + step * 0.01 if go_light else l - step * 0.01
        if nl > 0.96 or nl < 0.06:
            break
        cand = tuple(x * 255 for x in colorsys.hls_to_rgb(h, nl, sat))
        best = cand
        if contrast(cand, fabric_rgb) >= target_ratio:
            break
    return rgb_to_hex(best)


def ink_tuple_for(spec: dict, cname: str, fabric_rgb) -> tuple:
    override = (spec.get("ink_variants") or {}).get(cname)
    if override:
        return tuple(override)
    return tuple(adapt_ink(x, fabric_rgb) for x in spec["ink_colors"])


def _load_renderer():
    import importlib.util
    spec_ = importlib.util.spec_from_file_location("render_print_02", ROOT / "pipeline" / "02_render_print.py")
    mod = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(mod)
    return mod


def artwork_for_color(spec: dict, cname: str, tinfo: dict, art_dir: Path, cache: dict) -> tuple[Path, bool]:
    """Return (artwork_rgba_path, adapted?) for this shirt colour, rendering an ink variant if needed."""
    cid = spec["concept_id"]
    base = art_dir / f"{cid}_artwork_rgba.png"
    fabric = tuple(tinfo.get("fabric_rgb") or (128, 128, 128))
    inks = ink_tuple_for(spec, cname, fabric)
    orig = tuple(x.upper() for x in spec["ink_colors"])
    if tuple(x.upper() for x in inks) == orig:
        return base, False
    if inks in cache:
        return cache[inks], True
    import hashlib
    vid = f"{cid}__ink{hashlib.sha1('|'.join(inks).encode()).hexdigest()[:6]}"
    vdir = art_dir / "_ink_variants"
    vpath = vdir / f"{vid}_artwork_rgba.png"
    if not vpath.exists():
        vspec = dict(spec)
        vspec["concept_id"] = vid
        vspec["ink_colors"] = list(inks)
        _load_renderer().render_batch([vspec], vdir)
    cache[inks] = vpath
    return vpath, True


def render_mockups_for_spec(spec: dict, art_dir: Path, out_dir: Path, index: dict):
    cid = spec["concept_id"]
    art_path = art_dir / f"{cid}_artwork_rgba.png"
    if not art_path.exists():
        print(f"[WARN] Missing artwork RGBA for {cid}: {art_path}")
        return

    garment = spec.get("garment", "ao_thun_ngan_tay")
    side = spec.get("print_side", "back")
    colors = colors_for(index, garment, side)
    if not colors:
        print(f"[WARN] No templates for {garment}/{side}")
        return
    # hero = first of the spec's own colour list that exists, else priority order
    hero = next((c for c in spec.get("shirt_colors", []) if c in colors), colors[0])
    colors = [hero] + [c for c in colors if c != hero]

    cw_dir = out_dir / "colorways"
    cw_dir.mkdir(parents=True, exist_ok=True)
    cache: dict = {}
    panels, adapted_notes = [], []
    for idx, cname in enumerate(colors):
        tinfo = pick_template(index, garment, side, cname)
        if not tinfo:
            continue
        tpl_path = ROOT / tinfo["path"]
        art_c, adapted = artwork_for_color(spec, cname, tinfo, art_dir, cache)
        if adapted:
            adapted_notes.append(cname)
        comp = composite_print_onto_shirt(tpl_path, art_c, side=side, garment=garment)
        cslug = slug_color(cname)
        if idx == 0:
            Image.fromarray(comp).save(out_dir / f"{cid}_mockup_{cslug}.png")
            cu = make_closeup_crop(comp)
            Image.fromarray(cu).save(out_dir / f"{cid}_closeup_{cslug}.png")
        Image.fromarray(comp).save(cw_dir / f"{cid}_{cslug}.png")
        panels.append((cname, comp))

    # All-colourway lookbook (short sleeve 4x2, long sleeve 3x1)
    if panels:
        n = len(panels)
        cols = 4 if n > 4 else n
        rows = (n + cols - 1) // cols
        pw, ph = 520, 693
        margin, gap = 36, 24
        W = margin * 2 + cols * pw + (cols - 1) * gap
        W = max(W, 1180)
        H = 120 + rows * ph + (rows - 1) * gap + margin
        board = Image.new("RGB", (W, H), (246, 244, 239))
        draw = ImageDraw.Draw(board)
        f_h1 = ImageFont.truetype(str(FONT_BOLD), 34)
        f_h2 = ImageFont.truetype(str(FONT_MED), 20)
        f_lbl = ImageFont.truetype(str(FONT_BOLD), 20)

        brand_display = load_brand_display()
        draw.text((margin, 26), f"{spec.get('title', cid)} — {spec.get('collection', '')}", fill=(20, 20, 22), font=f_h1)
        draw.text((margin, 70), f"{brand_display}  •  {n} colorways  •  Archetype: {spec['layout_archetype']}  •  Side: {side}", fill=(100, 96, 90), font=f_h2)

        grid_w = cols * pw + (cols - 1) * gap
        ox = (W - grid_w) // 2
        for i, (cname, arr) in enumerate(panels):
            r, c = i // cols, i % cols
            x0 = ox + c * (pw + gap)
            y0 = 120 + r * (ph + gap)
            tile = Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS)
            board.paste(tile, (x0, y0))
            draw.rounded_rectangle([x0 + 12, y0 + 12, x0 + 118, y0 + 46], radius=16, fill=(24, 24, 26))
            draw.text((x0 + 24, y0 + 18), cname, fill=(255, 255, 255), font=f_lbl)

        lb_out = out_dir / f"{cid}_lookbook.png"
        board.save(lb_out, optimize=True)
        note = f", ink re-tuned for: {', '.join(adapted_notes)}" if adapted_notes else ""
        print(f"[mockup] {cid} -> {lb_out.name} ({len(panels)} colorways{note})")


def main():
    ap = argparse.ArgumentParser(description="Composite 300 DPI artworks onto blank shirt templates.")
    ap.add_argument("spec_json", nargs="?", help="Concept spec JSON (single or list)")
    ap.add_argument("--init-templates", action="store_true", help="Force rebuild clean blank templates")
    ap.add_argument("--out-dir", default=str(ROOT / "pipeline" / "demo_outputs"), help="Directory with rendered artworks & output mockups")
    args = ap.parse_args()

    index = build_blank_templates_from_clusters(force=args.init_templates)
    print(f"[templates] {len(index)} blank shirt templates ready in {TPL_BLANK}")

    if args.spec_json:
        raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
        specs = raw if isinstance(raw, list) else [raw]
        out_dir = Path(args.out_dir)
        for s in specs:
            render_mockups_for_spec(s, out_dir, out_dir, index)


if __name__ == "__main__":
    main()
