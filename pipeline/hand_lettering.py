#!/usr/bin/env python3
"""
livay.studio hand-lettering engine (Vietnamese hand-drawn / wobbly / mixed-font print layouts).

Used by 02_render_print.py for the `hand_*` layout archetypes:

  hand_marker_stack   setup (casual) -> PUNCHLINE (marker/brush, wobbly letters + scribble underline) -> sub -> signature
  hand_script_swash   flowing script punchline bent on an arc, sparkles, casual setup/sub
  hand_bubble_wobble  fat bubble letters jumping on the baseline, sticker outline + hard offset shadow
  hand_notebook_doodle  notebook handwriting with a hand-drawn circle / arrow / star around the punchline
  hand_mix_ransom     every word in a different hand-drawn font (size / tilt / colour mixed) = "phối hợp"

Fonts: pipeline/fonts/hand/ (40 Google fonts verified for full Vietnamese coverage, see scripts/07_fetch_hand_fonts.py).
Everything is deterministic: the font pair / wobble / doodles are seeded from concept_id, so re-rendering a concept
gives the same artwork, while two concepts never look alike.
Spec overrides:  "hand_fonts": {"headline": "Gluten", "accent": "Itim", "mix": ["Gluten","Pacifico",...]},
                 "wobble": 0.0..2.0 (default 1.0),  "texture": "hand_ink" | "none"
"""
import hashlib
import html
import json
import math
import random
import re
import unicodedata
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
HAND_DIR = ROOT / "pipeline" / "fonts" / "hand"

HAND_ARCHETYPES = {
    "hand_marker_stack", "hand_script_swash", "hand_bubble_wobble", "hand_notebook_doodle", "hand_mix_ransom", "hand_sans_duo",
}


# ---------------------------------------------------------------------------
# registry / font picking
# ---------------------------------------------------------------------------
def load_registry() -> list[dict]:
    return json.loads((HAND_DIR / "hand_fonts.json").read_text(encoding="utf-8"))


def hand_fonts_css() -> str:
    css = (HAND_DIR / "hand_fonts.css").read_text(encoding="utf-8")
    return re.sub(r"url\('([^']+\.ttf)'\)", lambda m: f"url('file://{(HAND_DIR / m.group(1)).resolve()}')", css)


def base_id(spec: dict) -> str:
    """concept_id without the '__ink<hash>' suffix that 03_mockup_studio adds for per-shirt-colour ink variants,
    so fonts / wobble / layout stay identical across all colourways of one design."""
    return re.sub(r"__ink[0-9a-f]+$", "", spec["concept_id"])


def rng_for(spec: dict, salt: str = "") -> random.Random:
    h = hashlib.sha1(f"{base_id(spec)}:{salt}".encode()).hexdigest()
    return random.Random(int(h[:12], 16))


def _by_name(reg: list[dict], name: str) -> dict | None:
    return next((f for f in reg if f["family"].lower() == name.lower()), None)


def pick_font(reg, rng, spec, key, styles, role=None, exclude=()):
    ov = (spec.get("hand_fonts") or {}).get(key)
    if ov and _by_name(reg, ov):
        return _by_name(reg, ov)
    pool = [f for f in reg if f["style"] in styles and (role is None or f["role"] == role) and f["family"] not in exclude]
    return rng.choice(pool or reg)


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def apply_case(text: str, font: dict) -> str:
    text = nfc(text)
    if font["case"] == "upper":
        return text.upper()
    # mixed-case fonts: sentence case unless the writer already used mixed case
    if text.isupper():
        t = text.lower()
        return t[:1].upper() + t[1:]
    return text


def font_css(font: dict, weight: int | None = None) -> str:
    w = weight or 700
    w = max(font["weight_min"], min(font["weight_max"], w))
    extra = "letter-spacing:0.06em;" if font["style"] == "sans" else "word-spacing:0.14em;"
    return f"font-family:'{font['family']}', 'Be Vietnam Pro', sans-serif; font-weight:{w}; font-synthesis:none; {extra}"


def fs(px: float, font: dict) -> int:
    """Nominal size -> actual size. Sans partners are sized by x-height so they sit at the same apparent size
    as a typical hand face (x-height ~0.55) and uppercase tracking doesn't make them overpower the hand lettering."""
    if font["style"] == "sans":
        return int(round(px * 0.84 * 0.55 / max(0.4, font.get("x_height", 0.53))))
    return int(round(px))


