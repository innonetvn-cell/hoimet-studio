#!/usr/bin/env python3
"""
Step 5.2: livay.studio Creative Print Concept Validator, Brand Leak Guard & Originality Gate
against the crawled hoimet.co unique design archive (reference anti-duplication corpus).
"""

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
BRAND_CONFIG_PATH = ROOT / "pipeline" / "brand_config.json"
COLLECTION_DNA_PATH = DATA_DIR / "collection_dna.json"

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
    # hand-drawn Vietnamese lettering family (pipeline/hand_lettering.py)
    "hand_marker_stack",
    "hand_script_swash",
    "hand_bubble_wobble",
    "hand_notebook_doodle",
    "hand_mix_ransom", "hand_sans_duo",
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


# ---------------------------------------------------------------------------
# Per-collection DNA (built by scripts/05_build_collection_dna.py)
# ---------------------------------------------------------------------------
MIN_FIT_TO_WARN = 0.08   # another collection must reach at least this keyword-fit...
FIT_RATIO_TO_WARN = 2.0  # ...and be at least this many times better than the assigned one


def load_collection_dna() -> dict:
    if COLLECTION_DNA_PATH.exists():
        return json.loads(COLLECTION_DNA_PATH.read_text(encoding="utf-8")).get("collections", {})
    return {}


def find_collection(name: str, dna: dict) -> str | None:
    """Accent- and case-insensitive collection lookup; returns canonical DNA key."""
    key = norm_text(name)
    for col in dna:
        if norm_text(col) == key:
            return col
    return None


def concept_terms(text: str) -> set[str]:
    """Same term extraction as the DNA builder (unigrams + bigrams, no 1-2 letter junk)."""
    toks = re.findall(r"[a-z0-9]+", strip_accents(text.lower()))
    ok = lambda x: len(x) > 2 and not x.isdigit() and not re.fullmatch(r"(.)\1+", x)
    terms = {x for x in toks if ok(x)}
    for a, b in zip(toks, toks[1:]):
        if ok(a) and ok(b):
            terms.add(f"{a} {b}")
    return terms


MIN_HITS_TO_WARN = 2     # ...with at least this many distinct keyword hits
MIN_COLLECTION_SIZE_FOR_COMPARE = 20  # tiny collections are never suggested as a better fit


def keyword_fit(terms: set[str], col_dna: dict) -> tuple[float, list[str]]:
    """Share of a collection's keyword weight that the concept hits (0..1)."""
    kws = col_dna.get("keywords", [])
    total = sum(k["weight"] for k in kws)
    if not total:
        return 0.0, []
    hit = [k for k in kws if k["term"] in terms]
    return sum(k["weight"] for k in hit) / total, [k["display"] for k in hit]


