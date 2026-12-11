#!/usr/bin/env python3
"""
Step 5.3: Print-Ready 300 DPI Vietnamese Artwork Renderer (Playwright Chromium + local @font-face)
Supports all 6 livay.studio layout archetypes (inspired by streetwear typography DNA) and exports:
  - {concept_id}_print_300dpi.png  (3000x3600 transparent RGBA ready for DTG/DTF)
  - {concept_id}_artwork_rgba.png  (tight-cropped transparent RGBA for mockup compositing)
  - {concept_id}_card.png          (high-contrast readable preview card)
  - {concept_id}_source.html       (editable HTML/CSS source)
"""

import argparse
import base64
import html
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path("/home/antigravity/hoimet_studio")
FONTS_DIR = ROOT / "pipeline" / "fonts"
sys.path.insert(0, str(ROOT / "pipeline"))
import hand_lettering as HL  # noqa: E402  (hand-drawn Vietnamese lettering archetypes)
BRAND_CONFIG_PATH = ROOT / "pipeline" / "brand_config.json"

DEFAULT_BRAND_CONFIG = {
    "brand_name": "livay.studio",
    "display_name": "LIVAY.STUDIO",
    "handle": "@livay.studio",
    "cursive_signature": "livay.studio",
    "default_signoff_by_archetype": {
        "typo_punchline_stack": "livay.studio",
        "typo_double_read": "@livay.studio",
        "typo_echo_kinetic": "livay.studio",
        "typo_editorial_serif": "livay.studio",
        "typo_two_tone_declaration": "LIVAY.STUDIO",
        "hybrid_graphic_poster": "LIVAY.STUDIO",
    },
}


def load_brand_config() -> dict:
    if BRAND_CONFIG_PATH.exists():
        data = json.loads(BRAND_CONFIG_PATH.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_BRAND_CONFIG)
        merged.update(data)
        return merged
    return dict(DEFAULT_BRAND_CONFIG)


def resolve_brand_field(spec: dict, field: str, arch: str, cfg: dict) -> str:
    defaults = cfg.get("default_signoff_by_archetype", {})
    if field not in spec or spec[field] is None:
        if field == "brand_signoff":
            return defaults.get(arch, cfg.get("brand_name", "livay.studio"))
        if field == "top_handle":
            return cfg.get("handle", "@livay.studio") if arch == "typo_punchline_stack" else ""
        return ""
    val = spec[field]
    if val == "":
        return ""
    if val == "auto":
        if field == "top_handle":
            return cfg.get("handle", "@livay.studio")
        return defaults.get(arch, cfg.get("brand_name", "livay.studio"))
    out = str(val)
    out = out.replace("{{brand_handle}}", cfg.get("handle", "@livay.studio"))
    out = out.replace("{{brand_name}}", cfg.get("brand_name", "livay.studio"))
    out = out.replace("{{brand_display}}", cfg.get("display_name", "LIVAY.STUDIO"))
    out = out.replace("{{brand_cursive}}", cfg.get("cursive_signature", "livay.studio"))
    return out