def xh_match(px: float, base: dict, other: dict) -> int:
    """Size for `other` so its x-height equals `base`'s at size px (Lupton/Rutter: match apparent size at the join)."""
    return int(round(px * base.get("x_height", 0.5) / max(0.3, other.get("x_height", 0.5))))


def pick_accent(reg, rng, spec, hl, styles, role=None):
    """Second face next to the hand-drawn headline. Default = modern sans partner (contrast of skeleton:
    pen-drawn vs geometric/grotesque, per the typeface-pairing skill); spec "pairing":"hand" keeps an all-hand pair."""
    if spec.get("pairing", "sans") == "sans":
        return pick_font(reg, rng, spec, "partner", {"sans"}, "partner", exclude={hl["family"]})
    return pick_font(reg, rng, spec, "accent", styles, role, exclude={hl["family"]})


# ---------------------------------------------------------------------------
# text helpers: wobbly letters
# ---------------------------------------------------------------------------
def wobble_html(text: str, rng: random.Random, amp: float = 1.0, rot: float = 5.0, dy: float = 0.06,
                scale: float = 0.07, arc: float = 0.0, arc_drop: float = 0.0) -> str:
    """Wrap each glyph in an inline-block span with a small seeded rotate / lift / scale (and optional arc)."""
    out = []
    for w in nfc(text).split(" "):
        if not w:
            continue
        chars = list(w)
        n = len(chars)
        spans = []
        for i, ch in enumerate(chars):
            t = (i - (n - 1) / 2) / max(1, (n - 1) / 2) if n > 1 else 0.0
            r = rng.uniform(-rot, rot) * amp + arc * t
            y = rng.uniform(-dy, dy) * amp - arc_drop * (1 - t * t)
            s = 1 + rng.uniform(-scale, scale) * amp
            spans.append(
                f'<span class="c" style="transform:translateY({y:.3f}em) rotate({r:.2f}deg) scale({s:.3f});">'
                f"{html.escape(ch)}</span>"
            )
        out.append('<span class="w">' + "".join(spans) + "</span>")
    return '<span class="sp"> </span>'.join(out)


def arc_words_html(text: str, rng: random.Random, bend: float = 26.0, drop: float = 0.16, amp: float = 0.4) -> str:
    """Whole-phrase arc (letters fan out along a smile/frown curve) with a touch of hand jitter."""
    chars = list(nfc(text))
    n = len(chars)
    spans = []
    for i, ch in enumerate(chars):
        t = (i - (n - 1) / 2) / max(1, (n - 1) / 2) if n > 1 else 0.0
        r = bend * t + rng.uniform(-2.5, 2.5) * amp
        y = drop * (t * t) + rng.uniform(-0.03, 0.03) * amp  # em; positive = lower at the edges (frown-up arc)
        if ch == " ":
            spans.append('<span class="c sp" style="display:inline-block;width:0.28em;"></span>')
        else:
            spans.append(
                f'<span class="c" style="transform:translateY({y:.3f}em) rotate({r:.2f}deg);">{html.escape(ch)}</span>'
            )
    return "".join(spans)


# ---------------------------------------------------------------------------
# doodles (inline SVG, hand-jittered, seeded)
# ---------------------------------------------------------------------------
def _j(rng, a):
    return rng.uniform(-a, a)


def svg_squiggle(rng, w=1500, h=90, color="#111", sw=18) -> str:
    """Hand-drawn wavy / scribble underline."""
    pts = []
    n = 7
    for i in range(n + 1):
        x = 10 + (w - 20) * i / n
        y = h / 2 + (-1) ** i * (h * 0.28) + _j(rng, h * 0.12)
        pts.append((x, y))
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f} "
    for i in range(1, len(pts)):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        d += f"Q{(px + cx) / 2 + _j(rng, 14):.1f},{(py + cy) / 2 + _j(rng, h * .35):.1f} {cx:.1f},{cy:.1f} "
    # a second faster pass under it
    y2 = h * 0.88 + _j(rng, 6)
    d2 = f"M{40 + _j(rng, 12):.1f},{y2:.1f} Q{w * 0.35:.1f},{y2 - 16 + _j(rng, 6):.1f} {w * 0.62:.1f},{y2 + _j(rng, 6):.1f} T{w - 50 + _j(rng, 14):.1f},{y2 - 6 + _j(rng, 6):.1f}"
    return (f'<svg class="doodle" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">'
            f'<path d="{d}" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d2}" stroke="{color}" stroke-width="{sw * 0.7:.0f}" stroke-linecap="round" opacity="0.9"/></svg>')


