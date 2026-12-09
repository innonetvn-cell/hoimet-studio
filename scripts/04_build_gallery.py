#!/usr/bin/env python3
"""
Step 4.3: Build collection contact sheets (PNG) and standalone interactive HTML gallery
(gallery/index.html + data/unique_designs.js) with accent-insensitive Vietnamese search.
"""

import json
import math
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
GALLERY_DIR = ROOT / "gallery"
SHEETS_DIR = GALLERY_DIR / "contact_sheets"
FONT_BOLD = ROOT / "pipeline" / "fonts" / "Be_Vietnam_Pro_normal_700.ttf"
FONT_MED = ROOT / "pipeline" / "fonts" / "Be_Vietnam_Pro_normal_500.ttf"


def safe_slug(s: str) -> str:
    import re, unicodedata
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()


def truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    text = " ".join((text or "").split())
    if not text:
        return ""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while len(text) > 3 and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def build_contact_sheet(title: str, subtitle: str, items: list[dict], out_path: Path, cols: int = 5, rows: int = 4):
    cell_w, cell_h = 420, 470
    margin = 40
    gap = 20
    header_h = 110
    W = margin * 2 + cols * cell_w + (cols - 1) * gap
    H = margin + header_h + rows * cell_h + (rows - 1) * gap + margin

    canvas = Image.new("RGB", (W, H), (247, 246, 242))
    draw = ImageDraw.Draw(canvas)

    f_h1 = ImageFont.truetype(str(FONT_BOLD), 36)
    f_h2 = ImageFont.truetype(str(FONT_MED), 20)
    f_title = ImageFont.truetype(str(FONT_BOLD), 18)
    f_ocr = ImageFont.truetype(str(FONT_MED), 14)
    f_tag = ImageFont.truetype(str(FONT_MED), 13)

    draw.text((margin, margin), title, fill=(20, 20, 22), font=f_h1)
    draw.text((margin, margin + 48), subtitle, fill=(105, 102, 96), font=f_h2)

    for idx, d in enumerate(items[: cols * rows]):
        r = idx // cols
        c = idx % cols
        x0 = margin + c * (cell_w + gap)
        y0 = margin + header_h + r * (cell_h + gap)

        # Card box
        draw.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=14, fill=(255, 255, 255), outline=(224, 221, 214), width=2)

        # Load readable card image
        img_rel = d.get("readable_card_path")
        img_box_h = 345
        if img_rel and (ROOT / img_rel).exists():
            with Image.open(ROOT / img_rel) as im:
                im = im.convert("RGB")
                # Checkered/tinted frame matches dark vs light card bg
                bg_c = (18, 18, 20) if d.get("card_bg") == "dark" else (255, 255, 255)
                draw.rounded_rectangle([x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + 8 + img_box_h], radius=10, fill=bg_c)
                im.thumbnail((cell_w - 28, img_box_h - 20), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - im.width) // 2
                py = y0 + 8 + (img_box_h - im.height) // 2
                canvas.paste(im, (px, py))

        # Text caption footer
        ty = y0 + img_box_h + 18
        t_line = truncate_text(draw, d.get("design_core_title", ""), f_title, cell_w - 28)
        draw.text((x0 + 14, ty), t_line, fill=(24, 24, 27), font=f_title)

        ocr_preview = (d.get("ocr_text_clean") or "").replace("\n", " / ")
        if not ocr_preview:
            ocr_preview = f"[{d.get('visual_category', 'graphic')}]"
        o_line = truncate_text(draw, ocr_preview, f_ocr, cell_w - 28)
        draw.text((x0 + 14, ty + 28), o_line, fill=(95, 95, 102), font=f_ocr)

        meta_str = f"{d.get('thematic_collection', '')}  •  {d.get('print_side', '')}  •  {d.get('available_on', '')}"
        m_line = truncate_text(draw, meta_str, f_tag, cell_w - 28)
        draw.text((x0 + 14, ty + 54), m_line, fill=(140, 134, 126), font=f_tag)

    canvas.save(out_path, optimize=True)
    print(f"  saved contact sheet: {out_path.name} ({len(items[:cols*rows])} items)")