def strip_white_bg_to_data_uri(img_path: Path, ink_mode: str = "full_color", tint_hex: str = "#161618") -> str:
    """Cleanly strips white background from an illustration asset and returns base64 PNG data URI."""
    arr = cv2.imread(str(img_path), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise FileNotFoundError(f"Illustration not found: {img_path}")

    if arr.ndim == 3 and arr.shape[2] == 4:
        rgba = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGBA)
    else:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        # Flood-fill outer near-white connected region from all 4 borders
        mask = np.zeros((h + 2, w + 2), np.uint8)
        gray = rgb.mean(axis=2)
        white_cand = (rgb[:, :, 0] > 236) & (rgb[:, :, 1] > 236) & (rgb[:, :, 2] > 236)
        # Flood fill on binary white candidate
        ff = white_cand.astype(np.uint8) * 255
        for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
            if ff[seed[1], seed[0]] == 255:
                cv2.floodFill(ff, mask, seed, 128)
        bg = (ff == 128)
        # Smooth alpha ramp near boundary using whiteness distance
        dist_from_white = 255.0 - np.min(rgb.astype(np.float32), axis=2)
        alpha = np.clip((dist_from_white - 10.0) / 36.0, 0.0, 1.0)
        alpha[bg & (dist_from_white < 28.0)] = 0.0
        # Also catch isolated enclosed white holes? No, keep eyes/inner white fills inside outlines!
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[:, :, :3] = rgb
        rgba[:, :, 3] = (alpha * 255.0).astype(np.uint8)

    if ink_mode == "single_ink":
        # Convert non-transparent darkness into solid tint_hex ink
        hx = tint_hex.lstrip("#")
        tr, tg, tb = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        lum = 0.299 * rgba[:, :, 0] + 0.587 * rgba[:, :, 1] + 0.114 * rgba[:, :, 2]
        ink_alpha = np.clip((235.0 - lum) / 140.0, 0.0, 1.0) * (rgba[:, :, 3].astype(np.float32) / 255.0)
        rgba[:, :, 0] = tr
        rgba[:, :, 1] = tg
        rgba[:, :, 2] = tb
        rgba[:, :, 3] = np.clip(ink_alpha * 255.0, 0, 255).astype(np.uint8)

    # Tight crop illustration
    ys, xs = np.where(rgba[:, :, 3] > 15)
    if len(ys):
        rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    out_bytes = cv2.imencode(".png", cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))[1].tobytes()
    return "data:image/png;base64," + base64.b64encode(out_bytes).decode("ascii")


def build_fonts_css_inline() -> str:
    css = (FONTS_DIR / "fonts.css").read_text(encoding="utf-8")
    # Convert relative url('file.ttf') into absolute file:// URIs so HTML works anywhere
    import re
    return re.sub(r"url\('([^']+\.ttf)'\)", lambda m: f"url('file://{(FONTS_DIR / m.group(1)).resolve()}')", css)