def _lum(hexc: str) -> float:
    h = hexc.lstrip("#")[:6]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(hexc: str, other: str, t: float) -> str:
    a, b = hexc.lstrip("#")[:6], other.lstrip("#")[:6]
    return "#" + "".join(f"{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (0, 2, 4))


def svg_scribble_circle(rng, w=1800, h=620, color="#111", sw=16) -> str:
    """Loose hand-drawn ellipse that overshoots its start (like circling a word with a pen)."""
    cx, cy = w / 2, h / 2
    rx, ry = w / 2 - 30, h / 2 - 26
    pts = []
    turns = 1.12
    steps = 36
    for i in range(int(steps * turns) + 1):
        a = -2.4 + 2 * math.pi * turns * i / (steps * turns)
        grow = 1 + 0.035 * (i / steps)
        x = cx + rx * grow * math.cos(a) + _j(rng, 5)
        y = cy + ry * grow * math.sin(a) + _j(rng, 5)
        pts.append((x, y))
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (f'<svg class="doodle" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" fill="none">'
            f'<path d="{d}" stroke="{color}" stroke-width="{sw}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def svg_star(rng, size=150, color="#111", sw=12) -> str:
    cx = cy = size / 2
    pts = []
    for k in range(10):
        r = size * (0.46 if k % 2 == 0 else 0.2) + _j(rng, 3)
        a = -math.pi / 2 + k * math.pi / 5 + _j(rng, 0.05)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
    return (f'<svg class="doodle" width="{size}" height="{size}" viewBox="0 0 {size} {size}" fill="none">'
            f'<path d="{d}" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"/></svg>')


def svg_sparkle(rng, size=120, color="#111", sw=10) -> str:
    c = size / 2
    d = (f"M{c},{size * .06} L{c + _j(rng, 3)},{size * .94} M{size * .06},{c} L{size * .94},{c + _j(rng, 3)} "
         f"M{size * .26},{size * .26} L{size * .74},{size * .74} M{size * .74},{size * .26} L{size * .26},{size * .74}")
    return (f'<svg class="doodle" width="{size}" height="{size}" viewBox="0 0 {size} {size}" fill="none">'
            f'<path d="{d}" stroke="{color}" stroke-width="{sw}" stroke-linecap="round"/></svg>')


def svg_arrow(rng, w=420, h=200, color="#111", sw=14) -> str:
    d = (f"M14,{h * .8:.0f} C{w * .25:.0f},{h * .1:.0f} {w * .6:.0f},{h * .95:.0f} {w - 30:.0f},{h * .35:.0f} "
         f"M{w - 30:.0f},{h * .35:.0f} L{w - 110:.0f},{h * .22 + _j(rng, 6):.0f} "
         f"M{w - 30:.0f},{h * .35:.0f} L{w - 84:.0f},{h * .66 + _j(rng, 6):.0f}")
    return (f'<svg class="doodle" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">'
            f'<path d="{d}" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/></svg>')


# ---------------------------------------------------------------------------
# archetype builders  -> (body_html, extra_css, family_names_used)
# ---------------------------------------------------------------------------
def _split_lines(spec):
    """Normalise spec['lines'] to dict roles: setup[], punch[], sub[] (works with the other archetypes' shapes)."""
    setup, punch, sub = [], [], []
    for i, ln in enumerate(spec["lines"]):
        if isinstance(ln, dict) and ln.get("segments"):
            txt = " ".join(s.get("text", "") for s in ln["segments"])
            role = "punchline"
        elif isinstance(ln, dict):
            txt, role = ln.get("text", ""), ln.get("role")
        else:
            txt, role = str(ln), None
        txt = re.sub(r"\s+", " ", (txt or "")).strip()
        if not txt:
            continue
        if role is None:
            role = "punchline" if i == 0 else "sub"
        if role == "setup":
            setup.append(txt)
        elif role == "punchline":
            punch.append(txt)
        else:
            sub.append(txt)
    if not punch:  # use the longest line as punchline
        allt = setup + sub
        if allt:
            p = max(allt, key=len)
            punch = [p]
            (setup if p in setup else sub).remove(p)
    return setup, punch, sub


def build_marker_stack(spec, ink0, ink1, signoff, reg):
    rng = rng_for(spec, "marker")
    hl = pick_font(reg, rng, spec, "headline", {"marker", "bubble"}, "headline")
    ac = pick_accent(reg, rng, spec, hl, {"casual", "script"})
    amp = float(spec.get("wobble", 1.0))
    setup, punch, sub = _split_lines(spec)
    parts = []
    for t in setup:
        t = apply_case(t, ac)
        parts.append(f'<div class="setup" style="transform:rotate({rng.uniform(-3.2, -1):.2f}deg)">{html.escape(t)}</div>')
    for t in punch:
        t = apply_case(t, hl)
        parts.append(f'<div class="punch">{wobble_html(t, rng, amp * 0.9, rot=3.2, dy=0.035, scale=0.05)}</div>')
    parts.append(f'<div class="uline">{svg_squiggle(rng, 1500, 92, ink0, 17)}</div>')
    for t in sub:
        t = apply_case(t, ac)
        parts.append(f'<div class="subl" style="transform:rotate({rng.uniform(0.8, 2.4):.2f}deg)">{html.escape(t)}</div>')
    if signoff:
        parts.append(f'<div class="sig" style="transform:rotate(-3deg)">{html.escape(signoff)}</div>')
    body = "\n".join(parts)
    css = f"""
    .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; gap:30px; }}
    .setup {{ {font_css(ac, 600)} font-size:{fs(104, ac)}px; line-height:1.12; color:{ink0}; max-width:2300px; text-wrap:balance; }}
    .punch {{ {font_css(hl, 800)} font-size:300px; line-height:1.07; letter-spacing:-0.005em; color:{ink1}; text-wrap:balance; max-width:2480px; }}
    .uline {{ margin-top:-4px; }}
    .subl {{ {font_css(ac, 600)} font-size:{fs(96, ac)}px; line-height:1.18; color:{ink0}; max-width:2200px; text-wrap:balance; }}
    .sig {{ {font_css(ac, 700)} font-size:{fs(104, ac)}px; color:{ink0}; margin-top:12px; white-space:nowrap; }}
    """
    return body, css, [hl["family"], ac["family"]]


def build_script_swash(spec, ink0, ink1, signoff, reg):
    rng = rng_for(spec, "script")
    hl = pick_font(reg, rng, spec, "headline", {"script"}, "headline")
    ac = pick_accent(reg, rng, spec, hl, {"casual"})
    setup, punch, sub = _split_lines(spec)
    bend = rng.choice([-1, 1]) * rng.uniform(5.5, 9.5)
    parts = []
    if setup:
        parts.append(f'<div class="setup">{html.escape(apply_case(" ".join(setup), ac))}</div>')
    parts.append(f'<div class="spark l">{svg_sparkle(rng, 130, ink0)}</div>')
    for t in punch:
        t = apply_case(t, hl)
        # wrap long phrases into two arcs
        words = t.split(" ")
        if len(words) >= 5:
            half = (len(words) + 1) // 2
            chunks = [" ".join(words[:half]), " ".join(words[half:])]
        else:
            chunks = [t]
        for ci, ch in enumerate(chunks):
            b = bend * (1 if ci == 0 else 0.8)
            parts.append(f'<div class="swash">{arc_words_html(ch, rng, bend=b, drop=0.05 if b > 0 else -0.05, amp=0.6)}</div>')
    parts.append(f'<div class="uline">{svg_squiggle(rng, 1300, 80, ink1, 15)}</div>')
    if sub:
        parts.append(f'<div class="subl">{html.escape(apply_case(" ".join(sub), ac))}</div>')
    parts.append(f'<div class="spark r">{svg_star(rng, 150, ink1)}</div>')
    if signoff:
        parts.append(f'<div class="sig">{html.escape(signoff)}</div>')
    css = f"""
    .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; gap:20px; position:relative; }}
    .setup {{ {font_css(ac, 600)} font-size:{fs(100, ac)}px; letter-spacing:0.02em; color:{ink0}; max-width:2300px; text-wrap:balance; }}
    .swash {{ {font_css(hl, 700)} font-size:340px; line-height:1.12; color:{ink1}; white-space:nowrap; }}
    .swash .c {{ display:inline-block; transform-origin:50% 85%; }}
    .subl {{ {font_css(ac, 600)} font-size:{fs(100, ac)}px; line-height:1.2; color:{ink0}; max-width:2200px; text-wrap:balance; }}
    .sig {{ {font_css(hl, 400)} font-size:112px; color:{ink0}; margin-top:8px; white-space:nowrap; }}
    .spark.l {{ align-self:flex-start; margin-left:120px; margin-bottom:-60px; }}
    .spark.r {{ align-self:flex-end; margin-right:140px; margin-top:-30px; }}
    """
    return "\n".join(parts), css, [hl["family"], ac["family"]]


def build_bubble_wobble(spec, ink0, ink1, signoff, reg):
    rng = rng_for(spec, "bubble")
    hl = pick_font(reg, rng, spec, "headline", {"bubble"}, "headline")
    ac = pick_accent(reg, rng, spec, hl, {"casual", "bubble"}, "headline")
    amp = float(spec.get("wobble", 1.0))
    setup, punch, sub = _split_lines(spec)
    same = ink0.lower() == ink1.lower()
    parts = []
    if setup:
        parts.append(f'<div class="setup">{html.escape(apply_case(" ".join(setup), ac))}</div>')
    for t in punch:
        t = apply_case(t, hl)
        parts.append(f'<div class="bub">{wobble_html(t, rng, amp * 1.35, rot=7.5, dy=0.075, scale=0.10)}</div>')
    if sub:
        parts.append(f'<div class="subl" style="transform:rotate({rng.uniform(-2.2, 2.2):.2f}deg)">{html.escape(apply_case(" ".join(sub), ac))}</div>')
    if signoff:
        parts.append(f'<div class="sig">{html.escape(signoff)}</div>')
    # Dark shirt = light ink0. A dark accent outline would vanish into the shirt, so lift it and thicken the stroke.
    on_dark = _lum(ink0) > 0.55
    edge = ink1
    sw = 22
    if on_dark and _lum(ink1) < 0.32:
        edge = _mix(ink1, "#ffffff", 0.6)
        sw = 30
    outline = "" if same else f"-webkit-text-stroke:{sw}px {edge}; paint-order:stroke fill; "
    shadow = f"text-shadow:16px 18px 0 {edge};" if not same else f"text-shadow:14px 16px 0 {ink0}55;"
    css = f"""
    .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; gap:44px; }}
    .setup {{ {font_css(ac, 700)} font-size:{fs(96, ac)}px; color:{ink0}; max-width:2300px; text-wrap:balance; }}
    .bub {{ {font_css(hl, 800)} font-size:330px; line-height:1.04; color:{ink0}; {outline} {shadow} text-wrap:balance; max-width:2480px; letter-spacing:0.01em; }}
    .subl {{ {font_css(ac, 700)} font-size:{fs(92, ac)}px; line-height:1.18; color:{ink0}; max-width:2200px; text-wrap:balance; }}
    .sig {{ {font_css(ac, 700)} font-size:{fs(84, ac)}px; color:{ink0}; letter-spacing:0.06em; white-space:nowrap; }}
    """
    return "\n".join(parts), css, [hl["family"], ac["family"]]


def build_notebook_doodle(spec, ink0, ink1, signoff, reg):
    rng = rng_for(spec, "notebook")
    hl = pick_font(reg, rng, spec, "headline", {"casual", "marker"}, "headline")
    ac = pick_accent(reg, rng, spec, hl, {"casual", "script"})
    setup, punch, sub = _split_lines(spec)
    parts = []
    if setup:
        parts.append(f'<div class="setup" style="transform:rotate({rng.uniform(-2.5, -0.5):.2f}deg)">{html.escape(apply_case(" ".join(setup), ac))}</div>')
    ptxt = apply_case(" ".join(punch), hl)
    parts.append(
        f'<div class="pwrap"><div class="circ">{svg_scribble_circle(rng, 2380, 600, ink1, 17)}</div>'
        f'<div class="punch">{wobble_html(ptxt, rng, 0.5, rot=1.8, dy=0.02, scale=0.03)}</div>'
        f'<div class="ar">{svg_arrow(rng, 430, 210, ink1)}</div></div>'
    )
    if sub:
        parts.append(f'<div class="subl" style="transform:rotate({rng.uniform(0.5, 2):.2f}deg)">{html.escape(apply_case(" ".join(sub), ac))}</div>')
    parts.append(f'<div class="stars">{svg_star(rng, 140, ink1)}{svg_star(rng, 96, ink0)}{svg_sparkle(rng, 110, ink1)}</div>')
    if signoff:
        parts.append(f'<div class="sig" style="transform:rotate(-2deg)">{html.escape(signoff)}</div>')
    css = f"""
    .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; gap:40px; }}
    .setup {{ {font_css(ac, 600)} font-size:{fs(108, ac)}px; color:{ink0}; max-width:2300px; text-wrap:balance; }}
    .pwrap {{ position:relative; display:flex; align-items:center; justify-content:center; padding:84px 110px; max-width:2400px; }}
    .circ {{ position:absolute; inset:0; display:flex; align-items:center; justify-content:center; }}
    .circ svg {{ width:100%; height:100%; }}
    .ar {{ position:absolute; right:-60px; bottom:-150px; transform:rotate(14deg); }}
    .punch {{ position:relative; {font_css(hl, 800)} font-size:270px; line-height:1.02; color:{ink0}; text-wrap:balance; max-width:2200px; }}
    .subl {{ {font_css(ac, 600)} font-size:{fs(100, ac)}px; line-height:1.2; color:{ink0}; max-width:2200px; text-wrap:balance; margin-top:70px; }}
    .stars {{ display:flex; gap:60px; align-items:center; }}
    .sig {{ {font_css(ac, 700)} font-size:{fs(96, ac)}px; color:{ink0}; white-space:nowrap; }}
    """
    return "\n".join(parts), css, [hl["family"], ac["family"]]


def build_mix_ransom(spec, ink0, ink1, signoff, reg):
    rng = rng_for(spec, "mix")
    amp = float(spec.get("wobble", 1.0))
    ov = (spec.get("hand_fonts") or {}).get("mix")
    if ov:
        pool = [f for f in (_by_name(reg, n) for n in ov) if f]
    else:
        heads = [f for f in reg if f["role"] == "headline"]
        pool = rng.sample(heads, min(6, len(heads)))
    ac = pick_accent(reg, rng, spec, pool[0], {"casual"})
    setup, punch, sub = _split_lines(spec)
    parts = []
    if setup:
        parts.append(f'<div class="setup">{html.escape(apply_case(" ".join(setup), ac))}</div>')
    words = " ".join(punch).split()
    spans, last = [], None
    ink_cycle = [ink0, ink1, ink0, ink1, ink1]
    for i, w in enumerate(words):
        cand = [f for f in pool if f["family"] != last] or pool
        f = rng.choice(cand)
        last = f["family"]
        size = rng.uniform(0.86, 1.28) * (1.18 if len(w) <= 3 else 1.0)
        rot = rng.uniform(-6, 6) * amp
        dy = rng.uniform(-0.07, 0.07) * amp
        col = ink_cycle[(i + rng.randint(0, 2)) % len(ink_cycle)]
        txt = apply_case(w, f)
        spans.append(
            f'<span class="mw" style="{font_css(f, 800)} font-size:{size:.2f}em; transform:translateY({dy:.3f}em) rotate({rot:.2f}deg); color:{col};">{html.escape(txt)}</span>'
        )
    parts.append('<div class="mix">' + " ".join(spans) + "</div>")
    if sub:
        parts.append(f'<div class="subl" style="transform:rotate({rng.uniform(-1.6, 1.6):.2f}deg)">{html.escape(apply_case(" ".join(sub), ac))}</div>')
    parts.append(f'<div class="uline">{svg_squiggle(rng, 1200, 76, ink1, 14)}</div>')
    if signoff:
        parts.append(f'<div class="sig">{html.escape(signoff)}</div>')
    css = f"""
    .stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; gap:36px; }}
    .setup {{ {font_css(ac, 600)} font-size:{fs(98, ac)}px; color:{ink0}; max-width:2300px; text-wrap:balance; }}
    .mix {{ font-size:250px; line-height:1.12; max-width:2500px; text-wrap:balance; }}
    .mw {{ display:inline-block; margin:0 0.05em; }}
    .subl {{ {font_css(ac, 600)} font-size:{fs(96, ac)}px; line-height:1.2; color:{ink0}; max-width:2200px; text-wrap:balance; }}
    .sig {{ {font_css(ac, 700)} font-size:{fs(90, ac)}px; color:{ink0}; white-space:nowrap; }}
    """
    return "\n".join(parts), css, [f["family"] for f in pool] + [ac["family"]]


def build_sans_duo(spec, ink0, ink1, signoff, reg):
    """Modern grotesk (no serifs) x hand-drawn: contrast of skeleton, shared weight. 3 recipes:
    overlay = bold sans setup + hand punchline overlapping it; keyword = sans sentence with one hand-drawn keyword;
    frame = tiny tracked sans around a big hand marker punchline."""
    rng = rng_for(spec, "duo")
    recipe = spec.get("duo_recipe") or rng.choice(["overlay", "keyword", "frame"])
    sans = pick_font(reg, rng, spec, "partner", {"sans"}, "partner")
    hand = pick_font(reg, rng, spec, "headline", {"script", "marker", "casual", "bubble"}, "headline")
    amp = float(spec.get("wobble", 1.0))
    setup, punch, sub = _split_lines(spec)
    ptxt = " ".join(punch)
    stext = " ".join(setup)
    subt = " ".join(sub)
    S = lambda t: html.escape(apply_case(t, sans).upper())
    parts = []
    base = f".stage {{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; width:2520px; position:relative; }}\n"
    tight = "letter-spacing:-0.015em;"
    if recipe == "overlay":
        if stext:
            parts.append(f'<div class="big">{S(stext)}</div>')
        parts.append(f'<div class="hp" style="transform:rotate({rng.choice([-1, 1]) * rng.uniform(3, 5.5):.2f}deg)">'
                     f'{wobble_html(apply_case(ptxt, hand), rng, amp * 0.8, rot=2.6, dy=0.03, scale=0.04)}</div>')
        if subt:
            parts.append(f'<div class="sm">{S(subt)}</div>')
        css = base + f"""
        .big {{ {font_css(sans, 800)} {tight} font-size:{fs(250, sans)}px; line-height:1.14; color:{ink0}; max-width:2480px; text-wrap:balance; }}
        .hp {{ {font_css(hand, 800)} font-size:{xh_match(300, sans, hand) if hand['style']=='sans' else 330}px; line-height:1.1; color:{ink1}; margin-top:-6px; position:relative; text-wrap:balance; max-width:2480px; }}
        .sm {{ {font_css(sans, 600)} letter-spacing:0.22em; font-size:{fs(84, sans)}px; color:{ink0}; margin-top:56px; max-width:2300px; text-wrap:balance; }}
        """
    elif recipe == "keyword":
        words = ptxt.split()
        kw = spec.get("accent_word")
        if kw and kw.lower() in [w.lower().strip(".,!?") for w in words]:
            idx = [w.lower().strip(".,!?") for w in words].index(kw.lower())
        else:
            idx = len(words) - 1
        out = []
        for i, w in enumerate(words):
            if i == idx:
                hw = apply_case(w, hand)
                out.append(f'<span class="kw">{wobble_html(hw, rng, amp * 0.7, rot=2.2, dy=0.03, scale=0.04)}</span>')
            else:
                out.append(f'<span class="sw">{html.escape(apply_case(w, sans).upper())}</span>')
        if stext:
            parts.append(f'<div class="sm top">{S(stext)}</div>')
        parts.append('<div class="line">' + " ".join(out) + "</div>")
        if subt:
            parts.append(f'<div class="sm">{S(subt)}</div>')
        css = base + f"""
        .line {{ max-width:2480px; line-height:1.16; text-wrap:balance; }}
        .sw {{ {font_css(sans, 800)} {tight} font-size:{fs(250, sans)}px; color:{ink0}; display:inline-block; margin:0 0.08em; }}
        .kw {{ {font_css(hand, 800)} font-size:{int(380 if hand['style'] != 'sans' else 300)}px; color:{ink1}; display:inline-block; transform:rotate({rng.choice([-1, 1]) * rng.uniform(3, 6):.2f}deg); margin:-0.1em 0.04em; position:relative; }}
        .sm {{ {font_css(sans, 600)} letter-spacing:0.22em; font-size:{fs(84, sans)}px; color:{ink0}; margin-top:56px; max-width:2300px; text-wrap:balance; }}
        .sm.top {{ margin:0 0 50px 0; }}
        """
    else:  # frame
        rule = f'<div class="rule" style="background:{ink0}"></div>'
        if stext:
            parts.append(f'<div class="frm">{rule}<div class="sm">{S(stext)}</div>{rule}</div>')
        parts.append(f'<div class="hp" style="transform:rotate({rng.uniform(-3, 3):.2f}deg)">'
                     f'{wobble_html(apply_case(ptxt, hand), rng, amp * 0.9, rot=3.0, dy=0.035, scale=0.05)}</div>')
        if subt:
            parts.append(f'<div class="frm">{rule}<div class="sm">{S(subt)}</div>{rule}</div>')
        css = base + f"""
        .stage {{ gap:84px; }}
        .frm {{ display:flex; align-items:center; gap:50px; width:2300px; }}
        .rule {{ flex:1; height:8px; }}
        .sm {{ {font_css(sans, 700)} letter-spacing:0.3em; font-size:{fs(84, sans)}px; color:{ink0}; white-space:nowrap; }}
        .hp {{ {font_css(hand, 800)} font-size:330px; line-height:1.1; color:{ink1}; text-wrap:balance; max-width:2480px; }}
        """
    if signoff:
        parts.append(f'<div class="sig">{html.escape(signoff)}</div>')
        css += f".sig {{ {font_css(sans, 700)} letter-spacing:0.28em; font-size:{fs(70, sans)}px; color:{ink0}; margin-top:50px; }}\n"
    return "\n".join(parts), css, [sans["family"], hand["family"]]


BUILDERS = {
    "hand_marker_stack": build_marker_stack,
    "hand_script_swash": build_script_swash,
    "hand_bubble_wobble": build_bubble_wobble,
    "hand_notebook_doodle": build_notebook_doodle,
    "hand_mix_ransom": build_mix_ransom,
    "hand_sans_duo": build_sans_duo,
}

# Hand-inked edge roughness (SVG displacement) - on by default for hand_* archetypes, opt-in for the others
ROUGH_FILTER = """<svg width="0" height="0" style="position:absolute"><filter id="rough" x="-5%" y="-5%" width="110%" height="110%">
<feTurbulence type="fractalNoise" baseFrequency="0.028" numOctaves="3" seed="{seed}" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="{scale}" xChannelSelector="R" yChannelSelector="G"/></filter></svg>"""

HAND_JS = """
.c{display:inline-block;transform-origin:50% 80%;} .w{display:inline-block;white-space:nowrap;} .sp{display:inline-block;width:0.26em;}
.doodle{display:block;overflow:visible;}
"""

FIT_JS = """
document.fonts.ready.then(() => {
  const st = document.querySelector('.stage');
  const r = st.getBoundingClientRect();
  const s = Math.min(1, 2520 / r.width, 3300 / r.height);
  if (s < 1) { st.style.transform = 'scale(' + s + ')'; st.style.transformOrigin = 'center center'; }
});
"""


def build_hand(spec: dict, ink0: str, ink1: str, signoff: str):
    arch = spec["layout_archetype"]
    reg = load_registry()
    body, css, used = BUILDERS[arch](spec, ink0, ink1, signoff, reg)
    texture = spec.get("texture", "hand_ink")
    seed = int(hashlib.sha1(base_id(spec).encode()).hexdigest()[:4], 16) % 97
    rough = ROUGH_FILTER.format(seed=seed, scale=7) if texture == "hand_ink" else ""
    if rough:
        css += "\n.stage{filter:url(#rough);}\n"
    return rough + body, HAND_JS + css, used
