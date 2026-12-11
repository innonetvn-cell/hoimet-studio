#!/usr/bin/env python3
"""Render a Vietnamese specimen sheet of every registered hand-drawn font (visual QA of tone-mark stacking).
Usage: python3 scripts/08_font_specimen.py [--out DIR]   -> DIR/hand_fonts_specimen_{1..n}.png"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("/home/antigravity/hoimet_studio")
FD = ROOT / "pipeline" / "fonts" / "hand"
UP = "TƯỞNG ĐI LÀM ĐỂ THOÁT NGHÈO ẮẶỒỞỪỮ"
LO = "Ai ngờ thoát vị đĩa đệm, ếch ộp ọp ưởn ẹo"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/specimen")
    ap.add_argument("--per", type=int, default=14)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    reg = json.loads((FD / "hand_fonts.json").read_text(encoding="utf-8"))
    css = (FD / "hand_fonts.css").read_text(encoding="utf-8").replace("url('", f"url('file://{FD}/")
    pages = [reg[i:i + args.per] for i in range(0, len(reg), args.per)]
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": 1700, "height": 1000})
        for n, chunk in enumerate(pages, 1):
            rows = "".join(
                f"<div class='r'><div class='t'>{f['family']} · {f['style']}</div>"
                f"<div class='u' style=\"font-family:'{f['family']}';font-weight:{min(f['weight_max'], 700) if f['weight_max'] > 400 else 400}\">{UP}</div>"
                f"<div class='l' style=\"font-family:'{f['family']}'\">{LO}</div></div>"
                for f in chunk
            )
            html = f"<html><meta charset=utf-8><style>{css}body{{margin:20px;background:#fff;color:#111;width:1660px}}"
            html += ".r{border-bottom:1px solid #ddd;padding:6px 0}.t{font:12px monospace;color:#888}.u{font-size:54px;line-height:1.35}.l{font-size:40px;line-height:1.3}</style>"
            html += f"<body>{rows}</body></html>"
            hp = out / f'_specimen_{n}.html'
            hp.write_text(html, encoding='utf-8')
            pg.goto(hp.resolve().as_uri(), wait_until='load')
            pg.wait_for_timeout(500)
            pg.evaluate("() => document.fonts.ready")
            pg.screenshot(path=str(out / f"hand_fonts_specimen_{n}.png"), full_page=True)
        b.close()
    print(f"[specimen] {len(pages)} sheets -> {out}")


if __name__ == "__main__":
    main()