def build_html_gallery(unique_designs: list[dict], dna_stats: dict):
    # Write compact JS data file so gallery works offline via file:// without CORS errors
    slim = []
    for d in unique_designs:
        slim.append({
            "id": d["design_id"],
            "t": d["design_core_title"],
            "c": d["thematic_collection"],
            "av": d["available_on"],
            "ps": d["print_side"],
            "vc": d["visual_category"],
            "cb": d["color_count_bucket"],
            "bg": d.get("card_bg", "white"),
            "ink": d["dominant_ink_hex"],
            "hc": d["hero_color"],
            "ocr": d["ocr_text_clean"],
            "conf": d["ocr_confidence"],
            "sig": d["brand_signoff"],
            "fm": d["copy_formula"],
            "card": "../" + d["readable_card_path"] if d["readable_card_path"] else "",
            "rgba": "../" + d["rgba_path"] if d["rgba_path"] else "",
            "raw": "../" + d["primary_raw_path"] if d["primary_raw_path"] else "",
            "url": d["short_sleeve_url"] or d["long_sleeve_url"],
        })

    js_path = DATA_DIR / "unique_designs.js"
    js_path.write_text("window.HOIMET_DESIGNS = " + json.dumps(slim, ensure_ascii=False) + ";\n", encoding="utf-8")

    collections = sorted({d["thematic_collection"] for d in unique_designs})
    col_opts = "\n".join(f'<option value="{c}">{c}</option>' for c in collections)

    html = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Hơi Mệt — Print & Copy Archive ({len(unique_designs)} Unique Designs)</title>
