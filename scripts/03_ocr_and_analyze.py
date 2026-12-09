#!/usr/bin/env python3
"""
Step 4: Parallel Vietnamese+English OCR across isolated ink maps,
perceptual-hash deduplication, text cleaning, unique design consolidation,
and Brand DNA statistical mining.
"""

import csv
import json
import os
import re
import subprocess
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
TESS_ENV = {**os.environ, "OMP_THREAD_LIMIT": "1"}


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def compute_ahash16(img_path: Path) -> int:
    with Image.open(img_path) as im:
        g = im.convert("L").resize((16, 16), Image.Resampling.BILINEAR)
        arr = np.asarray(g, dtype=np.float32)
        mean = arr.mean()
        bits = (arr < mean).flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return val


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def run_tesseract_tsv(img_path: str, psm: int) -> list[dict]:
    cmd = [
        "tesseract",
        img_path,
        "stdout",
        "-l", "vie+eng",
        "--oem", "1",
        "--psm", str(psm),
        "tsv",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=TESS_ENV)
    if proc.returncode != 0:
        return []
    rows = []
    lines = proc.stdout.splitlines()
    if not lines:
        return rows
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) < 12:
            continue
        try:
            conf = float(parts[10])
        except ValueError:
            conf = -1.0
        txt = parts[11].strip()
        if not txt or conf < 20:
            continue
        rows.append({
            "block": parts[2],
            "par": parts[3],
            "line": parts[4],
            "conf": conf,
            "text": txt,
        })
    return rows


def clean_tokens_to_lines(rows: list[dict]) -> tuple[list[str], float, float]:
    if not rows:
        return [], 0.0, 0.0
    grouped = defaultdict(list)
    for r in rows:
        tok = re.sub(r"^[^\wÀ-ỹ@]+|[^\wÀ-ỹ!?.,:%]+$", "", r["text"])
        if not tok:
            continue
        if len(tok) == 1 and not tok.isalnum():
            continue
        if len(tok) == 1 and r["conf"] < 65 and tok.lower() not in ("i", "a", "à", "ơ", "ô", "2", "5", "9"):
            continue
        grouped[(r["block"], r["par"], r["line"])].append((tok, r["conf"]))

    lines = []
    confs = []
    valid_char_count = 0
    for key in sorted(grouped.keys(), key=lambda x: (int(x[0]), int(x[1]), int(x[2]))):
        toks = grouped[key]
        line_str = " ".join(t for t, _ in toks)
        alpha_tokens = [t for t, _ in toks if re.search(r"[A-Za-zÀ-ỹ0-9]", t)]
        if not alpha_tokens:
            continue
        avg_line_conf = sum(c for _, c in toks) / len(toks)
        if len("".join(alpha_tokens)) <= 2 and avg_line_conf < 60:
            continue
        lines.append(line_str)
        for t, c in toks:
            confs.append(c)
            if len(re.sub(r"[^A-Za-zÀ-ỹ0-9]", "", t)) >= 2:
                valid_char_count += len(t)

    mean_conf = (sum(confs) / len(confs)) if confs else 0.0
    score = valid_char_count * (mean_conf / 100.0)
    return lines, round(mean_conf, 1), round(score, 2)


def ocr_single_worker(task: tuple[str, str, str, str]) -> dict:
    key, ocr_path, title, vis_cat = task
    rows6 = run_tesseract_tsv(ocr_path, psm=6)
    lines6, conf6, score6 = clean_tokens_to_lines(rows6)

    need_psm11 = (vis_cat != "pure_typography" and conf6 < 74) or (conf6 < 68) or (len(" ".join(lines6).split()) < 2)
    best_lines, best_conf, best_psm = lines6, conf6, 6
    if need_psm11:
        rows11 = run_tesseract_tsv(ocr_path, psm=11)
        lines11, conf11, score11 = clean_tokens_to_lines(rows11)
        if score11 > score6 * 1.05:
            best_lines, best_conf, best_psm = lines11, conf11, 11

    return {
        "key": key,
        "lines": best_lines,
        "conf": best_conf,
        "psm": best_psm,
    }


