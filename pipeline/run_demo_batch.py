#!/usr/bin/env python3
"""
Step 5.5: End-to-End livay.studio Creative Print Pipeline Runner
Runs: 01_ideation_spec.py (originality & brand guard) -> 02_render_print.py (300 DPI RGBA)
      -> 03_mockup_studio.py (multi-colorway mockups) -> 6-concept showcase sheet.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/home/antigravity/hoimet_studio")
PIPELINE = ROOT / "pipeline"
BRAND_CONFIG_PATH = PIPELINE / "brand_config.json"
FONT_BOLD = PIPELINE / "fonts" / "Be_Vietnam_Pro_normal_700.ttf"
FONT_MED = PIPELINE / "fonts" / "Be_Vietnam_Pro_normal_500.ttf"


def load_brand_config() -> dict:
    if BRAND_CONFIG_PATH.exists():
        return json.loads(BRAND_CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "brand_name": "livay.studio",
        "display_name": "LIVAY.STUDIO",
        "showcase_title": "LIVAY.STUDIO — CREATIVE PRINT PIPELINE",
    }


def build_6_concept_showcase(specs: list[dict], out_dir: Path, showcase_name: str, title: str, cfg: dict):
    # 3 columns x 2 rows showing hero shirt mockup + isolated print badge per concept
    cols, rows = 3, 2
    cell_w, cell_h = 680, 960
    margin, gap, header_h = 44, 28, 120
    W = margin * 2 + cols * cell_w + (cols - 1) * gap
    H = margin + header_h + rows * cell_h + (rows - 1) * gap + margin

    board = Image.new("RGB", (W, H), (245, 243, 238))
    draw = ImageDraw.Draw(board)
    f_h1 = ImageFont.truetype(str(FONT_BOLD), 42)
    f_h2 = ImageFont.truetype(str(FONT_MED), 22)
    f_t = ImageFont.truetype(str(FONT_BOLD), 24)
    f_m = ImageFont.truetype(str(FONT_MED), 17)

    brand_name = cfg.get("brand_name", "livay.studio")
    draw.text((margin, margin), title, fill=(20, 20, 22), font=f_h1)
    draw.text((margin, margin + 54), f"{brand_name}  •  300 DPI Vietnamese Typography + Clean Sticker Illustration + Multi-Colorway Garment Compositing", fill=(95, 92, 86), font=f_h2)

    for idx, s in enumerate(specs[:6]):
        cid = s["concept_id"]
        r, c = idx // cols, idx % cols
        x0 = margin + c * (cell_w + gap)
        y0 = margin + header_h + r * (cell_h + gap)

        draw.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=18, fill=(255, 255, 255), outline=(224, 220, 212), width=2)

        # Find hero mockup
        mockups = sorted(out_dir.glob(f"{cid}_mockup_*.png"))
        if mockups:
            with Image.open(mockups[0]) as m:
                m = m.convert("RGB")
                m.thumbnail((cell_w - 24, 720), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - m.width) // 2
                py = y0 + 16
                board.paste(m, (px, py))

        # Inset small readable card preview at bottom-right of mockup
        card_p = out_dir / f"{cid}_card.png"
        if card_p.exists():
            with Image.open(card_p) as cp:
                cp = cp.convert("RGB")
                cp.thumbnail((220, 220), Image.Resampling.LANCZOS)
                bx, by = x0 + cell_w - cp.width - 20, y0 + 730 - cp.height
                draw.rounded_rectangle([bx - 6, by - 6, bx + cp.width + 6, by + cp.height + 6], radius=10, fill=(245, 243, 238), outline=(190, 185, 175), width=2)
                board.paste(cp, (bx, by))

        # Footer metadata
        ty = y0 + 755
        draw.text((x0 + 22, ty), f"{idx+1}. {s['title']}", fill=(20, 20, 22), font=f_t)
        draw.text((x0 + 22, ty + 38), f"Collection: {s['collection']}  •  {s['garment']}", fill=(85, 82, 76), font=f_m)
        draw.text((x0 + 22, ty + 68), f"Formula: {s['copy_formula']}", fill=(110, 106, 98), font=f_m)
        draw.text((x0 + 22, ty + 98), f"Archetype: {s['layout_archetype']} ({s['print_side']})", fill=(180, 62, 42), font=f_m)

    out_path = out_dir / showcase_name
    board.save(out_path, optimize=True)
    print(f"[DONE] Saved 6-concept showcase -> {out_path}")


def main():
    cfg = load_brand_config()
    default_title = f"{cfg.get('display_name', 'LIVAY.STUDIO')} — 6 ORIGINAL PRINT CONCEPTS"

    ap = argparse.ArgumentParser(description="Run full livay.studio creative print pipeline batch.")
    ap.add_argument("--spec", default=str(PIPELINE / "demo_concepts.json"))
    ap.add_argument("--out-dir", default=str(PIPELINE / "demo_outputs"))
    ap.add_argument("--showcase-name", default="demo_6_concepts_showcase.png")
    ap.add_argument("--title", default=default_title)
    ap.add_argument("--init-templates", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=== STAGE 1: Concept Validation & Originality Gate ===")
    subprocess.run([sys.executable, str(PIPELINE / "01_ideation_spec.py"), args.spec], check=True)

    print("\n=== STAGE 2: 300 DPI Vietnamese Artwork Rendering ===")
    subprocess.run([sys.executable, str(PIPELINE / "02_render_print.py"), args.spec, "--out-dir", str(out_dir)], check=True)

    print("\n=== STAGE 3: Multi-Colorway Shirt Mockup Studio ===")
    cmd3 = [sys.executable, str(PIPELINE / "03_mockup_studio.py"), args.spec, "--out-dir", str(out_dir)]
    if args.init_templates:
        cmd3.append("--init-templates")
    subprocess.run(cmd3, check=True)

    specs = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    build_6_concept_showcase(specs, out_dir, args.showcase_name, args.title, cfg)


if __name__ == "__main__":
    main()