def render_archetype_html(spec: dict, brand_cfg: dict | None = None) -> str:
    arch = spec["layout_archetype"]
    ink0 = spec["ink_colors"][0]
    ink1 = spec["ink_colors"][1] if len(spec["ink_colors"]) > 1 else ink0
    lines = spec["lines"]
    cfg = brand_cfg or load_brand_config()
    signoff = resolve_brand_field(spec, "brand_signoff", arch, cfg)
    fonts_css = build_fonts_css_inline()
    hand_css = HL.hand_fonts_css()

    body_html = ""
    extra_css = ""
    hand_js = ""

    if arch == "typo_punchline_stack":
        # lines: [{"role": "setup", "text": "..."}, {"role": "punchline", "text": "..."}, {"role": "sub", "text": "..."}]
        top_handle = html.escape(resolve_brand_field(spec, "top_handle", arch, cfg))
        parts = []
        if top_handle:
            parts.append(f'<div class="top-handle">{top_handle}</div>')
        for ln in lines:
            role = ln.get("role", "setup") if isinstance(ln, dict) else "setup"
            txt = html.escape(ln.get("text", "") if isinstance(ln, dict) else str(ln))
            parts.append(f'<div class="ln {role} fit">{txt}</div>')
        if signoff:
            parts.append(f'<div class="signoff fit">{html.escape(signoff)}</div>')
        body_html = "\n".join(parts)
        extra_css = f"""
        .stage {{ text-align:center; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:26px; width:2600px; }}
        .top-handle {{ font-family:'Be Vietnam Pro'; font-weight:800; font-style:italic; font-size:48px; color:{ink0}; margin-bottom:6px; letter-spacing:-0.01em; }}
        .ln.setup {{ font-family:'Be Vietnam Pro'; font-weight:500; font-size:82px; line-height:1.18; letter-spacing:0.04em; color:{ink0}; text-transform:uppercase; max-width:2500px; }}
        .ln.punchline {{ font-family:'Archivo Black', 'Be Vietnam Pro'; font-weight:900; font-size:260px; line-height:0.98; letter-spacing:-0.02em; color:{ink1}; text-transform:uppercase; white-space:nowrap; }}
        .ln.sub {{ font-family:'Playfair Display', 'Be Vietnam Pro'; font-weight:700; font-size:74px; line-height:1.25; color:{ink0}; max-width:2300px; margin-top:8px; }}
        .signoff {{ font-family:'Dancing Script', cursive; font-weight:700; font-size:118px; color:{ink0}; margin-top:16px; white-space:nowrap; }}
        """

    elif arch == "typo_double_read":
        # lines: [{"segments": [{"text": "...", "role": "big"|"small"}, ...]}, ...]
        rows_html = []
        for ln in lines:
            segs = ln.get("segments", []) if isinstance(ln, dict) else [{"text": str(ln), "role": "big"}]
            seg_html = "".join(
                f'<span class="seg {s.get("role","big")}">{html.escape(s.get("text",""))}</span>'
                for s in segs
            )
            rows_html.append(f'<div class="drow fit">{seg_html}</div>')
        if signoff:
            rows_html.append(f'<div class="signoff-dr fit">{html.escape(signoff)}</div>')
        body_html = '<div class="dr-wrap">' + "\n".join(rows_html) + "</div>"
        extra_css = f"""
        .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; width:2650px; }}
        .dr-wrap {{ display:flex; flex-direction:column; align-items:flex-start; gap:44px; max-width:2580px; }}
        .drow {{ display:flex; flex-wrap:nowrap; align-items:baseline; gap:28px; white-space:nowrap; }}
        .seg.big {{ font-family:'Anton', 'Be Vietnam Pro'; font-weight:900; font-size:245px; line-height:1.06; color:{ink0}; text-transform:uppercase; letter-spacing:0.01em; }}
        .seg.small {{ font-family:'Be Vietnam Pro'; font-weight:500; font-size:70px; line-height:1.05; color:{ink1}; text-transform:uppercase; letter-spacing:0.03em; }}
        .signoff-dr {{ align-self:flex-end; font-family:'Be Vietnam Pro'; font-weight:700; font-size:44px; letter-spacing:0.08em; color:{ink0}; opacity:0.85; margin-top:16px; white-space:nowrap; }}
        """

    elif arch == "typo_echo_kinetic":
        # lines[0] is the bold echo phrase; lines[1] optional subline
        main_txt = html.escape(lines[0]["text"] if isinstance(lines[0], dict) else str(lines[0]))
        sub_txt = html.escape((lines[1]["text"] if isinstance(lines[1], dict) else str(lines[1])) if len(lines) > 1 else "")
        offsets = [(-160, 0.18), (-80, 0.45), (0, 1.0), (80, 0.45), (160, 0.18)]
        layers = "\n".join(
            f'<div class="echo-layer" style="transform:translateY({dy}px); opacity:{op};">{main_txt}</div>'
            for dy, op in offsets
        )
        sub_html = f'<div class="echo-sub">{sub_txt}</div>' if sub_txt else ""
        sig_html = f'<div class="echo-sig fit">{html.escape(signoff)}</div>' if signoff else ""
        body_html = f'<div class="echo-box"><div class="echo-ghost">{main_txt}</div>{layers}</div>{sub_html}{sig_html}'
        extra_css = f"""
        .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; width:2600px; }}
        .echo-box {{ position:relative; display:flex; align-items:center; justify-content:center; padding:210px 40px; width:2560px; }}
        .echo-ghost, .echo-layer {{ font-family:'Anton', 'Oswald', sans-serif; font-weight:700; font-size:290px; line-height:1.0; text-transform:uppercase; letter-spacing:0.02em; color:{ink0}; white-space:nowrap; }}
        .echo-ghost {{ visibility:hidden; }}
        .echo-layer {{ position:absolute; }}
        .echo-sub {{ font-family:'Be Vietnam Pro'; font-weight:600; font-size:66px; letter-spacing:0.05em; color:{ink1}; margin-top:20px; text-transform:uppercase; }}
        .echo-sig {{ font-family:'Dancing Script', cursive; font-weight:700; font-size:128px; color:{ink0}; margin-top:24px; white-space:nowrap; }}
        """

    elif arch == "typo_editorial_serif":
        rows = []
        for idx, ln in enumerate(lines):
            txt = html.escape(ln["text"] if isinstance(ln, dict) else str(ln))
            cls = "ed-main fit" if idx < 2 else "ed-sub"
            rows.append(f'<div class="{cls}">{txt}</div>')
        if signoff:
            rows.append(f'<div class="ed-sig fit">{html.escape(signoff)}</div>')
        body_html = "\n".join(rows)
        extra_css = f"""
        .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2560px; gap:10px; }}
        .ed-main {{ font-family:'Playfair Display', serif; font-weight:900; font-style:italic; font-size:245px; line-height:0.90; letter-spacing:-0.035em; color:{ink0}; white-space:nowrap; }}
        .ed-sub {{ font-family:'Playfair Display', serif; font-weight:700; font-size:86px; color:{ink1}; margin-top:28px; letter-spacing:0.02em; }}
        .ed-sig {{ font-family:'Playfair Display', serif; font-weight:700; font-size:66px; color:{ink0}; margin-top:34px; letter-spacing:-0.01em; white-space:nowrap; }}
        """

    elif arch == "typo_two_tone_declaration":
        # lines[0]: bold uppercase block (multi-line via \n), lines[1]: tall thin uppercase contrast block
        top_txt = html.escape(lines[0]["text"] if isinstance(lines[0], dict) else str(lines[0])).replace("\n", "<br/>")
        bot_txt = html.escape((lines[1]["text"] if isinstance(lines[1], dict) else str(lines[1])) if len(lines) > 1 else "").replace("\n", "<br/>")
        sig_html = f'<div class="tt-sig fit">{html.escape(signoff)}</div>' if signoff else ""
        body_html = f'<div class="tt-top fit">{top_txt}</div><div class="tt-bot fit">{bot_txt}</div>{sig_html}'
        extra_css = f"""
        .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2560px; gap:82px; }}
        .tt-top {{ font-family:'Archivo Black', 'Be Vietnam Pro'; font-weight:900; font-size:175px; line-height:1.08; color:{ink0}; text-transform:uppercase; letter-spacing:-0.01em; }}
        .tt-bot {{ font-family:'Be Vietnam Pro'; font-weight:400; font-size:165px; line-height:1.15; color:{ink1}; text-transform:uppercase; letter-spacing:0.05em; }}
        .tt-sig {{ font-family:'Be Vietnam Pro'; font-weight:700; font-size:48px; letter-spacing:0.14em; color:{ink0}; opacity:0.85; text-transform:uppercase; margin-top:-20px; white-space:nowrap; }}
        """

    elif arch == "hybrid_graphic_poster":
        ill_path = Path(spec["illustration_path"])
        if not ill_path.is_absolute():
            ill_path = ROOT / ill_path
        ink_mode = spec.get("illustration_ink_mode", "full_color")
        data_uri = strip_white_bg_to_data_uri(ill_path, ink_mode=ink_mode, tint_hex=ink0)
        head_txt = html.escape(lines[0]["text"] if isinstance(lines[0], dict) else str(lines[0]))
        sub_txt = html.escape((lines[1]["text"] if isinstance(lines[1], dict) else str(lines[1])) if len(lines) > 1 else "").replace("\n", "<br/>")
        sig_html = f'<div class="hy-sig fit">{html.escape(signoff)}</div>' if signoff else ""
        body_html = f"""
          <div class="hy-head fit">{head_txt}</div>
          <img class="hy-art" src="{data_uri}" />
          <div class="hy-sub">{sub_txt}</div>
          {sig_html}
        """
        extra_css = f"""
        .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2560px; gap:36px; }}
        .hy-head {{ font-family:'Bungee', 'Archivo Black', 'Be Vietnam Pro'; font-weight:900; font-size:235px; line-height:1.02; color:{ink0}; text-transform:uppercase; letter-spacing:0.01em; white-space:nowrap; }}
        .hy-art {{ max-width:1750px; max-height:1550px; width:auto; height:auto; object-fit:contain; }}
        .hy-sub {{ font-family:'Be Vietnam Pro'; font-weight:800; font-size:96px; line-height:1.22; color:{ink1}; text-transform:uppercase; letter-spacing:0.02em; max-width:2300px; }}
        .hy-sig {{ font-family:'Be Vietnam Pro'; font-weight:800; font-size:52px; letter-spacing:0.12em; color:{ink0}; text-transform:uppercase; margin-top:12px; white-space:nowrap; }}
        """

    elif arch in HL.HAND_ARCHETYPES:
        body_html, extra_css, _used = HL.build_hand(spec, ink0, ink1, signoff)
        hand_js = HL.FIT_JS

    else:
        raise ValueError(f"Unknown layout_archetype: {arch}")

    # optional hand-inked edge roughness on the classic archetypes too:  "texture": "hand_ink"
    if arch not in HL.HAND_ARCHETYPES and spec.get("texture") == "hand_ink":
        import hashlib
        seed = int(hashlib.sha1(spec["concept_id"].encode()).hexdigest()[:4], 16) % 97
        body_html = HL.ROUGH_FILTER.format(seed=seed, scale=5) + body_html
        extra_css += "\n.stage{filter:url(#rough);}\n"

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<style>
{fonts_css}
{hand_css}
* {{ box-sizing: border-box; }}
html, body {{ margin:0; padding:0; width:3000px; height:3600px; background:transparent; display:flex; align-items:center; justify-content:center; overflow:hidden; }}
{extra_css}
</style>
</head>
<body>
<div class="stage">
{body_html}
</div>
<script>
// Auto-fit any wide single-line elements cleanly inside stage width (2520px)
document.querySelectorAll('.fit').forEach(el => {{
  const maxW = 2500;
  let fs = parseFloat(getComputedStyle(el).fontSize);
  while (el.scrollWidth > maxW && fs > 42) {{
    fs *= 0.94;
    el.style.fontSize = fs + 'px';
  }}
}});
// Also scale echo layers if echo-ghost overflows
const ghost = document.querySelector('.echo-ghost');
if (ghost) {{
  let fs = parseFloat(getComputedStyle(ghost).fontSize);
  while (ghost.scrollWidth > 2500 && fs > 60) {{
    fs *= 0.94;
    ghost.style.fontSize = fs + 'px';
    document.querySelectorAll('.echo-layer').forEach(l => l.style.fontSize = fs + 'px');
  }}
}}
{hand_js}
</script>
</body>
</html>
"""


def render_batch(specs: list[dict], out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 3000, "height": 3600}, device_scale_factor=1)
        for spec in specs:
            cid = spec["concept_id"]
            html_str = render_archetype_html(spec)
            html_path = out_dir / f"{cid}_source.html"
            html_path.write_text(html_str, encoding="utf-8")

            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(120)

            full_png = out_dir / f"{cid}_print_300dpi.png"
            page.screenshot(path=str(full_png), omit_background=True)

            # Create tight-cropped RGBA + high-contrast preview card
            with Image.open(full_png) as im:
                im = im.convert("RGBA")
                arr = np.asarray(im)
                ys, xs = np.where(arr[:, :, 3] > 8)
                if len(ys):
                    pad = 36
                    y0 = max(0, int(ys.min()) - pad)
                    y1 = min(arr.shape[0], int(ys.max()) + 1 + pad)
                    x0 = max(0, int(xs.min()) - pad)
                    x1 = min(arr.shape[1], int(xs.max()) + 1 + pad)
                    crop = Image.fromarray(arr[y0:y1, x0:x1], mode="RGBA")
                else:
                    crop = im
                rgba_path = out_dir / f"{cid}_artwork_rgba.png"
                crop.save(rgba_path)

                # Readable card (dark canvas if ink is bright, white canvas if ink is dark)
                a = arr[:, :, 3] > 120
                fg = arr[:, :, :3][a].astype(np.float32) if a.any() else np.array([[20, 20, 20]])
                lum = float(np.median(0.2126 * fg[:, 0] + 0.7152 * fg[:, 1] + 0.0722 * fg[:, 2]))
                bg_rgb = (18, 18, 20) if lum > 160 else (255, 255, 255)
                card = Image.new("RGB", (crop.width + 120, crop.height + 120), bg_rgb)
                card.paste(crop, (60, 60), crop)
                card.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
                card.save(out_dir / f"{cid}_card.png")

            print(f"[rendered] {cid} ({spec['layout_archetype']}) -> {full_png.name} & {rgba_path.name}")
        browser.close()


def main():
    ap = argparse.ArgumentParser(description="Render 300 DPI Vietnamese print artwork from concept specs.")
    ap.add_argument("spec_json", help="Concept spec JSON (single dict or list)")
    ap.add_argument("--out-dir", default=str(ROOT / "pipeline" / "demo_outputs"), help="Output directory")
    args = ap.parse_args()

    raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    specs = raw if isinstance(raw, list) else [raw]
    render_batch(specs, Path(args.out_dir))


if __name__ == "__main__":
    main()
