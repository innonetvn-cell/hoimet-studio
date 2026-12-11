#!/usr/bin/env python3
"""
Step 4: livay.studio MODEL MOCKUP (real-person style photo per design)

Workflow (2 image-model passes, print is painted BY THE IMAGE MODEL so folds / ink / light are real)
-----------------------------------------------------------------------------------------------
1) PLAN  (default)   python3 pipeline/04_model_mockup.py concepts.json --out-dir DIR [--seed N]
   Per concept picks a UNIQUE scene / casting / camera look (sampled without replacement across the batch; scenes
   matched to the concept's theme + print side; camera lighting must not contradict the scene) and a shirt colour
   drawn with weights favouring Đen / Trắng / Kem (repeats inside a batch are down-weighted). Writes
        DIR/model_mockups/{cid}_model_prompt.txt     pass 1 prompt: the person in a BLANK shirt
        DIR/model_mockups/{cid}_ref_blank_{color}.png blank shirt reference (keeps the colour exact)
        DIR/model_mockups/{cid}_print_ref.png         crop of the exact print (needs 03 colorways in DIR)
        DIR/model_mockups/{cid}_print_prompt.txt      pass 2 prompt: "print image 2 onto the shirt of image 1"
        DIR/model_mockups/{cid}_model_brief.json, model_plan.json
   Pass 1: image model(prompt, ref_blank)  -> blank-shirt photo
   Pass 2: image model(prompt2, [photo, print_ref]) -> final photo with the print on the shirt
   Save finals as DIR/model_mockups/{cid}_model_ai_{color}.jpg
   Limit: big headline text is reproduced correctly; tiny sub-lines / signature can drift, so always check them.

2) COMPOSE (exact-text fallback / QA reference)
        python3 pipeline/04_model_mockup.py concepts.json --out-dir DIR --photo CID=blank_photo.jpg [--debug]
   Segments the shirt (u2net_cloth_seg via rembg, flood-fill fallback) and stamps the real 300 DPI artwork with fabric
   shading -> DIR/model_mockups/{cid}_model_{color}.png. Text is pixel-exact but looks flatter than pass 2.
"""

import argparse
import hashlib
import importlib.util
import json
import random
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path("/home/antigravity/hoimet_studio")
PIPE = ROOT / "pipeline"
SCENES_PATH = PIPE / "model_scenes.json"


