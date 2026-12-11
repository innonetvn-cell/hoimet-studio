#!/usr/bin/env python3
"""
Step 5.6: Build per-collection DNA (data/collection_dna.json) from the crawled
hoimet.co unique-design archive (data/unique_designs.json).

Everything in the output is derived from data; nothing is hand-invented.
Per collection:
  design_count, low_sample flag, copy_formula_share, visual_category_share,
  print_side_share, color_bucket_share, top_ink_hex, word_count stats,
  keywords (accent-insensitive, lift-weighted), top_phrases, exemplars, avoid.
Note: the crawl has no "layout archetype" field; visual_category + print_side
are the closest data-backed signals.
"""

import json
import math
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
SRC = ROOT / "data" / "unique_designs.json"
OUT = ROOT / "data" / "collection_dna.json"

LOW_SAMPLE_N = 10
MIN_DF_BIG = 3        # min designs in collection for a keyword (collections >= 20 designs)
MIN_DF_SMALL = 2      # for smaller collections
STOP_DF_RATIO = 0.025  # unigrams appearing in >2.5% of ALL designs are treated as stopwords


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def words(s: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ỹ0-9]+", s or "")


def norm_words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", strip_accents((s or "").lower()))


def design_text(d: dict) -> str:
    # Use readable OCR text when we trust it, otherwise fall back to the title.
    ocr = d.get("ocr_text_clean") or ""
    if d.get("ocr_status") == "readable_high" and ocr.strip():
        return f"{d.get('design_core_title', '')} {ocr}"
    return d.get("design_core_title", "") or ""


def terms_of(text: str) -> set[str]:
    toks = norm_words(text)
    # drop 1-2 letter tokens and OCR junk such as "eee"/"ooo" (runs of one letter)
    ok = lambda x: len(x) > 2 and not x.isdigit() and not re.fullmatch(r"(.)\1+", x)
    t = {x for x in toks if ok(x)}
    for a, b in zip(toks, toks[1:]):
        if ok(a) and ok(b):
            t.add(f"{a} {b}")
    return t


def share(counter: Counter, total: int, drop_empty=True) -> dict:
    out = {}
    for k, v in counter.most_common():
        if drop_empty and not k:
            continue
        out[k] = round(v / total, 3)
    return out


