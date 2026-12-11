#!/usr/bin/env python3
"""
OCR gate for AI-printed model photos.

The image model reproduces big headline text well but can garble the small lines (sub, signature). This module
reads the shirt region with Tesseract (vie+eng), fuzzy-matches it against every text unit of the spec and reports
which units are wrong.

    python3 pipeline/model_verify.py concepts.json CID=photo.jpg [CID=photo.jpg ...] [--min 82] [--debug]

Exit code 0 = all photos pass, 1 = at least one failed. Importable: verify(spec, photo_path) -> dict.
"""
import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rapidfuzz import fuzz

PIPE = Path(__file__).resolve().parent


def _mm():
    sp = importlib.util.spec_from_file_location("mm04", PIPE / "04_model_mockup.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


def resolve_tokens(text: str) -> str:
    cfg = json.loads((PIPE / "brand_config.json").read_text(encoding="utf-8"))
    flat = {}

    def walk(d):
        for k, v in d.items():
            if isinstance(v, dict):
                walk(v)
            elif isinstance(v, str):
                flat[k] = v
    walk(cfg)
    m = {"brand_handle": cfg.get("handle") or flat.get("handle") or "@livay.studio",
         "brand_cursive": flat.get("cursive_signature") or flat.get("cursive") or "livay.studio",
         "brand_display": flat.get("display_name") or "LIVAY.STUDIO",
         "brand_name": flat.get("brand_name") or flat.get("name") or "livay.studio"}
    return re.sub(r"\{\{(\w+)\}\}", lambda g: m.get(g.group(1), "livay.studio"), text or "")


def expected_units(spec: dict) -> list[dict]:
    """Text units that must be readable on the shirt. kind: big (headline, strict) or small (sub / signature)."""
    units = []
    for ln in spec.get("lines", []):
        if isinstance(ln, dict) and ln.get("segments"):
            for sg in ln["segments"]:
                t = sg.get("text", "")
                units.append({"text": t, "kind": "big" if sg.get("role") in ("big", None) else "small"})
        else:
            txt = ln.get("text", "") if isinstance(ln, dict) else str(ln)
            role = (ln.get("role") if isinstance(ln, dict) else None) or "punchline"
            for part in txt.split("\n"):
                units.append({"text": part, "kind": "small" if role in ("sub", "setup") else "big"})
    for key in ("brand_signoff", "top_handle"):
        for part in re.split(r"•", resolve_tokens(spec.get(key, ""))):
            if part.strip():
                units.append({"text": part.strip(), "kind": "small", "strict": True})
    return [u for u in units if len(norm(u["text"])) >= 4]


def ocr_text(crop_rgb: np.ndarray, thorough: bool = False) -> str:
    """Tier 1 (fast): 2 passes. Tier 2 (thorough=True): the other preprocess variants / page modes."""
    import os
    import pytesseract
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    g = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)
    f = 2.0 if max(g.shape) > 1400 else 2.5
    g = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    cl = cv2.createCLAHE(3.0, (8, 8)).apply(g)
    # colour-distance-from-shirt map: isolates ink of ANY hue/contrast (peach on grey, cream on black) as dark-on-light
    lab = cv2.cvtColor(cv2.resize(crop_rgb, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC), cv2.COLOR_RGB2LAB).astype(np.float32)
    med = np.median(lab.reshape(-1, 3), axis=0)
    dist = np.sqrt(((lab - med) ** 2).sum(-1))
    dist = cv2.GaussianBlur(dist, (0, 0), 1.0)
    d8 = np.clip(dist / max(1.0, np.percentile(dist, 99.5)) * 255, 0, 255).astype(np.uint8)
    ink = 255 - d8
    _, ink_bin = cv2.threshold(ink, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    jobs = [(g, 11), (255 - cl, 11), (ink, 11), (ink_bin, 11)]
    if thorough:
        jobs += [(255 - g, 11), (cl, 11), (g, 6), (255 - cl, 6), (ink, 6), (ink_bin, 6)]
    return "\n".join(pytesseract.image_to_string(im, lang="vie+eng", config=f"--psm {psm}") for im, psm in jobs)


def verify(spec: dict, photo_path: str, min_score: int = 82, debug_dir: Path | None = None, ref_path: str | None = None) -> dict:
    """OCR the shirt in `photo_path` and compare every text unit of `spec` against what Tesseract can read in the
    flat artwork crop (`ref_path`, default {cid}_print_ref.png next to the photo). Stylised hand fonts are hard for
    Tesseract, so the bar for a unit is min(min_score, ref_score - 10); a unit the reference itself cannot be read
    from (ref_score < 55) is reported as `unverifiable` (not failed) and must be eyeballed."""
    mm = _mm()
    photo = np.asarray(Image.open(photo_path).convert("RGB"))
    H, W = photo.shape[:2]
    sc = min(1.0, 1024 / max(H, W))            # segment on a small copy (memory), crop from the full-res photo
    small = cv2.resize(photo, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if sc < 1 else photo
    mask = mm.cloth_mask(small)
    if mask is None:
        crop = photo
    else:
        ys, xs = np.where(mask > 0)
        y0, y1, x0, x1 = (int(v / sc) for v in (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1))
        crop = photo[y0:min(H, y1), x0:min(W, x1)]
    if debug_dir:
        Image.fromarray(crop).save(debug_dir / f"{spec['concept_id']}_ocr_crop.png")
    units = expected_units(spec)

    def score_all(img, floor):
        raw = ocr_text(img)
        res = [fuzz.partial_ratio(norm(u["text"]), norm(raw)) if raw.strip() else 0 for u in units]
        if any(r < floor for r in res):                # only pay for the slow tier when something is missing
            raw += "\n" + ocr_text(img, thorough=True)
            res = [fuzz.partial_ratio(norm(u["text"]), norm(raw)) if raw.strip() else 0 for u in units]
        return res

    ref_file = Path(ref_path) if ref_path else Path(photo_path).parent / f"{spec['concept_id']}_print_ref.png"
    ref_scores = None
    if ref_file.exists():
        ref_scores = score_all(np.asarray(Image.open(ref_file).convert("RGB")), min_score)
    got = score_all(crop, min_score if ref_scores is None else 0 + min_score)
    res = []
    for i, u in enumerate(units):
        r = None if ref_scores is None else ref_scores[i]
        if r is not None and r < 55:
            status, ok = "unverifiable", True
            thr = None
        else:
            thr = min_score if r is None else min(min_score, r - 10)
            if u.get("strict"):                      # brand strings: one wrong letter is a visible defect
                thr = max(thr, 90 if r is None else min(90, r - 5))
            ok = got[i] >= thr
            status = "ok" if ok else "bad"
        res.append({"text": u["text"], "kind": u["kind"], "score": round(float(got[i]), 1),
                    "ref": None if r is None else round(float(r), 1), "need": None if thr is None else round(float(thr), 1),
                    "status": status, "ok": ok})
    big_ok = all(r["ok"] for r in res if r["kind"] == "big")
    small_bad = [r["text"] for r in res if r["kind"] == "small" and not r["ok"]]
    unver = [r["text"] for r in res if r["status"] == "unverifiable"]
    return {"concept_id": spec["concept_id"], "pass": big_ok and not small_bad, "big_ok": big_ok,
            "bad_small": small_bad, "unverifiable": unver, "units": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec_json")
    ap.add_argument("photo", nargs="+", help="CID=path")
    ap.add_argument("--min", type=int, default=82)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    raw = json.loads(Path(a.spec_json).read_text(encoding="utf-8"))
    specs = {s["concept_id"]: s for s in (raw if isinstance(raw, list) else [raw])}
    dbg = Path("/tmp") if a.debug else None
    ok_all = True
    for item in a.photo:
        cid, _, path = item.partition("=")
        r = verify(specs[cid], path, a.min, dbg)
        ok_all &= r["pass"]
        print(f"[{'PASS' if r['pass'] else 'FAIL'}] {cid}")
        for u in r["units"]:
            tag = {"ok": "ok ", "bad": "BAD", "unverifiable": "?? "}[u["status"]]
            print(f"    {tag} got={u['score']:5.1f} ref={u['ref'] if u['ref'] is not None else '-':>5} need={u['need'] if u['need'] is not None else '-':>5} {u['kind']:5s} {u['text']!r}")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