def _load(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, PIPE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def spec_haystack(spec: dict) -> str:
    parts = [spec.get("title", ""), spec.get("collection", ""), spec.get("copy_formula", "")]
    for ln in spec.get("lines", []) or []:
        parts.append(ln.get("text", "") if isinstance(ln, dict) else str(ln))
    return " " + norm(" ".join(str(p) for p in parts)) + " "


def seeded(seed: int, key: str) -> random.Random:
    h = hashlib.sha1(f"{seed}:{key}".encode()).hexdigest()
    return random.Random(int(h[:12], 16))


def pick_color(rng: random.Random, available: list[str], weights: dict) -> str:
    ws = [weights.get(c, 1.0) for c in available]
    return rng.choices(available, weights=ws, k=1)[0]


def compatible_cams(scene: dict, cams: list[dict]) -> list[dict]:
    """Lighting of the camera look must not contradict the scene (night look in a daylight stairwell, studio strobe
    in a bookshop ...)."""
    text = (scene["setting"] + " " + scene.get("framing", "")).lower()
    is_day = bool(re.search(r"daylight|sun|overcast|morning|midday", text))
    is_night = bool(re.search(r"night|neon|dim|tungsten|dusk", text))
    studio = scene["id"] in ("seamless_grey_duo", "bed_studio_black")
    out = []
    for c in cams:
        look = c["look"].lower()
        if "seamless" in look and not studio:
            continue
        if is_day and not is_night and re.search(r"night|neon|tungsten", look):
            continue
        if is_night and not is_day and re.search(r"daylight|midday|hard sun", look):
            continue
        out.append(c)
    return out or list(cams)


COLOR_EN = {"Đen": "black", "Trắng": "white", "Kem": "cream off-white", "Navy": "navy blue", "Ghi": "charcoal grey",
            "Đỏ": "deep burgundy red", "Hồng": "pastel pink", "Vàng": "butter yellow"}


def make_print_ref(cid: str, color: str, st, out_dir: Path, dst: Path) -> bool:
    """Crop the graphic out of the colourway mockup (03) so the image model gets a clean, large reference of the
    exact print (ink already re-tuned for that shirt colour)."""
    src = out_dir / "colorways" / f"{cid}_{st.slug_color(color)}.png"
    if not src.exists():
        return False
    im = Image.open(src).convert("RGB")
    a = np.asarray(im).astype(int)
    h, w = a.shape[:2]
    X0, X1, Y0, Y1 = int(w * .30), int(w * .70), int(h * .22), int(h * .75)
    win = a[Y0:Y1, X0:X1]
    ref = np.median(win.reshape(-1, 3), axis=0)
    ys, xs = np.where(np.abs(win - ref).sum(2) > 45)
    if len(ys) == 0:
        return False
    box = (xs.min() + X0, ys.min() + Y0, xs.max() + X0, ys.max() + Y0)
    pad = int(0.012 * w)
    crop = im.crop((box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
    b = np.asarray(crop).astype(int)
    ref2 = np.median(b[int(b.shape[0] * .9):].reshape(-1, 3), axis=0)
    ys, xs = np.where(np.abs(b - ref2).sum(2) > 140)
    if len(ys):
        crop = crop.crop((max(0, xs.min() - 40), max(0, ys.min() - 40), min(crop.width, xs.max() + 40), min(crop.height, ys.max() + 40)))
    crop.save(dst)
    return True


def print_prompt(plan: dict) -> str:
    side = "BACK" if plan["print_side"] == "back" else "FRONT"
    spot = "upper back" if plan["print_side"] == "back" else "chest"
    pair = plan.get("people", 1) == 2
    return (
        f"Edit image 1 (keep the exact same {'two people' if pair else 'person'}, pose, setting, lighting, camera and framing, change nothing else). "
        f"Print the graphic from image 2 onto the {side} of {'BOTH people' + chr(39) + 's' if pair else 'the'} {COLOR_EN.get(plan['shirt_color'], plan['shirt_color'])} t-shirt{'s' if pair else ''}, "
        f"centered on the {spot}, about 55% of the shirt width, keeping the pose's natural angle. "
        "Reproduce the graphic from image 2 EXACTLY: same Vietnamese words, letters and diacritics, same layout, same colors "
        "- do not rewrite or invent any text. It must look like real screen-printed ink on cotton: it follows the fabric "
        "folds and shading, slightly soft edges, fabric weave faintly visible through the ink, lit by the scene's own light. "
        "Copy every small line (sub-lines, handle, signature) character by character; if a small line cannot be reproduced "
        "exactly, keep it at the same size but sharp and legible - never approximate or blur it into pseudo-letters. "
        "No other text anywhere."
    )


def pick_pair_ids(specs: list[dict], seed: int, n: int) -> set:
    """The n concepts that best fit a two-person scene (theme hits, then a seeded draw) - only when --pairs N > 0."""
    if n <= 0:
        return set()
    themes = ["dong nghiep", "ban than", "nhom", "team", "cung nhau", "hai ", "tui minh", "hoi ban", "ban be", "di lam"]
    sc = []
    for sp in specs:
        hay = spec_haystack(sp)
        sc.append((sum(1 for t in themes if t in hay) + seeded(seed, "pair" + sp["concept_id"]).random(), sp["concept_id"]))
    return {c for _, c in sorted(sc, reverse=True)[:n]}


def plan_batch(specs: list[dict], seed: int, index: dict, st, pairs: int = 0) -> list[dict]:
    lib = json.loads(SCENES_PATH.read_text(encoding="utf-8"))
    scenes, casting, cams = lib["scenes"], lib["casting"], lib["camera_looks"]
    weights = lib["shirt_color_weights"]
    used_scene, used_cast, used_cam = set(), set(), set()
    used_colors: dict[str, int] = {}
    plans = []
    pair_ids = pick_pair_ids(specs, seed, pairs)

    def take(pool, used, rng, key="id"):
        free = [x for x in pool if x[key] not in used]
        if not free:
            used.clear()
            free = list(pool)
        x = rng.choice(free)
        used.add(x[key])
        return x

    for spec in specs:
        cid = spec["concept_id"]
        rng = seeded(seed, cid)
        side = spec.get("print_side", "back")
        garment = spec.get("garment", "ao_thun_ngan_tay")
        hay = spec_haystack(spec)

        # scene: must show the print side, themed match first, never reused inside the batch
        cands = [s for s in scenes if s["view"] == side]
        if not cands:
            cands = list(scenes)
        # two-person scenes are opt-in (--pairs N): excluded otherwise, so re-planning an existing batch stays reproducible
        want_pair = cid in pair_ids
        pool = [s for s in cands if (s.get("people", 1) == 2) == want_pair] or cands
        free = [s for s in pool if s["id"] not in used_scene] or pool
        scored = []
        for s in free:
            hits = sum(1 for t in s["themes"] if f" {t}" in hay or f" {t} " in hay)
            scored.append((hits * 3 + rng.random(), s))
        scored.sort(key=lambda x: -x[0])
        scene = scored[0][1]
        used_scene.add(scene["id"])

        cast = take(casting, used_cast, rng)
        cam = take(compatible_cams(scene, cams), used_cam, rng)
        if scene["id"] in ("seamless_grey_duo", "bed_studio_black"):
            cam = next((c for c in cams if c["id"] == "studio_strobe"), cam)

        avail = st.colors_for(index, garment, side)
        # batch diversity: each repeat of a colour within the batch is down-weighted (black/white/cream stay favoured)
        w_adj = {c: weights.get(c, 1.0) * (0.3 ** used_colors.get(c, 0)) for c in avail}
        color = pick_color(rng, avail, w_adj)
        used_colors[color] = used_colors.get(color, 0) + 1
        tinfo = st.pick_template(index, garment, side, color)
        garment_vn = "áo thun dài tay" if garment == "ao_thun_dai_tay" else "áo thun ngắn tay"
        garment_en = "long-sleeve t-shirt" if garment == "ao_thun_dai_tay" else "short-sleeve t-shirt"
        side_vn = "back" if side == "back" else "front"
        mood = (f"carrying the attitude of the joke \"{spec.get('title', cid)}\" ({spec.get('collection', '')}); "
                f"deadpan, relatable, a little irreverent")
        color_en = COLOR_EN.get(color, color)
        n_people = scene.get("people", 1)
        if n_people == 2:
            cast2 = take([c for c in casting if c["id"] != cast["id"]], used_cast, rng)
            nb = lambda st_: st_.replace(", tote bag", "").replace(", backpack", "")   # no straps across the print zones
            who = (f"Two friends: (1) a {cast['who']}, {nb(cast['style'])}; (2) a {cast2['who']}, {nb(cast2['style'])}; "
                   f"BOTH wearing the identical plain blank {color_en} {garment_en} (no print, no text, no logo, no label text). ")
        else:
            who = (f"A {cast['who']}, wearing {cast['style']}, wearing a plain blank {color_en} {garment_en} "
                   f"(no print, no text, no logo, no label text). ")
        prompt = (
            f"{cam['look']}. {who}"
            f"Setting: {scene['setting']}. Pose: {scene['pose']}. Framing: {scene['framing']}. Props: {scene['props']}. "
            f"The {side_vn} of the shirt faces the camera and the print zone is clear and unobstructed (no hair, straps, arms or props across it). "
            f"Mood: {mood}. Real street fashion photography, not stock, no retouching, natural skin texture, vertical 4:5. "
            f"Do not add any text, logos, watermarks or captions."
        )
        plans.append({
            "concept_id": cid, "title": spec.get("title"), "collection": spec.get("collection"),
            "garment": garment, "print_side": side,
            "shirt_color": color, "shirt_fabric_rgb": tinfo.get("fabric_rgb") if tinfo else None,
            "scene_id": scene["id"], "casting_id": cast["id"], "camera_id": cam["id"], "people": n_people,
            "prompt": prompt, "template": tinfo["path"] if tinfo else None,
            "available_colors": avail,
        })
    return plans


# ----------------------------------------------------------------------------
# Compose the real artwork onto the generated blank-shirt photo
# ----------------------------------------------------------------------------
_CLOTH_SESSION = None


def cloth_mask(photo: np.ndarray) -> np.ndarray | None:
    """Upper-body garment mask from the u2net_cloth_seg model (rembg). Returns None if rembg/model is unavailable.
    The model is downloaded by rembg on first use (~170 MB, cached in ~/.u2net)."""
    global _CLOTH_SESSION
    try:
        from rembg import new_session
    except Exception:
        return None
    if _CLOTH_SESSION is None:
        _CLOTH_SESSION = new_session("u2net_cloth_seg")
    masks = _CLOTH_SESSION.predict(Image.fromarray(photo))
    up = (np.asarray(masks[0]) > 128).astype(np.uint8)
    full = (np.asarray(masks[2]) > 128).astype(np.uint8) if len(masks) > 2 else np.zeros_like(up)
    m = np.maximum(up, full)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = (labels == k).astype(np.uint8)
    if m.sum() < 0.02 * m.size:
        return None
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(m)
    cv2.drawContours(filled, cnts, -1, 1, -1)
    return drop_foreign(photo, filled)


def drop_foreign(photo: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Straps, arms, hair and bags that cross the shirt sit INSIDE the filled silhouette. Remove every sizeable blob whose
    colour is far from the shirt's own (median Lab of the eroded core) so the print goes behind/around them, not over them."""
    k = max(9, int(0.012 * max(m.shape)))
    core = cv2.erode(m, np.ones((k, k), np.uint8))
    if core.sum() < 500:
        return m
    lab = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)
    med = np.median(lab[core > 0], axis=0)
    d = lab - med
    dist = np.sqrt(0.5 * d[..., 0] ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)
    thr = max(34.0, 1.5 * float(np.percentile(dist[core > 0], 97)))
    foreign = ((dist > thr) & (m > 0)).astype(np.uint8)
    foreign = cv2.morphologyEx(foreign, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab_cc, stats, _ = cv2.connectedComponentsWithStats(foreign)
    out = m.copy()
    min_area = 0.0025 * float(m.sum())
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            out[lab_cc == i] = 0
    return out if out.sum() > 0.6 * m.sum() else m


def find_shirt_mask(photo: np.ndarray, seed_xy=(0.5, 0.45), debug_path: Path | None = None):
    cm = cloth_mask(photo)
    if cm is not None:
        if debug_path is not None:
            ov = photo.copy()
            ov[cm > 0] = (0.55 * ov[cm > 0] + 0.45 * np.array([255, 0, 120])).astype(np.uint8)
            Image.fromarray(ov).save(debug_path)
        return cm
    return find_shirt_mask_flood(photo, seed_xy, debug_path)


def find_shirt_mask_flood(photo: np.ndarray, seed_xy=(0.5, 0.45), debug_path: Path | None = None):
    h, w = photo.shape[:2]
    lab = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)
    sx, sy = int(seed_xy[0] * w), int(seed_xy[1] * h)
    r = max(6, int(min(h, w) * 0.012))
    patch = lab[max(0, sy - r):sy + r, max(0, sx - r):sx + r].reshape(-1, 3)
    ref = np.median(patch, axis=0)
    d_l = np.abs(lab[:, :, 0] - ref[0])
    d_c = np.sqrt((lab[:, :, 1] - ref[1]) ** 2 + (lab[:, :, 2] - ref[2]) ** 2)
    # lightness may vary with folds/shading; chroma must stay close
    raw = ((d_l < 38) & (d_c < 14)).astype(np.uint8)
    raw = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    raw = cv2.morphologyEx(raw, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, labels = cv2.connectedComponents(raw)
    lab_id = labels[min(h - 1, sy), min(w - 1, sx)]
    if lab_id == 0:
        raise RuntimeError("seed point is not on a flat shirt-coloured area; pass --seed-xy x,y (0..1) on the shirt")
    mask = (labels == lab_id).astype(np.uint8)
    # fill holes
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, cnts, -1, 1, -1)
    if debug_path is not None:
        ov = photo.copy()
        ov[filled > 0] = (0.55 * ov[filled > 0] + 0.45 * np.array([255, 0, 120])).astype(np.uint8)
        Image.fromarray(ov).save(debug_path)
    return filled


def place_print(photo: np.ndarray, mask: np.ndarray, art_path: Path, side: str) -> np.ndarray:
    h, w = photo.shape[:2]
    ys, xs = np.where(mask > 0)
    y_top, y_bot = ys.min(), ys.max()
    mh = y_bot - y_top + 1
    # torso rows: the upper 55% of the shirt component, ignoring the sleeves via the median span
    rows = range(int(y_top + 0.15 * mh), int(y_top + 0.6 * mh))
    spans, centers = [], []
    for y in rows:
        xr = np.where(mask[y] > 0)[0]
        if len(xr) > 10:
            spans.append(xr.max() - xr.min())
            centers.append((xr.max() + xr.min()) / 2)
    if not spans:
        raise RuntimeError("shirt mask too small")
    torso_w = float(np.percentile(spans, 35))
    cx = float(np.median(centers))
    art = Image.open(art_path).convert("RGBA")
    pw = torso_w * 0.56
    scale = pw / art.width
    ph = art.height * scale
    max_h = mh * 0.46
    if ph > max_h:
        scale = max_h / art.height
    nw, nh = max(2, int(art.width * scale)), max(2, int(art.height * scale))
    art_r = np.asarray(art.resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.float32)
    x0 = int(cx - nw / 2)
    y0 = int(y_top + mh * (0.20 if side == "back" else 0.23))
    out = photo.astype(np.float32).copy()
    # clip to canvas
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(w, x0 + nw), min(h, y0 + nh)
    if cx1 <= cx0 or cy1 <= cy0:
        raise RuntimeError("print falls outside the image")
    a = art_r[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    roi = out[cy0:cy1, cx0:cx1]
    m = cv2.GaussianBlur(mask.astype(np.float32), (7, 7), 0)[cy0:cy1, cx0:cx1]
    # shading from the photo itself (folds + lighting), smoothed so the weave doesn't leak
    lum = (0.299 * photo[:, :, 0] + 0.587 * photo[:, :, 1] + 0.114 * photo[:, :, 2]).astype(np.float32)
    shirt_lum = lum[mask > 0]
    med = max(10.0, float(np.median(shirt_lum)))
    shade = cv2.GaussianBlur(lum / med, (0, 0), 2.0)[cy0:cy1, cx0:cx1]
    strength = 0.85
    shade = np.clip(1.0 + (shade - 1.0) * strength, 0.45, 1.25)[:, :, None]
    ink = np.clip(a[:, :, :3] * shade, 0, 255)
    alpha = (a[:, :, 3:4] / 255.0) * m[:, :, None]
    # a very slight blur so the print sits in the same sharpness as the photo
    ink = cv2.GaussianBlur(ink, (0, 0), 0.6)
    out[cy0:cy1, cx0:cx1] = ink * alpha + roi * (1 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(description="Plan / compose livay.studio model mockups.")
    ap.add_argument("spec_json")
    ap.add_argument("--out-dir", default=str(PIPE / "demo_outputs"), help="dir that holds rendered artworks; model_mockups/ is created inside")
    ap.add_argument("--seed", type=int, default=2026, help="batch seed for scene/casting/colour draws")
    ap.add_argument("--collection", action="append", help="only these collections")
    ap.add_argument("--photo", action="append", default=[], help="CID=path to a generated blank-shirt photo (compose mode)")
    ap.add_argument("--seed-xy", default="0.5,0.45", help="fractional x,y of a point on the shirt for mask seeding")
    ap.add_argument("--pairs", type=int, default=0, help="plan N concepts of the batch in a two-person scene (both wear the print)")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    st = _load("mockup_studio_03", "03_mockup_studio.py")
    index = st.build_blank_templates_from_clusters(force=False)
    raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    specs = raw if isinstance(raw, list) else [raw]
    if args.collection:
        wanted = {norm(c) for c in args.collection}
        specs = [s for s in specs if norm(s.get("collection", "")) in wanted]
    out_dir = Path(args.out_dir)
    mm = out_dir / "model_mockups"
    mm.mkdir(parents=True, exist_ok=True)

    plans = plan_batch(specs, args.seed, index, st, args.pairs)
    by_id = {p["concept_id"]: p for p in plans}
    plan_path = mm / "model_plan.json"
    if args.photo:
        # keep the earlier plan stable when composing so colour/scene match the generated photo
        if plan_path.exists():
            old = {p["concept_id"]: p for p in json.loads(plan_path.read_text(encoding="utf-8"))}
            by_id.update({k: v for k, v in old.items() if k in by_id})
    else:
        plan_path.write_text(json.dumps(plans, ensure_ascii=False, indent=2), encoding="utf-8")
        for p in plans:
            cid = p["concept_id"]
            (mm / f"{cid}_model_brief.json").write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
            (mm / f"{cid}_model_prompt.txt").write_text(p["prompt"], encoding="utf-8")
            if p["template"]:
                ref = ROOT / p["template"]
                Image.open(ref).convert("RGB").save(mm / f"{cid}_ref_blank_{st.slug_color(p['shirt_color'])}.png")
            if make_print_ref(cid, p["shirt_color"], st, out_dir, mm / f"{cid}_print_ref.png"):
                (mm / f"{cid}_print_prompt.txt").write_text(print_prompt(p), encoding="utf-8")
            print(f"[plan] {cid:26s} {p['shirt_color']:6s} scene={p['scene_id']:20s} cast={p['casting_id']} cam={p['camera_id']}")

    sxy = tuple(float(x) for x in args.seed_xy.split(","))
    for item in args.photo:
        cid, _, path = item.partition("=")
        spec = next((s for s in specs if s["concept_id"] == cid), None)
        if spec is None or not path:
            print(f"[WARN] --photo needs CID=path with a known concept id: {item}")
            continue
        p = by_id[cid]
        if p.get("people", 1) == 2:
            print(f"[compose] {cid}: two-person scene - the code composite handles one shirt only, skipped (AI print pass required)")
            continue
        tinfo = st.pick_template(index, p["garment"], p["print_side"], p["shirt_color"])
        art_path, adapted = st.artwork_for_color(spec, p["shirt_color"], tinfo, out_dir, {})
        photo = np.asarray(Image.open(path).convert("RGB"))
        dbg = (mm / f"{cid}_mask_debug.png") if args.debug else None
        mask = find_shirt_mask(photo, sxy, dbg)
        comp = place_print(photo, mask, art_path, p["print_side"])
        out = mm / f"{cid}_model_code_{st.slug_color(p['shirt_color'])}.png"
        Image.fromarray(comp).save(out)
        print(f"[compose] {cid} -> {out.name} (ink re-tuned: {adapted})")


if __name__ == "__main__":
    main()
