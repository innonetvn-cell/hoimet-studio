#!/usr/bin/env python3
"""
Step 5.2: livay.studio Creative Print Concept Validator, Brand Leak Guard & Originality Gate
against the crawled hoimet.co unique design archive (reference anti-duplication corpus).
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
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
    "forbidden_brand_fields": [
        "hoimet",
        "hoi met",
        "hoimet.co",
        "hoimet.lab",
        "chill outside",
        "chill club",
    ],
    "forbidden_copy_tokens": [
        "hoimet",
        "hoimet.co",
        "hoimet.lab",
        "chill outside",
    ],
}


def load_brand_config() -> dict:
    if BRAND_CONFIG_PATH.exists():
        data = json.loads(BRAND_CONFIG_PATH.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_BRAND_CONFIG)
        merged.update(data)
        return merged
    return dict(DEFAULT_BRAND_CONFIG)


def resolve_brand_tokens(val: str, cfg: dict, arch: str = "", field: str = "brand_signoff") -> str:
    if not val:
        return ""
    if val == "auto":
        if field == "top_handle":
            return cfg.get("handle", "@livay.studio")
        return cfg.get("default_signoff_by_archetype", {}).get(arch, cfg.get("brand_name", "livay.studio"))
    out = val
    out = out.replace("{{brand_handle}}", cfg.get("handle", "@livay.studio"))
    out = out.replace("{{brand_name}}", cfg.get("brand_name", "livay.studio"))
    out = out.replace("{{brand_display}}", cfg.get("display_name", "LIVAY.STUDIO"))
    out = out.replace("{{brand_cursive}}", cfg.get("cursive_signature", "livay.studio"))
    return out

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


def validate_spec(spec: dict, refs: list[dict], brand_cfg: dict | None = None) -> dict:
    errors = []
    warnings = []
    brand_cfg = brand_cfg or load_brand_config()

    req = ["concept_id", "collection", "copy_formula", "layout_archetype", "print_side", "lines", "ink_colors", "shirt_colors"]
    for k in req:
        if k not in spec or spec[k] in (None, "", []):
            errors.append(f"Missing required field: {k}")

    arch = spec.get("layout_archetype", "")
    if arch not in VALID_ARCHETYPES:
        errors.append(f"Invalid layout_archetype '{arch}'. Valid: {sorted(VALID_ARCHETYPES)}")

    if arch == "hybrid_graphic_poster" and not spec.get("illustration_path"):
        warnings.append("hybrid_graphic_poster has no illustration_path set yet")

    # Brand Leak Guard on top_handle & brand_signoff
    resolved_handle = resolve_brand_tokens(str(spec.get("top_handle", "") or ""), brand_cfg, arch, "top_handle")
    resolved_signoff = resolve_brand_tokens(str(spec.get("brand_signoff", "") or ""), brand_cfg, arch, "brand_signoff")
    for field_name, val in [("top_handle", resolved_handle), ("brand_signoff", resolved_signoff)]:
        raw_low = val.lower()
        norm_val = norm_text(val)
        for tok in brand_cfg.get("forbidden_brand_fields", []):
            tok_low = tok.lower()
            tok_norm = norm_text(tok)
            if tok_low in raw_low or (tok_norm and tok_norm in norm_val):
                errors.append(f"Competitor brand leak in {field_name}: '{tok}' (expected {brand_cfg['brand_name']})")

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

    # Competitor brand token leak check in copy / title
    combined_copy_raw = f"{spec.get('title', '')} {full_txt}".lower()
    combined_copy_norm = norm_text(combined_copy_raw)
    for tok in brand_cfg.get("forbidden_copy_tokens", []):
        tok_low = tok.lower()
        tok_norm = norm_text(tok)
        if tok_low in combined_copy_raw or (tok_norm and tok_norm in combined_copy_norm):
            errors.append(f"Competitor brand token in copy: '{tok}'")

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
        errors.append(f"Too similar to existing hoimet.co reference design: {top_matches[0]}")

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
    ap = argparse.ArgumentParser(description="Validate livay.studio print concept specs, brand identity & originality gate.")
    ap.add_argument("spec_json", help="Path to JSON file containing a concept dict or list of concept dicts")
    args = ap.parse_args()

    raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    specs = raw if isinstance(raw, list) else [raw]
    refs = load_reference_corpus()
    brand_cfg = load_brand_config()
    print(f"[gate] Brand={brand_cfg['brand_name']} | Checking {len(specs)} concepts against {len(refs)} crawled hoimet.co reference designs...")

    reports = []
    all_ok = True
    for s in specs:
        rep = validate_spec(s, refs, brand_cfg)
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