def extract_signoff_and_clean(lines: list[str], title_core: str, mean_conf: float) -> dict:
    brand_signoffs = []
    content_lines = []
    signoff_re = re.compile(r"^(@?h[oơ]i\s*m[eệ]t(\.co)?|hoimet(\.co)?|@hoimet)$", re.IGNORECASE)

    for ln in lines:
        s = re.sub(r"\s+", " ", ln).strip()
        if not s:
            continue
        if signoff_re.match(s):
            brand_signoffs.append(s)
            continue
        m = re.search(r"\s+(@?hoimet(?:\.co)?)$", s, re.IGNORECASE)
        if m:
            brand_signoffs.append(m.group(1))
            s = s[:m.start()].strip()
        if s:
            content_lines.append(s)

    joined = " | ".join(content_lines)
    t_toks = set(strip_accents(title_core.lower()).split())
    o_toks = set(strip_accents(joined.lower()).split())
    overlap = len(t_toks & o_toks)

    if not content_lines or (mean_conf < 42.0 and overlap == 0 and len(joined) < 18):
        status = "graphic_or_stylized"
        clean_text = ""
        content_lines = []
    elif mean_conf >= 70.0 or overlap >= 2:
        status = "readable_high"
        clean_text = "\n".join(content_lines)
    else:
        status = "readable_medium"
        clean_text = "\n".join(content_lines)

    return {
        "ocr_status": status,
        "ocr_text_clean": clean_text,
        "ocr_lines": content_lines,
        "brand_signoff": " | ".join(dict.fromkeys(brand_signoffs)),
    }


def classify_copy_formula(title: str, ocr_text: str) -> str:
    full = f"{title} {ocr_text}".lower()
    norm = strip_accents(full)
    words = [w for w in re.findall(r"[a-zA-ZÀ-ỹ0-9]+", full)]
    if any(k in norm for k in ("khong phai", "nhung ma", "thay vi", "khong can", "chu khong")):
        return "inversion_contrast"
    if any(k in norm for k in ("hello from", "ha noi", "sai gon", "hai phong", "da nang", "hue", "bac ninh", "cao bang", "tokyo", "paris", "rome", "sydney", "viet nam", "doc lap", "tu do")):
        return "city_or_heritage"
    if len(ocr_text.splitlines()) >= 3 and len(words) >= 6:
        return "setup_punchline_stack"
    if len(words) <= 3:
        return "punchy_short_tag"
    if any(k in norm for k in ("toi ", "em ", "anh ", "vo ", "chong ", "sep", "deadline", "luong", "tu ban", "meo", "cun", "cho ")):
        return "persona_pov_confession"
    return "witty_observation"