def main():
    data = json.loads(SRC.read_text(encoding="utf-8"))
    N = len(data)

    # global document frequency for terms (unigrams + bigrams)
    glob_df = Counter()
    display_form = defaultdict(Counter)  # norm term -> accented display counter
    per_design_terms = {}
    for d in data:
        text = design_text(d)
        ts = terms_of(text)
        per_design_terms[d["design_id"]] = ts
        glob_df.update(ts)
        raw = [w.lower() for w in words(text)]
        nrm = [strip_accents(w) for w in raw]
        for i, w in enumerate(raw):
            display_form[nrm[i]][w] += 1
            if i + 1 < len(raw):
                display_form[f"{nrm[i]} {nrm[i+1]}"][f"{w} {raw[i+1]}"] += 1

    def disp(term: str) -> str:
        c = display_form.get(term)
        return c.most_common(1)[0][0] if c else term

    stop_terms = {t for t, c in glob_df.items() if " " not in t and c / N > STOP_DF_RATIO}

    by_col = defaultdict(list)
    for d in data:
        by_col[d.get("thematic_collection") or "(none)"].append(d)

    result = {
        "_meta": {
            "source": "data/unique_designs.json",
            "total_unique_designs": N,
            "low_sample_threshold": LOW_SAMPLE_N,
            "stopword_df_ratio": STOP_DF_RATIO,
            "stopwords": sorted(stop_terms),
            "note": (
                "Derived statistics only. keyword.weight = in-collection document "
                "frequency x log(global lift). Layout archetype is NOT in the crawled data; "
                "visual_category and print_side are the nearest data-backed signals."
            ),
        },
        "collections": {},
    }

    for col, items in sorted(by_col.items(), key=lambda kv: -len(kv[1])):
        n = len(items)
        formulas = Counter(d.get("copy_formula", "") for d in items)
        vcat = Counter(d.get("visual_category", "") for d in items)
        side = Counter(d.get("print_side", "") for d in items)
        colb = Counter(d.get("color_count_bucket", "") for d in items)
        inks = Counter(h.lower() for d in items for h in (d.get("dominant_ink_hex") or []))
        heroes = Counter((d.get("hero_color") or "") for d in items)

        readable = [d for d in items if d.get("ocr_status") in ("readable_high", "readable_medium")
                    and (d.get("ocr_text_clean") or "").strip()]
        wcs = sorted(len(words(d["ocr_text_clean"])) for d in readable)
        if wcs:
            def pct(p):
                return wcs[min(len(wcs) - 1, int(round(p * (len(wcs) - 1))))]
            wc_stats = {
                "sample": len(wcs),
                "min": wcs[0], "p25": pct(0.25), "median": statistics.median(wcs),
                "p75": pct(0.75), "max": wcs[-1], "mean": round(statistics.mean(wcs), 1),
            }
        else:
            wc_stats = {"sample": 0}

        # keywords: lift-weighted in-collection document frequency
        col_df = Counter()
        for d in items:
            col_df.update(per_design_terms[d["design_id"]])
        min_df = 4 if n >= 50 else (MIN_DF_BIG if n >= 20 else MIN_DF_SMALL)
        scored = []
        for t, c in col_df.items():
            if c < min_df or t in stop_terms:
                continue
            parts = t.split()
            if len(parts) == 2 and all(p in stop_terms for p in parts):
                continue
            p_in = c / n
            p_all = glob_df[t] / N
            lift = p_in / p_all
            if lift < 3.0:
                continue
            scored.append((c * math.log(lift), t, c, lift))
        scored.sort(reverse=True)
        keywords = []
        seen_unigram_in_bigram = set()
        for w, t, c, lift in scored:
            keywords.append({
                "term": t, "display": disp(t), "df": c,
                "lift": round(lift, 2), "weight": round(w, 3),
            })
            if len(keywords) >= 60:
                break
        top_phrases = [k["display"] for k in keywords if " " in k["term"]][:12]

        # exemplars: readable_high, nearest to median word-count, mix of formulas
        med = wc_stats.get("median", 8)
        # competitor handles/brand lines are stripped, low-confidence OCR is skipped
        brand_re = re.compile(r"hoim|hoi\s*met|chill\s*(outside|club)|^@", re.I)

        def clean_lines(d):
            ls = d.get("ocr_lines") if isinstance(d.get("ocr_lines"), list) else [d["ocr_text_clean"]]
            return [str(l).strip() for l in ls if str(l).strip() and not brand_re.search(str(l))]

        cand = [d for d in readable if d.get("ocr_status") == "readable_high" and (d.get("ocr_confidence") or 0) >= 80
                and len(clean_lines(d)) >= 1 and len(" ".join(clean_lines(d))) >= 8] or readable
        cand.sort(key=lambda d: (abs(len(words(d["ocr_text_clean"])) - med), -(d.get("ocr_confidence") or 0)))
        exemplars, used_formulas = [], Counter()
        for d in cand:
            f = d.get("copy_formula", "")
            if used_formulas[f] >= 3:
                continue
            exemplars.append({
                "design_id": d["design_id"],
                "title": d.get("design_core_title", ""),
                "text": " / ".join(clean_lines(d))[:160],
                "copy_formula": f,
                "print_side": d.get("print_side", ""),
                "visual_category": d.get("visual_category", ""),
            })
            used_formulas[f] += 1
            if len(exemplars) >= 8:
                break

        # avoid notes: data-derived
        avoid = [
            "Do not reuse any exemplar text or its signature phrases (originality gate requires max_sim = 0.0).",
            "No generic motivational slop (hay cu mo di, chinh phuc dinh cao, nang luong tich cuc...).",
        ]
        if top_phrases:
            avoid.append("Phrases already saturated in this collection (do not imitate): " + "; ".join(top_phrases[:8]))
        rare = [f for f, v in formulas.items() if f and v / n < 0.05]
        if rare and n >= LOW_SAMPLE_N:
            avoid.append("Formulas rare here (<5%), only use deliberately: " + ", ".join(sorted(rare)))
        if n < LOW_SAMPLE_N:
            avoid.append(f"Low sample ({n} designs): DNA is thin, treat statistics as hints not rules.")

        result["collections"][col] = {
            "design_count": n,
            "low_sample": n < LOW_SAMPLE_N,
            "readable_sample": len(readable),
            "copy_formula_share": share(formulas, n),
            "visual_category_share": share(vcat, n),
            "print_side_share": share(side, n),
            "color_bucket_share": share(colb, n),
            "top_ink_hex": [h for h, _ in inks.most_common(5)],
            "hero_colors": [h for h, _ in heroes.most_common(5) if h],
            "word_count": wc_stats,
            "keywords": keywords,
            "top_phrases": top_phrases,
            "exemplars": exemplars,
            "avoid": avoid,
        }

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] {len(result['collections'])} collections from {N} designs -> {OUT}")
    for col, v in result["collections"].items():
        top = ", ".join(k["display"] for k in v["keywords"][:6])
        flag = " (LOW SAMPLE)" if v["low_sample"] else ""
        print(f"  {col:<24} n={v['design_count']:<4}{flag} wc_med={v['word_count'].get('median')} | {top}")


if __name__ == "__main__":
    main()
