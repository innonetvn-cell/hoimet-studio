#!/usr/bin/env python3
"""
Step 5.2: Concept Spec Validator & Originality / Anti-Duplication Gate
against the full crawled hoimet.co unique design archive.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"

VALID_ARCHETYPES = {
    "typo_punchline_stack",
    "typo_double_read",
    "typo_echo_kinetic",
    "typo_editorial_serif",
    "typo_two_tone_declaration",
    "hybrid_graphic_poster",
}

SLOP_PHRASES = [
    "hay cu mo di",
    "chinh phuc dinh cao",
    "nang luong tich cuc",
    "cuoc song tuoi dep",
    "khong gi la khong the",
    "moi ngay la mot mon qua",
]


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm_tokens(s: str) -> set[str]:
    ns = strip_accents(s.lower())
    return set(re.findall(r"[a-z0-9]+", ns))


def norm_text(s: str) -> str:
    ns = strip_accents(s.lower())
    return " ".join(re.findall(r"[a-z0-9]+", ns))


def load_reference_corpus() -> list[dict]:
    uniq = DATA_DIR / "unique_designs.json"
    if uniq.exists():
        data = json.loads(uniq.read_text(encoding="utf-8"))
        refs = []
        for d in data:
            combined = f"{d.get('design_core_title', '')} {d.get('ocr_text_clean', '')}".strip()
            refs.append({
                "id": d.get("design_id", ""),
                "title": d.get("design_core_title", ""),
                "ocr": d.get("ocr_text_clean", ""),
                "norm_title": norm_text(d.get("design_core_title", "")),
                "norm_ocr": norm_text(d.get("ocr_text_clean", "")),
                "tokens": norm_tokens(combined),
            })
        return refs
    cat = DATA_DIR / "tees_catalog.json"
    if cat.exists():
        data = json.loads(cat.read_text(encoding="utf-8"))
        return [{
            "id": r["key"],
            "title": r["design_core_title"],
            "ocr": "",
            "norm_title": norm_text(r["design_core_title"]),
            "norm_ocr": "",
            "tokens": norm_tokens(r["design_core_title"]),
        } for r in data]
    return []


def extract_concept_text(spec: dict) -> str:
    parts = [spec.get("title", "")]
    for ln in spec.get("lines", []):
        if isinstance(ln, str):
            parts.append(ln)
        elif isinstance(ln, dict):
            if "text" in ln:
                parts.append(ln["text"])
            if "segments" in ln:
                parts.append(" ".join(seg.get("text", "") for seg in ln["segments"]))
    return " ".join(p for p in parts if p).strip()


def validate_spec(spec: dict, refs: list[dict]) -> dict:
    errors = []
    warnings = []

    req = ["concept_id", "collection", "copy_formula", "layout_archetype", "print_side", "lines", "ink_colors", "shirt_colors"]
    for k in req:
        if k not in spec or spec[k] in (None, "", []):
            errors.append(f"Missing required field: {k}")

    arch = spec.get("layout_archetype", "")
    if arch not in VALID_ARCHETYPES:
        errors.append(f"Invalid layout_archetype '{arch}'. Valid: {sorted(VALID_ARCHETYPES)}")

    if arch == "hybrid_graphic_poster" and not spec.get("illustration_path"):
        warnings.append("hybrid_graphic_poster has no illustration_path set yet")

    print_parts = []
    for ln in spec.get("lines", []):
        if isinstance(ln, str):
            print_parts.append(ln)
        elif isinstance(ln, dict):
            if "text" in ln:
                print_parts.append(ln["text"])
            if "segments" in ln:
                print_parts.append(" ".join(seg.get("text", "") for seg in ln["segments"]))
    print_txt = " ".join(p for p in print_parts if p).strip()
    full_txt = print_txt or spec.get("title", "")
    n_txt = norm_text(full_txt)
    t_set = norm_tokens(f"{spec.get('title', '')} {full_txt}")

    # Anti-slop phrase check
    for slop in SLOP_PHRASES:
        if slop in n_txt:
            errors.append(f"AI-slop phrase detected: '{slop}'")

    # Word count check (soft) on actual print copy
    wc = len(re.findall(r"[A-Za-zÀ-ỹ0-9]+", print_txt))
    if wc > 18:
        warnings.append(f"Copy length is {wc} words (benchmark sweet spot is 4-14 words)")

    # Originality check against crawled hoimet.co corpus
    matches = []
    title_norm = norm_text(spec.get("title", ""))
    for ref in refs:
        if not ref["tokens"] or not t_set:
            continue
        inter = len(t_set & ref["tokens"])
        union = len(t_set | ref["tokens"])
        jaccard = inter / union if union else 0.0
        exact_title_hit = bool(title_norm and ref["norm_title"] and title_norm == ref["norm_title"])
        sub_hit = bool(len(n_txt) >= 12 and len(ref["norm_ocr"]) >= 12 and (n_txt in ref["norm_ocr"] or ref["norm_ocr"] in n_txt))
        if jaccard >= 0.35 or exact_title_hit or sub_hit:
            matches.append({
                "ref_id": ref["id"],
                "ref_title": ref["title"],
                "jaccard": round(jaccard, 3),
                "exact_title_hit": exact_title_hit,
                "substring_hit": sub_hit,
            })

    matches.sort(key=lambda m: (m["exact_title_hit"], m["substring_hit"], m["jaccard"]), reverse=True)
    top_matches = matches[:3]

    is_duplicate = any(m["exact_title_hit"] or m["substring_hit"] or m["jaccard"] >= 0.65 for m in top_matches)
    if is_duplicate:
        errors.append(f"Too similar to existing Hơi Mệt design: {top_matches[0]}")

    return {
        "concept_id": spec.get("concept_id"),
        "title": spec.get("title", ""),
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "word_count": wc,
        "max_similarity": top_matches[0]["jaccard"] if top_matches else 0.0,
        "closest_existing": top_matches,
    }


def main():
    ap = argparse.ArgumentParser(description="Validate Hơi Mệt print concept specs & run originality gate.")
    ap.add_argument("spec_json", help="Path to JSON file containing a concept dict or list of concept dicts")
    args = ap.parse_args()

    raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    specs = raw if isinstance(raw, list) else [raw]
    refs = load_reference_corpus()
    print(f"[gate] Checking {len(specs)} concepts against {len(refs)} crawled Hơi Mệt designs...")

    reports = []
    all_ok = True
    for s in specs:
        rep = validate_spec(s, refs)
        reports.append(rep)
        status = "PASS" if rep["valid"] else "FAIL"
        print(f"  [{status}] {rep['concept_id']} | '{rep['title']}' | words={rep['word_count']} | max_sim={rep['max_similarity']}")
        for w in rep["warnings"]:
            print(f"     WARN: {w}")
        for e in rep["errors"]:
            print(f"     ERR:  {e}")
        if not rep["valid"]:
            all_ok = False

    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
