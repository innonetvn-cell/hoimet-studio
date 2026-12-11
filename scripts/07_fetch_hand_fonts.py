#!/usr/bin/env python3
"""
Fetch hand-drawn / brush / bubble / script Google Fonts that REALLY cover Vietnamese, verify glyph coverage,
and register them for the print renderer.

Outputs
  pipeline/fonts/hand/<Family>.ttf              (variable weight when the family has a wght axis)
  pipeline/fonts/hand/hand_fonts.css            (@font-face rules)
  pipeline/fonts/hand/hand_fonts.json           (registry: family, style tag, weight range, coverage, uppercase-safe...)

Usage: python3 scripts/07_fetch_hand_fonts.py [--refresh]
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path("/home/antigravity/hoimet_studio")
OUT = ROOT / "pipeline" / "fonts" / "hand"
UA_OLD = "Mozilla/4.0"  # legacy UA makes Google serve plain TTF

# family -> style tag (marker = bold marker/brush punchline, bubble = rounded wobbly display,
#                      script = flowing hand-lettering, casual = notebook handwriting)
FAMILIES = {
    "Sedgwick Ave Display": "marker", "Protest Revolution": "marker", "Protest Riot": "marker",
    "Protest Strike": "marker", "Protest Guerrilla": "marker", "Road Rage": "marker", "Bangers": "marker",
    "Cherry Bomb One": "marker", "Barriecito": "marker", "Phudu": "marker", "Tilt Warp": "marker",
    "Comforter Brush": "marker", "Mansalva": "marker",
    "Gluten": "bubble", "Grandstander": "bubble", "Shantell Sans": "bubble", "Coiny": "bubble",
    "Sigmar One": "bubble", "Rowdies": "bubble", "Baloo 2": "bubble", "Agbalumo": "bubble",
    "Lemonada": "bubble", "Fuzzy Bubbles": "bubble",
    "Pacifico": "script", "Lobster": "script", "Sriracha": "script", "Charm": "script", "Merienda": "script",
    "Playball": "script", "Bad Script": "script", "Square Peg": "script", "Twinkle Star": "script",
    "Itim": "casual", "Mali": "casual", "Pangolin": "casual", "Playpen Sans": "casual", "Amatic SC": "casual",
    "Edu QLD Hand": "casual", "Mynerve": "casual", "Yomogi": "casual", "Sedgwick Ave": "casual",
}

# Modern grotesque / geometric sans PARTNERS ("không chân") to pair with the hand-drawn faces: contrast of
# skeleton (geometric/grotesque vs. pen-drawn) is what makes the pair read as intentional.
SANS = ["Plus Jakarta Sans", "Manrope", "Lexend", "Bricolage Grotesque", "Epilogue", "Archivo", "Unbounded",
        "Readex Pro", "Inter", "Montserrat", "Space Grotesk", "Familjen Grotesk", "Onest", "Hanken Grotesk", "Anybody"]
FAMILIES.update({f: "sans" for f in SANS})

# Curation after visual QA of the Vietnamese specimen (scripts/08_font_specimen.py):
#   dropped: Oi (illegible with tone marks), Kolker Brush, Tilt Warp (no đ), Hindi/other-subset-only fonts.
# role: headline = bold enough to carry the punchline;  accent = thin / flowing, used for setup, sub, signature, mixed-in words
ACCENT = {"Comforter Brush", "Fuzzy Bubbles", "Charm", "Playball", "Bad Script", "Square Peg", "Twinkle Star",
          "Mali", "Amatic SC", "Mynerve", "Yomogi", "Barriecito"}
# case: upper = looks right in ALL CAPS; mixed = use Sentence/Title case (caps run together / flourishy)
MIXED_CASE = {"Pacifico", "Lobster", "Playball", "Charm", "Comforter Brush", "Bad Script", "Square Peg", "Twinkle Star", "Mynerve"}

# Vietnamese stress test: every base vowel with every tone mark, upper + lower, plus đ Đ ơ ư ă â ê ô
VI_LOWER = ("àáảãạ ăằắẳẵặ âầấẩẫậ èéẻẽẹ êềếểễệ ìíỉĩị òóỏõọ ôồốổỗộ ơờớởỡợ ùúủũụ ưừứửữự ỳýỷỹỵ đ").replace(" ", "")
VI_TEST = VI_LOWER + VI_LOWER.upper()


def http(url: str, ua: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua or "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def load_meta() -> dict:
    raw = http("https://fonts.google.com/metadata/fonts").decode("utf-8")
    d = json.loads(raw[raw.index("{"):])
    return {f["family"]: f for f in d["familyMetadataList"]}


def css_url(family: str, meta: dict) -> str:
    fam = urllib.parse.quote_plus(family)
    axes = {a["tag"]: a for a in meta.get("axes", [])}
    if "wght" in axes:
        return f"https://fonts.googleapis.com/css2?family={fam}:wght@{int(axes['wght']['min'])}..{int(axes['wght']['max'])}"
    return f"https://fonts.googleapis.com/css2?family={fam}"


def coverage(path: Path) -> tuple[float, list[str]]:
    cmap = TTFont(str(path)).getBestCmap()
    missing = [c for c in VI_TEST if ord(c) not in cmap]
    return 1 - len(missing) / len(VI_TEST), missing


def x_height_ratio(path: Path) -> float:
    """x-height / em, used to match apparent size where two faces meet (Lupton / Rutter pairing method)."""
    f = TTFont(str(path))
    upm = f["head"].unitsPerEm
    os2 = f["OS/2"]
    xh = getattr(os2, "sxHeight", 0) or 0
    if not xh:
        try:
            gs = f.getGlyphSet()
            from fontTools.pens.boundsPen import BoundsPen
            bp = BoundsPen(gs)
            gs[f.getBestCmap()[ord("x")]].draw(bp)
            xh = bp.bounds[3]
        except Exception:  # noqa: BLE001
            xh = 0.5 * upm
    return round(xh / upm, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    meta = load_meta()
    registry, css_blocks, bad = [], [], []
    for fam, tag in FAMILIES.items():
        m = meta.get(fam)
        if not m or "vietnamese" not in m.get("subsets", []):
            bad.append((fam, "no vietnamese subset in Google metadata"))
            continue
        fname = re.sub(r"\W+", "_", fam) + ".ttf"
        path = OUT / fname
        wmin, wmax = 400, 400
        axes = {a["tag"]: a for a in m.get("axes", [])}
        if "wght" in axes:
            wmin, wmax = int(axes["wght"]["min"]), int(axes["wght"]["max"])
        if args.refresh or not path.exists():
            try:
                css = http(css_url(fam, m), UA_OLD).decode("utf-8")
                urls = re.findall(r"url\((https://[^)]+\.ttf)\)", css)
                if not urls:
                    raise RuntimeError("no ttf url in css")
                path.write_bytes(http(urls[-1]))
            except Exception as e:  # noqa: BLE001
                bad.append((fam, f"download failed: {e}"))
                continue
        cov, missing = coverage(path)
        if cov < 0.995:
            bad.append((fam, f"Vietnamese coverage {cov:.1%}, missing {''.join(missing[:12])}"))
            path.unlink(missing_ok=True)
            continue
        weight = f"{wmin} {wmax}" if wmax > wmin else "400"
        css_blocks.append(
            f"@font-face {{ font-family:'{fam}'; font-style:normal; font-weight:{weight}; font-display:swap; "
            f"src:url('{fname}') format('truetype'); }}"
        )
        registry.append({
            "family": fam, "style": tag, "file": fname, "weight_min": wmin, "weight_max": wmax,
            "vietnamese_coverage": round(cov, 4), "category": m.get("category"),
            "x_height": x_height_ratio(path),
            "role": "partner" if tag == "sans" else ("accent" if fam in ACCENT else "headline"),
            "case": "mixed" if fam in MIXED_CASE else "upper",
        })
    (OUT / "hand_fonts.css").write_text("\n".join(css_blocks) + "\n", encoding="utf-8")
    (OUT / "hand_fonts.json").write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    print(f"[fonts] {len(registry)} OK  {dict(Counter(r['style'] for r in registry))}")
    for fam, why in bad:
        print(f"[skip] {fam}: {why}")


if __name__ == "__main__":
    sys.exit(main())
