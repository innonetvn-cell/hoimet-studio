#!/usr/bin/env python3
"""
Step 5.5: End-to-End livay.studio Creative Print Pipeline Runner
Runs: 01_ideation_spec.py (originality & brand guard) -> 02_render_print.py (300 DPI RGBA)
      -> 03_mockup_studio.py (multi-colorway mockups) -> 6-concept showcase sheet.
"""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter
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


def norm_key(s: str) -> str:
    s = (s or "").replace("đ", "d").replace("Đ", "D").lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", s))


def slugify(s: str) -> str:
    return norm_key(s).replace(" ", "_")


def parse_collection_args(values: list[str] | None) -> list[str]:
    """--collection may be repeated and/or comma-separated."""
    out = []
    for v in values or []:
        out.extend(p.strip() for p in v.split(",") if p.strip())
    return out


def filter_specs_by_collection(specs: list[dict], wanted: list[str]) -> tuple[list[dict], list[str]]:
    """Accent/case-insensitive match on spec['collection']. Returns (specs, unmatched names)."""
    keys = {norm_key(w): w for w in wanted}
    kept = [s for s in specs if norm_key(s.get("collection", "")) in keys]
    found = {norm_key(s.get("collection", "")) for s in kept}
    unmatched = [orig for k, orig in keys.items() if k not in found]
    return kept, unmatched


def print_collections(specs: list[dict]):
    cnt = Counter(s.get("collection", "(none)") for s in specs)
    print(f"[collections] {len(cnt)} collections / {len(specs)} concepts in spec:")
    for name, n in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
        ids = ", ".join(s["concept_id"] for s in specs if s.get("collection") == name)
        print(f"  - {name}  ({n})  [{ids}]  slug={slugify(name)}")


def build_6_concept_showcase(specs: list[dict], out_dir: Path, showcase_name: str, title: str, cfg: dict):
    # 3 columns x 2 rows showing hero shirt mockup + isolated print badge per concept
    shown = specs[:6]
    cols = max(1, min(3, len(shown)))
    rows = max(1, -(-len(shown) // cols))
    cell_w, cell_h = 680, 960
    margin, gap, header_h = 44, 28, 120
    grid_w = cols * cell_w + (cols - 1) * gap
    W = max(margin * 2 + grid_w, 1560)  # keep room for the title when only 1-2 concepts are shown
    x_off = (W - margin * 2 - grid_w) // 2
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

    for idx, s in enumerate(shown):
        cid = s["concept_id"]
        r, c = idx // cols, idx % cols
        x0 = margin + x_off + c * (cell_w + gap)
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
    print(f"[DONE] Saved {len(shown)}-concept showcase -> {out_path}")


def main():
    cfg = load_brand_config()
    default_title = f"{cfg.get('display_name', 'LIVAY.STUDIO')} — 6 ORIGINAL PRINT CONCEPTS"

    ap = argparse.ArgumentParser(description="Run full livay.studio creative print pipeline batch.")
    ap.add_argument("--spec", default=str(PIPELINE / "demo_concepts.json"))
    ap.add_argument("--out-dir", default=str(PIPELINE / "demo_outputs"))
    ap.add_argument("--showcase-name", default="demo_6_concepts_showcase.png")
    ap.add_argument("--title", default=default_title)
    ap.add_argument("--init-templates", action="store_true")
    ap.add_argument("--collection", action="append",
                    help="Only render concepts of this collection (accent-insensitive; repeat or comma-separate for several)")
    ap.add_argument("--pairs", type=int, default=0, help="stage 4: plan N concepts in a two-person scene")
    ap.add_argument("--no-hand-quota", action="store_true", help="skip the 1/3 hand_* archetype rule (legacy batches / single-collection tests)")
    ap.add_argument("--list-collections", action="store_true", help="List collections in --spec and exit")
    args = ap.parse_args()

    all_specs = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    if isinstance(all_specs, dict):
        all_specs = [all_specs]

    if args.list_collections:
        print_collections(all_specs)
        return

    wanted = parse_collection_args(args.collection)
    spec_path = args.spec
    out_dir = Path(args.out_dir)
    title_arg, showcase_name = args.title, args.showcase_name
    if wanted:
        specs, unmatched = filter_specs_by_collection(all_specs, wanted)
        if unmatched:
            print(f"[ERROR] No concept in {args.spec} for collection(s): {', '.join(unmatched)}")
            print_collections(all_specs)
            sys.exit(2)
        label = " + ".join(dict.fromkeys(s["collection"] for s in specs))
        slug = "_".join(dict.fromkeys(slugify(s["collection"]) for s in specs))
        if args.out_dir == str(PIPELINE / "demo_outputs"):
            out_dir = PIPELINE / "collection_outputs" / slug
        else:
            out_dir = Path(args.out_dir) / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        spec_path = str(out_dir / "_filtered_concepts.json")
        Path(spec_path).write_text(json.dumps(specs, ensure_ascii=False, indent=2), encoding="utf-8")
        if title_arg == default_title:
            title_arg = f"{cfg.get('display_name', 'LIVAY.STUDIO')} • {label}"
        if showcase_name == "demo_6_concepts_showcase.png":
            showcase_name = f"showcase_{slug}.png"
        print(f"[collection] {label}: {len(specs)}/{len(all_specs)} concepts -> {out_dir}")
    else:
        specs = all_specs
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=== STAGE 1: Concept Validation & Originality Gate ===")
    subprocess.run([sys.executable, str(PIPELINE / "01_ideation_spec.py"), spec_path]
                   + (["--no-hand-quota"] if args.no_hand_quota or args.collection else []), check=True)

    print("\n=== STAGE 2: 300 DPI Vietnamese Artwork Rendering ===")
    subprocess.run([sys.executable, str(PIPELINE / "02_render_print.py"), spec_path, "--out-dir", str(out_dir)], check=True)

    print("\n=== STAGE 3: Multi-Colorway Shirt Mockup Studio ===")
    cmd3 = [sys.executable, str(PIPELINE / "03_mockup_studio.py"), spec_path, "--out-dir", str(out_dir)]
    if args.init_templates:
        cmd3.append("--init-templates")
    subprocess.run(cmd3, check=True)

    print("\n=== STAGE 4: Model-mockup plan (scene / casting / shirt colour / prompts / print reference) ===")
    subprocess.run([sys.executable, str(PIPELINE / "04_model_mockup.py"), spec_path, "--out-dir", str(out_dir),
                    "--pairs", str(args.pairs)], check=True)
    print("   next: generate the photos with the image model, then QA/retry:  python3 pipeline/05_generate_model_photos.py "
          f"{spec_path} --dir {out_dir}/model_mockups --backend gemini|flow|none")

    build_6_concept_showcase(specs, out_dir, showcase_name, title_arg, cfg)


if __name__ == "__main__":
    main()
