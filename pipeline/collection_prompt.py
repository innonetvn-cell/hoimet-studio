#!/usr/bin/env python3
"""
Step 5.7: Per-collection concept-writing prompt.

Takes the Master LLM prompt (Section 3 of prompts/copywriting_playbook.md, single source of truth),
fills it with the chosen collection and appends that collection's DNA from
data/collection_dna.json (formula mix, length range, vocabulary, print-side/visual mix, exemplars,
things to avoid).

  python3 pipeline/collection_prompt.py --list
  python3 pipeline/collection_prompt.py --collection "Chuyen Cong So" -n 6
  python3 pipeline/collection_prompt.py --collection "Giai Khat" -n 4 -o /tmp/prompt.txt

The output is a prompt for an LLM; the LLM's JSON must still pass pipeline/01_ideation_spec.py.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path("/home/antigravity/hoimet_studio")
DNA_PATH = ROOT / "data" / "collection_dna.json"
PLAYBOOK = ROOT / "pipeline" / "prompts" / "copywriting_playbook.md"

FORMULA_HINT = {
    "setup_punchline_stack": "setup nhỏ → punchline lớn (typo_punchline_stack)",
    "witty_observation": "quan sát dí dỏm một câu",
    "persona_pov_confession": "xưng 'tôi/mình' thú nhận (POV)",
    "punchy_short_tag": "tag cực ngắn, đập vào mắt",
    "city_or_heritage": "địa danh / quê hương",
    "inversion_contrast": "đảo nghĩa / đối lập",
    "graphic_only": "chủ yếu hình",
}


def strip_accents(s: str) -> str:
    import unicodedata
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", strip_accents(s.lower())))


def load_dna() -> dict:
    return json.loads(DNA_PATH.read_text(encoding="utf-8"))["collections"]


def base_prompt() -> str:
    txt = PLAYBOOK.read_text(encoding="utf-8")
    sec = txt.split("## 3.", 1)[1].split("## 4.", 1)[0]
    m = re.search(r"```text\n(.*?)```", sec, re.S)
    if not m:
        sys.exit("[ERROR] Could not find the Master LLM prompt code block in the playbook (Section 3)")
    return m.group(1).strip()


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


def dna_block(name: str, d: dict) -> str:
    L = [f"=== DNA CỦA COLLECTION \"{name}\" (rút từ {d['design_count']} mẫu đã crawl) ==="]
    if d["low_sample"]:
        L.append(f"! Chỉ có {d['design_count']} mẫu tham chiếu: DNA mỏng, chỉ dùng làm gợi ý, không phải luật.")
    forms = [f"{f} {pct(v)}" for f, v in list(d["copy_formula_share"].items())[:4]]
    if forms:
        L.append("- Công thức copy hay dùng: " + "; ".join(forms))
        L.append("  (" + " | ".join(FORMULA_HINT.get(f.split()[0], "") for f in list(d["copy_formula_share"])[:3]) + ")")
    wc = d["word_count"]
    if wc.get("sample", 0) >= 5:
        L.append(f"- Độ dài chữ in: trung vị {wc['median']} từ, khoảng điển hình {wc['p25']}-{wc['p75']} từ (mẫu đọc được: {wc['sample']}).")
    vis = [f"{k} {pct(v)}" for k, v in list(d["visual_category_share"].items())[:3]]
    side = [f"{k} {pct(v)}" for k, v in list(d["print_side_share"].items())[:3]]
    if vis:
        L.append("- Kiểu hình/chữ: " + "; ".join(vis))
    if side:
        L.append("- Mặt in: " + "; ".join(side))
    col = [f"{k} {pct(v)}" for k, v in list(d["color_bucket_share"].items())[:3]]
    if col:
        L.append("- Số màu mực: " + "; ".join(col))
    if d["top_ink_hex"]:
        L.append("- Màu mực hay gặp: " + ", ".join(d["top_ink_hex"]))
    kws = [k["display"] for k in d["keywords"][:20]]
    if kws:
        L.append("- Từ khoá đặc trưng (đã có nhiều ở collection này, dùng để bắt đúng mood chứ KHÔNG nhái nguyên cụm): " + ", ".join(kws))
    if d["exemplars"]:
        L.append("- Mẫu tham chiếu (chỉ để học nhịp câu, TUYỆT ĐỐI không chép lại):")
        for e in d["exemplars"][:6]:
            L.append(f"    • {e['text']}  [{e['copy_formula']}]")
    L.append("- Cần tránh:")
    for a in d["avoid"]:
        L.append(f"    • {a}")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Build a collection-specific LLM concept prompt from collection DNA.")
    ap.add_argument("--collection", help="Collection name (accent-insensitive)")
    ap.add_argument("-n", type=int, default=6, help="Number of concepts to request")
    ap.add_argument("--list", action="store_true", help="List collections that have DNA")
    ap.add_argument("-o", "--output", help="Write prompt to file instead of stdout")
    args = ap.parse_args()

    dna = load_dna()
    if args.list or not args.collection:
        for name, d in dna.items():
            flag = "  (low sample)" if d["low_sample"] else ""
            print(f"{d['design_count']:>4}  {name}{flag}")
        return

    hit = next((k for k in dna if norm(k) == norm(args.collection)), None)
    if not hit:
        sys.exit(f"[ERROR] Unknown collection '{args.collection}'. Use --list.")

    prompt = base_prompt()
    prompt = prompt.replace("[N]", str(args.n))
    prompt = re.sub(r'"\[TÊN COLLECTION[^\]]*\]"', f'"{hit}"', prompt)
    prompt += (
        f"\n\nTrường `collection` trong JSON phải đúng \"{hit}\". Mỗi concept cần đủ field: concept_id, title, collection, "
        "copy_formula, layout_archetype, print_side, lines, ink_colors, shirt_colors (xem pipeline/batch_01/concepts.json làm ví dụ cấu trúc).\n"
        f"BẮT BUỘC (gate 01 sẽ FAIL nếu thiếu): trong {args.n} concept phải có ÍT NHẤT {-(-args.n // 3)} concept dùng layout_archetype nhóm chữ vẽ tay "
        "(hand_marker_stack | hand_script_swash | hand_bubble_wobble | hand_notebook_doodle | hand_mix_ransom | hand_sans_duo); "
        "với hand_sans_duo thêm `duo_recipe`/`accent_word`.\n\n"
        + dna_block(hit, dna[hit])
    )
    if args.output:
        Path(args.output).write_text(prompt, encoding="utf-8")
        print(f"[DONE] prompt for '{hit}' ({args.n} concepts) -> {args.output}")
    else:
        print(prompt)


if __name__ == "__main__":
    main()