def main():
    meta_path = DATA_DIR / "tees_extracted_meta.json"
    records = json.loads(meta_path.read_text(encoding="utf-8"))
    print(f"[init] Loaded {len(records)} extracted records", flush=True)

    # Sort so short-sleeve closeup / high-res representatives come first for dedup
    sorted_recs = sorted(
        records,
        key=lambda r: (
            0 if r.get("garment_category") == "ao_thun_ngan_tay" else 1,
            0 if r.get("source_view") == "closeup" else 1,
        ),
    )

    ahashes = {}
    for r in sorted_recs:
        if r.get("extraction_status") == "ok":
            p = ROOT / r["ocr_map_path"]
            if p.exists():
                ahashes[r["key"]] = compute_ahash16(p)

    rep_for_key = {}
    ocr_tasks = []
    seen_groups = defaultdict(list)  # core_lower -> [(key, ahash, side)]

    for r in sorted_recs:
        k = r["key"]
        if k not in ahashes:
            continue
        core = r["design_core_title"].strip().lower()
        side = r.get("primary_side_hint", "unknown")
        ah = ahashes[k]
        matched_rep = None
        for rep_k, rep_ah, rep_side in seen_groups[core]:
            if (hamming(ah, rep_ah) <= 10) or (side == rep_side and side in ("front", "back")):
                matched_rep = rep_k
                break
        if matched_rep is not None:
            rep_for_key[k] = matched_rep
        else:
            seen_groups[core].append((k, ah, side))
            rep_for_key[k] = k
            ocr_tasks.append((k, str(ROOT / r["ocr_map_path"]), r["design_core_title"], r.get("visual_category", "pure_typography")))

    cache_file = DATA_DIR / ".ocr_cache.jsonl"
    ocr_results = {}
    if cache_file.exists():
        for line in cache_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                ocr_results[obj["key"]] = obj

    pending_tasks = [t for t in ocr_tasks if t[0] not in ocr_results]
    print(f"[ocr] Deduplicated {len(ahashes)} prints -> {len(ocr_tasks)} distinct ({len(ocr_results)} cached, {len(pending_tasks)} pending across 2 cores)", flush=True)

    t0 = time.time()
    if pending_tasks:
        with open(cache_file, "a", encoding="utf-8") as cf, ProcessPoolExecutor(max_workers=2) as ex:
            futs = {ex.submit(ocr_single_worker, t): t[0] for t in pending_tasks}
            done = 0
            for fut in as_completed(futs):
                res = fut.result()
                ocr_results[res["key"]] = res
                cf.write(json.dumps(res, ensure_ascii=False) + "\n")
                done += 1
                if done % 150 == 0 or done == len(pending_tasks):
                    cf.flush()
                    print(f"  OCR progress: {done}/{len(pending_tasks)} ({time.time() - t0:.1f}s)", flush=True)

    # Attach cleaned OCR back to all 1,710 records
    enriched = []
    for r in records:
        k = r["key"]
        rep_k = rep_for_key.get(k)
        if rep_k and rep_k in ocr_results:
            raw_res = ocr_results[rep_k]
            cleaned = extract_signoff_and_clean(raw_res["lines"], r["design_core_title"], raw_res["conf"])
            rec = {
                **r,
                "ocr_status": cleaned["ocr_status"],
                "ocr_text_clean": cleaned["ocr_text_clean"],
                "ocr_lines": cleaned["ocr_lines"],
                "ocr_confidence": raw_res["conf"],
                "ocr_psm_used": raw_res["psm"],
                "brand_signoff": cleaned["brand_signoff"],
                "copy_formula": classify_copy_formula(r["design_core_title"], cleaned["ocr_text_clean"]),
            }
        else:
            rec = {
                **r,
                "ocr_status": "not_extracted",
                "ocr_text_clean": "",
                "ocr_lines": [],
                "ocr_confidence": 0.0,
                "ocr_psm_used": 0,
                "brand_signoff": "",
                "copy_formula": "graphic_only",
            }
        enriched.append(rec)

    # Save full 1,710 tees_extracted_prints.json & .csv
    full_json = DATA_DIR / "tees_extracted_prints.json"
    full_json.write_text(json.dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8")

    full_csv = DATA_DIR / "tees_extracted_prints.csv"
    csv_cols = [
        "key", "id", "garment_category", "title", "design_core_title",
        "thematic_collection", "primary_side_hint", "hero_color", "hero_shirt_hex",
        "visual_category", "color_count_bucket", "dominant_ink_hex",
        "ocr_status", "ocr_confidence", "ocr_text_clean", "brand_signoff", "copy_formula",
        "has_large_secondary_print", "source_view", "extraction_method",
        "artwork_width", "artwork_height", "torso_bbox_coverage_pct",
        "rgba_path", "readable_card_path", "side2_readable_card_path",
        "price", "sku", "url",
    ]
    with open(full_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=csv_cols)
        w.writeheader()
        for r in enriched:
            row = {c: r.get(c, "") for c in csv_cols}
            if isinstance(row["dominant_ink_hex"], list):
                row["dominant_ink_hex"] = " | ".join(row["dominant_ink_hex"])
            row["ocr_text_clean"] = (row["ocr_text_clean"] or "").replace("\n", " / ")
            w.writerow(row)

    # Build deduplicated unique_designs.json & .csv
    by_core = defaultdict(list)
    for r in enriched:
        by_core[r["design_core_title"].strip().lower()].append(r)

    unique_designs = []
    for core_key, items in sorted(by_core.items(), key=lambda kv: (kv[1][0]["thematic_collection"], kv[1][0]["design_core_title"])):
        shorts = [x for x in items if x["garment_category"] == "ao_thun_ngan_tay"]
        longs = [x for x in items if x["garment_category"] == "ao_thun_dai_tay"]
        if shorts and longs:
            avail = "both"
        elif shorts:
            avail = "short_only"
        else:
            avail = "long_only"
        # Prefer short-sleeve item with closeup/higher confidence as canonical showcase
        rep = sorted(
            items,
            key=lambda x: (
                1 if x["garment_category"] == "ao_thun_ngan_tay" else 0,
                1 if x.get("source_view") == "closeup" else 0,
                x.get("ocr_confidence", 0.0),
            ),
            reverse=True,
        )[0]

        unique_designs.append({
            "design_id": f"D{len(unique_designs)+1:04d}",
            "design_core_title": rep["design_core_title"],
            "thematic_collection": rep["thematic_collection"],
            "available_on": avail,
            "short_sleeve_handle": shorts[0]["handle"] if shorts else "",
            "short_sleeve_url": shorts[0]["url"] if shorts else "",
            "long_sleeve_handle": longs[0]["handle"] if longs else "",
            "long_sleeve_url": longs[0]["url"] if longs else "",
            "print_side": "both" if rep.get("has_large_secondary_print") else rep.get("primary_side_hint", "unknown"),
            "visual_category": rep.get("visual_category", ""),
            "color_count_bucket": rep.get("color_count_bucket", ""),
            "dominant_ink_hex": rep.get("dominant_ink_hex", []),
            "hero_color": rep.get("hero_color", ""),
            "hero_shirt_hex": rep.get("hero_shirt_hex", ""),
            "ocr_status": rep.get("ocr_status", ""),
            "ocr_confidence": rep.get("ocr_confidence", 0.0),
            "ocr_text_clean": rep.get("ocr_text_clean", ""),
            "ocr_lines": rep.get("ocr_lines", []),
            "brand_signoff": rep.get("brand_signoff", ""),
            "copy_formula": rep.get("copy_formula", ""),
            "rgba_path": rep.get("rgba_path", ""),
            "readable_card_path": rep.get("readable_card_path", ""),
            "primary_raw_path": f"raw_images/primary/{rep['key']}.png",
            "primary_image_url": rep.get("primary_image_url", ""),
            "sku_count": len(items),
        })

    uniq_json = DATA_DIR / "unique_designs.json"
    uniq_json.write_text(json.dumps(unique_designs, ensure_ascii=False, indent=2), encoding="utf-8")

    uniq_csv = DATA_DIR / "unique_designs.csv"
    u_cols = [
        "design_id", "design_core_title", "thematic_collection", "available_on",
        "print_side", "visual_category", "color_count_bucket", "dominant_ink_hex",
        "hero_color", "ocr_status", "ocr_confidence", "ocr_text_clean",
        "brand_signoff", "copy_formula", "short_sleeve_handle", "long_sleeve_handle",
        "rgba_path", "readable_card_path", "primary_image_url", "sku_count",
    ]
    with open(uniq_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=u_cols)
        w.writeheader()
        for r in unique_designs:
            row = {c: r.get(c, "") for c in u_cols}
            if isinstance(row["dominant_ink_hex"], list):
                row["dominant_ink_hex"] = " | ".join(row["dominant_ink_hex"])
            row["ocr_text_clean"] = (row["ocr_text_clean"] or "").replace("\n", " / ")
            w.writerow(row)

    # Compute comprehensive DNA statistics
    word_counts = []
    for d in unique_designs:
        txt = d["ocr_text_clean"] or d["design_core_title"]
        word_counts.append(len(re.findall(r"[A-Za-zÀ-ỹ0-9]+", txt)))

    dna_stats = {
        "total_tee_products": len(enriched),
        "short_sleeve_products": sum(1 for r in enriched if r["garment_category"] == "ao_thun_ngan_tay"),
        "long_sleeve_products": sum(1 for r in enriched if r["garment_category"] == "ao_thun_dai_tay"),
        "unique_designs": len(unique_designs),
        "availability_breakdown": dict(Counter(d["available_on"] for d in unique_designs)),
        "by_collection_unique": dict(Counter(d["thematic_collection"] for d in unique_designs).most_common()),
        "by_collection_total_skus": dict(Counter(r["thematic_collection"] for r in enriched).most_common()),
        "print_side_unique": dict(Counter(d["print_side"] for d in unique_designs)),
        "visual_category_unique": dict(Counter(d["visual_category"] for d in unique_designs)),
        "color_bucket_unique": dict(Counter(d["color_count_bucket"] for d in unique_designs)),
        "hero_color_skus": dict(Counter(r["hero_color"] for r in enriched).most_common()),
        "ocr_status_unique": dict(Counter(d["ocr_status"] for d in unique_designs)),
        "copy_formula_unique": dict(Counter(d["copy_formula"] for d in unique_designs)),
        "brand_signoff_present_count": sum(1 for d in unique_designs if d["brand_signoff"]),
        "top_signoff_tokens": dict(Counter(d["brand_signoff"] for d in unique_designs if d["brand_signoff"]).most_common(15)),
        "word_count_stats": {
            "median": float(np.median(word_counts)) if word_counts else 0,
            "mean": round(float(np.mean(word_counts)), 2) if word_counts else 0,
            "p25": float(np.percentile(word_counts, 25)) if word_counts else 0,
            "p75": float(np.percentile(word_counts, 75)) if word_counts else 0,
        },
        "top_dominant_ink_hexes": dict(Counter(hx for d in unique_designs for hx in d["dominant_ink_hex"]).most_common(20)),
    }
    (DATA_DIR / "dna_stats.json").write_text(json.dumps(dna_stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[DONE] Saved tees_extracted_prints, unique_designs, and dna_stats.json!")
    print("  Unique designs:", len(unique_designs))
    print("  OCR status:", dna_stats["ocr_status_unique"])
    print("  Visual categories:", dna_stats["visual_category_unique"])


if __name__ == "__main__":
    main()