<style>
  :root {{ --bg:#f5f3ee; --card:#ffffff; --ink:#171717; --muted:#6b6862; --accent:#c83e2b; --border:#e2ded6; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; background:var(--bg); color:var(--ink); }}
  header {{ background:#141414; color:#fff; padding:22px 28px; position:sticky; top:0; z-index:20; box-shadow:0 4px 18px rgba(0,0,0,0.12); }}
  .head-top {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; margin-bottom:14px; }}
  h1 {{ margin:0; font-size:20px; letter-spacing:-0.02em; }}
  .stats-pill {{ font-size:13px; color:#d4d0c8; }}
  .controls {{ display:grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr 1fr; gap:10px; }}
  @media (max-width: 1000px) {{ .controls {{ grid-template-columns: 1fr 1fr; }} }}
  input, select {{ padding:9px 12px; border-radius:8px; border:1px solid #3a3a3a; background:#222; color:#fff; font-size:13px; width:100%; }}
  main {{ padding:22px 28px; max-width:1600px; margin:0 auto; }}
  .toolbar {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:16px; font-size:14px; color:var(--muted); flex-wrap:wrap; gap:10px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(265px, 1fr)); gap:16px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; overflow:hidden; display:flex; flex-direction:column; cursor:pointer; transition:transform .12s, box-shadow .12s; }}
  .card:hover {{ transform:translateY(-2px); box-shadow:0 10px 24px rgba(0,0,0,0.08); }}
  .thumb-wrap {{ height:260px; display:flex; align-items:center; justify-content:center; padding:12px; position:relative; background:#fff; }}
  .thumb-wrap.dark {{ background:#121214; }}
  .thumb-wrap img {{ max-width:100%; max-height:100%; object-fit:contain; }}
  .badge {{ position:absolute; top:10px; left:10px; font-size:11px; padding:3px 8px; border-radius:99px; background:rgba(20,20,20,0.78); color:#fff; }}
  .side-badge {{ position:absolute; top:10px; right:10px; font-size:11px; padding:3px 8px; border-radius:99px; background:rgba(200,62,43,0.9); color:#fff; text-transform:uppercase; }}
  .card-body {{ padding:12px 14px; border-top:1px solid var(--border); flex:1; display:flex; flex-direction:column; gap:6px; }}
  .title {{ font-weight:700; font-size:14px; line-height:1.3; }}
  .ocr {{ font-size:12.5px; color:#3d3b37; background:#f8f6f2; padding:6px 8px; border-radius:6px; white-space:pre-line; max-height:76px; overflow:hidden; }}
  .meta {{ font-size:11.5px; color:var(--muted); display:flex; justify-content:space-between; align-items:center; margin-top:auto; padding-top:4px; }}
  .swatches {{ display:flex; gap:4px; }}
  .sw {{ width:12px; height:12px; border-radius:50%; border:1px solid rgba(0,0,0,0.2); }}
  .pager {{ display:flex; gap:8px; align-items:center; }}
  button {{ padding:7px 14px; border-radius:8px; border:1px solid var(--border); background:#fff; cursor:pointer; font-weight:600; font-size:13px; }}
  button:disabled {{ opacity:0.4; cursor:default; }}
  .modal-bg {{ position:fixed; inset:0; background:rgba(0,0,0,0.68); display:none; align-items:center; justify-content:center; z-index:50; padding:20px; }}
  .modal-bg.open {{ display:flex; }}
  .modal {{ background:#fff; border-radius:16px; max-width:980px; width:100%; max-height:92vh; overflow:auto; padding:24px; display:grid; grid-template-columns: 1fr 1fr; gap:20px; }}
  @media (max-width:760px) {{ .modal {{ grid-template-columns:1fr; }} }}
  .modal-img-box {{ border:1px solid var(--border); border-radius:12px; padding:14px; min-height:340px; display:flex; align-items:center; justify-content:center; background:#fff; }}
  .modal-img-box.checker {{ background-image: linear-gradient(45deg,#eee 25%,transparent 25%), linear-gradient(-45deg,#eee 25%,transparent 25%), linear-gradient(45deg,transparent 75%,#eee 75%), linear-gradient(-45deg,transparent 75%,#eee 75%); background-size:20px 20px; background-position:0 0,0 10px,10px -10px,-10px 0; }}
  .modal-img-box.dark {{ background:#121214; }}
  .modal-img-box img {{ max-width:100%; max-height:440px; object-fit:contain; }}
</style>
</head>
<body>
<header>
  <div class="head-top">
    <h1>HƠI MỆT — Print &amp; Typography Intelligence Archive</h1>
    <div class="stats-pill">
      {dna_stats.get('total_tee_products', 0)} Tee SKUs ({dna_stats.get('short_sleeve_products', 0)} Ngắn tay • {dna_stats.get('long_sleeve_products', 0)} Dài tay) &nbsp;|&nbsp; {len(unique_designs)} Unique Prints
    </div>
  </div>
  <div class="controls">
    <input id="q" type="search" placeholder="Tìm chữ in trên áo hoặc tên mẫu (có/không dấu)..." />
    <select id="col"><option value="">Tất cả Collection</option>{col_opts}</select>
    <select id="avail">
      <option value="">Tất cả Dáng Áo</option>
      <option value="both">Cả Ngắn &amp; Dài tay</option>
      <option value="short_only">Chỉ Ngắn tay</option>
      <option value="long_only">Chỉ Dài tay</option>
    </select>
    <select id="side">
      <option value="">Tất cả Mặt In</option>
      <option value="back">Mặt Sau (Back)</option>
      <option value="front">Mặt Trước (Front)</option>
      <option value="both">Cả 2 Mặt</option>
    </select>
    <select id="vis">
      <option value="">Loại Thiết Kế</option>
      <option value="pure_typography">Pure Typography</option>
      <option value="typo_plus_graphic">Typo + Graphic</option>
      <option value="illustration_dominant">Illustration Dominant</option>
    </select>
    <select id="viewMode">
      <option value="card">Xem: Mẫu in đã tách</option>
      <option value="raw">Xem: Áo Mockup gốc</option>
    </select>
  </div>
</header>
<main>
  <div class="toolbar">
    <div id="countText">Đang tải...</div>
    <div class="pager">
      <button id="prevBtn">← Trước</button>
      <span id="pageText">1 / 1</span>
      <button id="nextBtn">Sau →</button>
    </div>
  </div>
  <div id="grid" class="grid"></div>
</main>

<div id="modalBg" class="modal-bg">
  <div class="modal" onclick="event.stopPropagation()">
    <div>
      <div id="mImgBox" class="modal-img-box"><img id="mImg" src="" /></div>
      <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
        <button onclick="setModalView('card')">Readable Card</button>
        <button onclick="setModalView('rgba')">Transparent PNG</button>
        <button onclick="setModalView('raw')">Mockup Gốc</button>
      </div>
    </div>
    <div style="display:flex;flex-direction:column;gap:10px;">
      <div style="display:flex;justify-content:space-between;align-items:start;">
        <h2 id="mTitle" style="margin:0;font-size:20px;"></h2>
        <button onclick="closeModal()">✕</button>
      </div>
      <div id="mMeta" style="font-size:13px;color:#666;"></div>
      <div style="font-size:12px;font-weight:700;text-transform:uppercase;color:#888;">OCR Text (Đọc từ hình in):</div>
      <pre id="mOcr" style="background:#f5f3ee;padding:12px;border-radius:10px;white-space:pre-wrap;font-family:inherit;font-size:15px;margin:0;"></pre>
      <div id="mDetails" style="font-size:13px;line-height:1.6;"></div>
      <a id="mLink" href="#" target="_blank" style="margin-top:auto;display:inline-block;background:#141414;color:#fff;text-align:center;padding:10px 14px;border-radius:10px;text-decoration:none;font-weight:600;">Mở trang sản phẩm hoimet.co ↗</a>
    </div>
  </div>
</div>

<script src="../data/unique_designs.js"></script>
<script>
const DESIGNS = window.HOIMET_DESIGNS || [];
const PAGE_SIZE = 60;
let filtered = DESIGNS;
let page = 1;
let currentModalItem = null;

function norm(s) {{
  return (s || "").toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\\u0300-\\u036f]/g, "");
}}

function applyFilters() {{
  const q = norm(document.getElementById("q").value.trim());
  const col = document.getElementById("col").value;
  const avail = document.getElementById("avail").value;
  const side = document.getElementById("side").value;
  const vis = document.getElementById("vis").value;
  filtered = DESIGNS.filter(d => {{
    if (col && d.c !== col) return false;
    if (avail && d.av !== avail) return false;
    if (side && d.ps !== side) return false;
    if (vis && d.vc !== vis) return false;
    if (q) {{
      const hay = norm(d.t + " " + d.ocr + " " + d.c);
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
  page = 1;
  render();
}}

function render() {{
  const viewMode = document.getElementById("viewMode").value;
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  page = Math.min(page, totalPages);
  const slice = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  document.getElementById("countText").textContent = `Hiển thị ${{slice.length}} / ${{filtered.length}} mẫu thiết kế`;
  document.getElementById("pageText").textContent = `Trang ${{page}} / ${{totalPages}}`;
  document.getElementById("prevBtn").disabled = page <= 1;
  document.getElementById("nextBtn").disabled = page >= totalPages;

  const grid = document.getElementById("grid");
  grid.innerHTML = "";
  for (const d of slice) {{
    const el = document.createElement("div");
    el.className = "card";
    el.onclick = () => openModal(d);
    const imgSrc = (viewMode === "raw" ? d.raw : d.card) || d.raw;
    const isDark = (viewMode === "card" && d.bg === "dark");
    const swatches = (d.ink || []).map(hx => `<span class="sw" style="background:${{hx}}" title="${{hx}}"></span>`).join("");
    el.innerHTML = `
      <div class="thumb-wrap ${{isDark ? "dark" : ""}}">
        <img loading="lazy" src="${{imgSrc}}" alt="${{d.t}}" />
        <span class="badge">${{d.c}}</span>
        <span class="side-badge">${{d.ps}}</span>
      </div>
      <div class="card-body">
        <div class="title">${{d.t}}</div>
        <div class="ocr">${{d.ocr || "[" + d.vc + "]"}}</div>
        <div class="meta">
          <span>${{d.av}} • ${{d.vc}}</span>
          <div class="swatches">${{swatches}}</div>
        </div>
      </div>`;
    grid.appendChild(el);
  }}
}}

function openModal(d) {{
  currentModalItem = d;
  document.getElementById("mTitle").textContent = d.t;
  document.getElementById("mMeta").textContent = `${{d.id}} • ${{d.c}} • ${{d.av}} • Mặt in: ${{d.ps}}`;
  document.getElementById("mOcr").textContent = d.ocr || "(Đồ họa thuần / Chữ cách điệu — xem ảnh)";
  document.getElementById("mDetails").innerHTML = `
    <div><b>Loại hình ảnh:</b> ${{d.vc}} (${{d.cb}})</div>
    <div><b>Công thức copy:</b> ${{d.fm}}</div>
    <div><b>Brand sign-off:</b> ${{d.sig || "Không có"}}</div>
    <div><b>Màu mực chính:</b> ${{(d.ink || []).join(", ")}}</div>
    <div><b>Màu áo hero:</b> ${{d.hc}} &nbsp;|&nbsp; <b>Độ tin cậy OCR:</b> ${{d.conf}}%</div>`;
  document.getElementById("mLink").href = d.url || "#";
  setModalView("card");
  document.getElementById("modalBg").classList.add("open");
}}

function setModalView(mode) {{
  if (!currentModalItem) return;
  const box = document.getElementById("mImgBox");
  const img = document.getElementById("mImg");
  box.className = "modal-img-box";
  if (mode === "rgba") {{
    box.classList.add("checker");
    img.src = currentModalItem.rgba || currentModalItem.card;
  }} else if (mode === "raw") {{
    img.src = currentModalItem.raw;
  }} else {{
    if (currentModalItem.bg === "dark") box.classList.add("dark");
    img.src = currentModalItem.card || currentModalItem.raw;
  }}
}}

function closeModal() {{ document.getElementById("modalBg").classList.remove("open"); }}
document.getElementById("modalBg").onclick = closeModal;
["q", "col", "avail", "side", "vis", "viewMode"].forEach(id => {{
  document.getElementById(id).addEventListener("input", applyFilters);
  document.getElementById(id).addEventListener("change", applyFilters);
}});
document.getElementById("prevBtn").onclick = () => {{ if (page > 1) {{ page--; render(); window.scrollTo(0, 0); }} }};
document.getElementById("nextBtn").onclick = () => {{ page++; render(); window.scrollTo(0, 0); }};
applyFilters();
</script>
</body>
</html>
"""
    (GALLERY_DIR / "index.html").write_text(html, encoding="utf-8")
    print(f"[DONE] Built interactive gallery -> {GALLERY_DIR / 'index.html'}")


def main():
    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    unique_designs = json.loads((DATA_DIR / "unique_designs.json").read_text(encoding="utf-8"))
    dna_stats = json.loads((DATA_DIR / "dna_stats.json").read_text(encoding="utf-8"))

    by_col = defaultdict(list)
    for d in unique_designs:
        by_col[d["thematic_collection"]].append(d)

    # Top 8 thematic collections contact sheets
    top_cols = sorted(by_col.items(), key=lambda kv: -len(kv[1]))[:8]
    for col_name, items in top_cols:
        # Prefer high-OCR or rich items for crisp contact sheets
        ranked = sorted(items, key=lambda x: (1 if x["ocr_status"] == "readable_high" else 0, x["ocr_confidence"]), reverse=True)
        out = SHEETS_DIR / f"sheet_{safe_slug(col_name)}.png"
        build_contact_sheet(
            f"HƠI MỆT • {col_name.upper()}",
            f"{len(items)} unique designs — Showing top 20 isolated prints & OCR readouts",
            ranked[:20],
            out,
        )

    # Master cross-collection showcase (20 diverse designs across collections)
    showcase = []
    diverse_order = [
        "Ngưỡng Thất Bại", "Giải Khát", "Cột Sống Người Trẻ", "LUV ISSUES",
        "Chuyện Công Sở", "Muôn Thú Bất Ổn", "Con Sen", "Mê Tiền",
        "City", "Bắt Hình Bẻ Chữ", "Pickleball", "Yêu Nước",
        "Thơm Mùi Tiền", "Hợp Tác Xã", "Hôm Nay Hơi Mệt", "Cầu Lông",
        "Pilates", "Mom Club", "No Em Chít Mớt", "My Moods",
    ]
    for cname in diverse_order:
        citems = by_col.get(cname, [])
        if citems:
            best = sorted(citems, key=lambda x: (1 if x["ocr_status"] == "readable_high" else 0, x["ocr_confidence"]), reverse=True)[0]
            showcase.append(best)
    build_contact_sheet(
        "HƠI MỆT • MASTER CROSS-COLLECTION SHOWCASE",
        "20 isolated prints spanning 20 thematic collections across hoimet.co",
        showcase,
        SHEETS_DIR / "master_showcase.png",
    )

    # Long-sleeve showcase
    long_items = [d for d in unique_designs if d["available_on"] in ("long_only", "both") and d["ocr_status"] != "not_extracted"]
    long_ranked = sorted(long_items, key=lambda x: (1 if x["available_on"] == "long_only" else 0, x["ocr_confidence"]), reverse=True)[:20]
    build_contact_sheet(
        "HƠI MỆT • ÁO THUN DÀI TAY SHOWCASE",
        f"{len(long_items)} designs available on long-sleeve tees",
        long_ranked,
        SHEETS_DIR / "long_sleeve_showcase.png",
    )

    build_html_gallery(unique_designs, dna_stats)


if __name__ == "__main__":
    main()