def check_collection_fit(spec: dict, print_txt: str, wc: int, dna: dict) -> dict:
    """Soft checks (warnings only) of a concept against the DNA of its assigned collection."""
    out = {"warnings": [], "info": {}}
    if not dna:
        return out
    col_name = str(spec.get("collection", "") or "")
    col = find_collection(col_name, dna)
    if not col:
        close = difflib.get_close_matches(col_name, list(dna), n=2, cutoff=0.5)
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        out["warnings"].append(f"Collection '{col_name}' is not in collection_dna.json (no DNA to check against).{hint}")
        return out

    cdna = dna[col]
    terms = concept_terms(f"{spec.get('title', '')} {print_txt}")
    own, own_hits = keyword_fit(terms, cdna)
    ranked = sorted(
        ((*keyword_fit(terms, v), name) for name, v in dna.items()
         if name != col and v.get("design_count", 0) >= MIN_COLLECTION_SIZE_FOR_COMPARE),
        key=lambda r: r[0], reverse=True,
    )
    best_other, best_hits, best_name = ranked[0] if ranked else (0.0, [], "")
    out["info"] = {"collection": col, "fit": round(own, 3), "hits": own_hits,
                   "best_other": best_name, "best_other_fit": round(best_other, 3),
                   "best_other_hits": best_hits}

    if cdna.get("low_sample"):
        out["warnings"].append(f"Collection '{col}' has only {cdna['design_count']} reference designs: DNA is thin, fit check is indicative only")
    elif (best_other >= MIN_FIT_TO_WARN and len(best_hits) >= MIN_HITS_TO_WARN
          and best_other >= FIT_RATIO_TO_WARN * max(own, 1e-9)):
        out["warnings"].append(
            f"Collection fit: concept matches '{best_name}' vocabulary better "
            f"(fit {best_other:.2f}, hits {best_hits}) than assigned '{col}' (fit {own:.2f}). Consider moving it."
        )

    wcs = cdna.get("word_count", {})
    if wcs.get("sample", 0) >= 10 and wc:
        lo, hi = wcs["p25"] - 2, wcs["p75"] + 4
        if not (lo <= wc <= hi):
            out["warnings"].append(
                f"Length {wc} words is outside '{col}' typical range ({wcs['p25']}-{wcs['p75']} words, median {wcs['median']})"
            )
    return out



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


def validate_spec(spec: dict, refs: list[dict], brand_cfg: dict | None = None, dna: dict | None = None) -> dict:
    errors = []
    warnings = []
    brand_cfg = brand_cfg or load_brand_config()
    dna = load_collection_dna() if dna is None else dna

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

    # Collection DNA fit (soft: warnings only, never blocks the gate)
    fit = check_collection_fit(spec, print_txt, wc, dna)
    warnings.extend(fit["warnings"])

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
        "collection_fit": fit["info"],
    }


def main():
    ap = argparse.ArgumentParser(description="Validate livay.studio print concept specs, brand identity & originality gate.")
    ap.add_argument("spec_json", help="Path to JSON file containing a concept dict or list of concept dicts")
    ap.add_argument("--no-hand-quota", action="store_true",
                    help="skip the batch rule: at least 1/3 of a batch (>=3 concepts) must use a hand_* archetype")
    args = ap.parse_args()

    raw = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    specs = raw if isinstance(raw, list) else [raw]
    refs = load_reference_corpus()
    brand_cfg = load_brand_config()
    dna = load_collection_dna()
    print(f"[gate] Brand={brand_cfg['brand_name']} | DNA collections={len(dna)} | Checking {len(specs)} concepts against {len(refs)} crawled hoimet.co reference designs...")

    reports = []
    all_ok = True
    for s in specs:
        rep = validate_spec(s, refs, brand_cfg, dna)
        reports.append(rep)
        status = "PASS" if rep["valid"] else "FAIL"
        print(f"  [{status}] {rep['concept_id']} | '{rep['title']}' | words={rep['word_count']} | max_sim={rep['max_similarity']}")
        cf = rep.get("collection_fit") or {}
        if cf:
            print(f"     fit[{cf['collection']}]={cf['fit']} hits={cf['hits']} | best other: {cf['best_other']}={cf['best_other_fit']}")
        for w in rep["warnings"]:
            print(f"     WARN: {w}")
        for e in rep["errors"]:
            print(f"     ERR:  {e}")
        if not rep["valid"]:
            all_ok = False

    # Batch-level typography quota: hand-lettered archetypes (hand_*) must be at least 1/3 of every batch of 3+ concepts.
    if len(specs) >= 3 and not args.no_hand_quota:
        n_hand = sum(1 for s in specs if str(s.get("layout_archetype", "")).startswith("hand_"))
        need = -(-len(specs) // 3)  # ceil
        status = "OK" if n_hand >= need else "FAIL"
        print(f"  [hand-quota {status}] {n_hand}/{len(specs)} concepts use hand_* archetypes (need >= {need}; --no-hand-quota to skip)")
        if n_hand < need:
            all_ok = False

    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
