# Hơi Mệt Studio (`hoimet.co` Archive & `livay.studio` 300 DPI Creative Print Pipeline)

Kho dữ liệu đầy đủ sản phẩm áo thun ngắn tay & dài tay được crawl từ [`hoimet.co`](https://hoimet.co/), tách nền mẫu in chính xác từng pixel, đọc chữ OCR tiếng Việt (`vie+eng`), kèm bộ pipeline tự động sáng tạo & xuất file in 300 DPI cấu hình thương hiệu **`livay.studio`** (`pipeline/brand_config.json`).

## Thống kê dữ liệu trong repo

- **95 collections** trên toàn site (`2,822` tổng sản phẩm lưu nén tại `data/products_all_raw.json.gz`).
- **1,710 SKUs áo thun mục tiêu:** `1,369` áo thun ngắn tay (`Áo Thun Relaxed Fit`) + `341` áo thun dài tay (`Áo Thun Dài Tay`).
- **1,350 thiết kế độc lập (`data/unique_designs.csv` & `.json`):** `1,014` chỉ ngắn tay • `317` cả hai dáng • `19` chỉ dài tay.
- **1,708 mẫu in tách nền sạch (`extracted/artwork_rgba/` & `extracted/readable_cards/`)** kèm **163** mẫu in mặt thứ 2 (`__side2`).
- **1,269 / 1,350 (94.0%)** mẫu đọc được chữ OCR tiếng Việt (`1,073` độ tin cậy cao, `196` trung bình, `80` đồ họa thuần).

## Cấu trúc thư mục

```text
hoimet_studio/
├── data/
│   ├── unique_designs.csv / .json       # 1,350 mẫu độc lập kèm OCR, collection, màu mực & link
│   ├── tees_extracted_prints.csv / .json # Đầy đủ 1,710 SKUs áo thun ngắn & dài tay
│   ├── collections_map.json             # Map toàn bộ 95 collections
│   ├── dna_stats.json                   # Thống kê định lượng Brand DNA
│   └── products_all_raw.json.gz         # Raw Shopify catalog nén gzip
├── extracted/
│   ├── artwork_rgba/                    # PNG nền trong suốt (1,708 chính + 163 mặt phụ)
│   └── readable_cards/                  # Thẻ xem chữ nét cao trên nền trắng/than đậm
├── gallery/
│   ├── index.html                       # Web explorer offline tìm kiếm có/không dấu
│   └── contact_sheets/                  # 10 bảng tổng hợp ảnh theo collection
├── pipeline/
│   ├── brand_config.json                # Cấu hình thương hiệu livay.studio & Brand Leak Guard
│   ├── prompts/copywriting_playbook.md  # 7 công thức copywriting & art-direction
│   ├── fonts/                           # 25 font Google Fonts Việt hóa cục bộ (.ttf)
│   ├── templates_blank/                 # 22 phôi áo trống sạch logo (8 màu ngắn tay + dài tay)
│   ├── 01_ideation_spec.py              # Validator + Brand Guard + check trùng 1,350 mẫu gốc + cảnh báo hợp collection (DNA)
│   ├── 02_render_print.py               # Renderer 300 DPI (3000x3600 RGBA) cho 6 layout archetypes
│   ├── 03_mockup_studio.py              # Ghép áo tự động đa màu + cận cảnh + lookbook 4 màu
│   ├── collection_prompt.py             # Sinh prompt viết concept theo DNA từng collection
│   ├── demo_concepts.json               # 6 concept thử nghiệm (livay.studio)
│   ├── demo_outputs/                    # Artwork 300 DPI + mockup + lookbook 6 mẫu demo
│   └── batch_01/                        # Batch 01 — 6 mẫu in mới 100% (livay.studio)
├── data/collection_dna.json             # DNA riêng của 25 collection (công thức, từ khoá, độ dài, mẫu tham chiếu, điều cần tránh)
├── scripts/                             # Bộ script crawl, trừ nền phôi áo, OCR, build gallery & 05_build_collection_dna.py
└── docs/REPORT.md                       # Báo cáo phân tích chi tiết Brand DNA & Pipeline
```

## Xem nhanh Gallery & Chạy Pipeline

1. **Mở kho tra cứu offline:** Mở file `gallery/index.html` trực tiếp trong trình duyệt (hoạt động cả `file://`, hỗ trợ lọc theo Collection, Dáng áo, Mặt in, Loại đồ họa và tìm kiếm tiếng Việt có/không dấu).
2. **Chạy pipeline sáng tạo cho bộ concept mới:**
   ```bash
   python3 pipeline/run_demo_batch.py --spec pipeline/demo_concepts.json --out-dir pipeline/demo_outputs
   ```
   *(Cần Python 3.12 với `playwright`, `opencv-python-headless`, `numpy`, `pillow`.)*

3. **Chạy theo Collection (DNA riêng từng collection):**
   ```bash
   # Dựng lại DNA từ 1,350 mẫu gốc (data/collection_dna.json)
   python3 scripts/05_build_collection_dna.py

   # Liệt kê collection có trong file concept
   python3 pipeline/run_demo_batch.py --spec pipeline/batch_01/concepts.json --list-collections

   # Render riêng 1 (hoặc nhiều) collection -> pipeline/collection_outputs/<slug>/ (không dấu cũng được)
   python3 pipeline/run_demo_batch.py --spec pipeline/batch_01/concepts.json --collection "Chuyen Cong So"
   python3 pipeline/run_demo_batch.py --spec pipeline/batch_01/concepts.json --collection "Giải Khát,Cột Sống Người Trẻ"

   # Prompt viết concept đã điền sẵn DNA của collection
   python3 pipeline/collection_prompt.py --list
   python3 pipeline/collection_prompt.py --collection "Chuyen Cong So" -n 6
   ```
   Cổng `01_ideation_spec.py` so từ vựng/độ dài của concept với DNA collection được gán và **chỉ cảnh báo** (`WARN`, không chặn) khi hợp collection khác rõ hơn. Collection ít mẫu (<10) chỉ có DNA mỏng; DNA không có trường layout archetype vì dữ liệu crawl không có.

## Cập nhật: đủ màu áo · mockup người mẫu · chữ vẽ tay

### 1. Mỗi mẫu in đủ màu áo
`03_mockup_studio.py` render **mọi màu đang bán**: áo ngắn tay 8 màu (Đen, Đỏ, Ghi, Hồng, Kem, Navy, Trắng, Vàng), áo dài tay 3 màu (Đen, Navy, Trắng).
- Ảnh đại diện = màu đầu tiên trong `shirt_colors` của spec: `{id}_mockup_<màu>.png`, `{id}_closeup_<màu>.png`.
- Mọi màu: `colorways/{id}_<màu>.png`; lookbook tất cả màu: `{id}_lookbook.png` (4x2 ngắn tay, 3x1 dài tay).
- Mực được chỉnh theo từng màu áo (tương phản WCAG; mực trung tính → #EDEDED trên áo tối, #1A1A1A trên áo sáng). Có thể ép bằng `ink_variants: {"Kem": ["#111111", "#B8291E"]}` trong spec.
- Font/bố cục của một mẫu **giống hệt nhau trên mọi màu** (seed theo `concept_id` gốc, bỏ hậu tố `__ink…`).

### 2. Crawl lại toàn bộ ảnh shop + kho ảnh người mẫu
```bash
python3 scripts/06_crawl_all_images.py     # data/image_inventory.json.gz
```
51,456 ảnh duy nhất / 2,837 sản phẩm (+ ảnh site). Chạy YuNet trên toàn bộ thumbnail: 237 ảnh có mặt, **17 ảnh người thật** (còn lại là nhân vật minh hoạ in trên áo) → `data/model_photo_corpus.json` (chỉ ghi thuộc tính: góc chụp, bối cảnh, pose, casting, kiểu máy; không dùng lại ảnh/người của hoimet). Ảnh người thật chỉ có ở trang chủ và `/collections/ao-thun`; ảnh sản phẩm là mockup phẳng.

### 3. Mockup người mẫu (`pipeline/04_model_mockup.py`)
- `pipeline/model_scenes.json`: 26 bối cảnh (phố, thang máy, bãi xe, hẻm, quán nhậu, sân thượng, studio…), 12 casting, 7 kiểu máy, trọng số màu áo (Đen/Trắng/Kem ưu tiên).
- `pipeline/prompts/model_mockup_system_prompt.md`: system prompt (look bible, yêu cầu cứng, negative prompt).
- Mỗi mẫu trong batch **khác** bối cảnh/casting/kiểu máy; ánh sáng máy không mâu thuẫn bối cảnh; màu áo không lặp quá nhiều trong batch.
- Quy trình 2 lượt với model ảnh: (1) người mẫu mặc áo trơn đúng màu → (2) "in" bản thiết kế thật lên áo bằng model (`{id}_print_ref.png` + `{id}_print_prompt.txt`) để có nếp vải, mực in, ánh sáng thật. Bản dập bằng code (`--photo CID=ảnh_áo_trơn`, tách áo bằng u2net_cloth_seg) giữ làm bản **đúng chữ 100%** để đối chiếu (`*_model_code_*.png`).
- Giới hạn đã kiểm: dòng chữ to thường đúng; dòng nhỏ (sub, chữ ký `livay.studio`) đôi khi sai chữ. Đã có cổng kiểm tự động (mục 3b).
- **Cặp đôi** (`--pairs N`): 2 cảnh 2 người (`pair_kerb_back`, `pair_walk_front`), cả hai mặc cùng áo + cùng bản in; prompt tự chuyển sang "BOTH people's t-shirts". Mặc định tắt (`--pairs 0`) để re-plan batch cũ không đổi cảnh. Bản dập code không hỗ trợ cảnh 2 người (bỏ qua, bắt buộc dùng lượt in bằng model).
- Tách áo: u2net_cloth_seg + `drop_foreign()` loại dây đeo / tay / tóc / túi nằm trong hình áo (blob lệch màu so với màu áo) để mực không đè lên chúng.

### 3b. Kiểm chữ OCR + sinh ảnh tự động
```bash
python3 pipeline/model_verify.py concepts.json CID=anh.jpg ...        # OCR (Tesseract vie+eng) vùng áo, đối chiếu từng dòng chữ của spec
python3 pipeline/05_generate_model_photos.py concepts.json --dir <out>/model_mockups --backend gemini|flow|none
```
- `model_verify.py` so từng đơn vị chữ (to / nhỏ) với điểm đọc được trên **bản in phẳng** `{id}_print_ref.png` (font vẽ tay khó đọc với Tesseract, nên ngưỡng = min(82, điểm_bản_phẳng − 10); dòng mà chính bản phẳng cũng không đọc được (<55) được ghi `??` = *không tự kiểm được, phải xem mắt*).
- `05_generate_model_photos.py`: lượt 1 ảnh áo trơn → lượt 2 in bản thiết kế → OCR → thử lại tối đa N lần → nếu vẫn sai: `--fallback code` (bản dập code đúng chữ) hoặc `--fallback best` (giữ ảnh AI tốt nhất, gắn `needs_review`). Ghi `model_qa_report.json`.
  - `gemini`: REST, cần `GEMINI_API_KEY` (mặc định `gemini-3-pro-image-preview`, đổi bằng `--gemini-model`). **Chưa chạy thật vì chưa có key.**
  - `flow`: MCP Flow của anh (`GFLOW_BEARER_TOKEN`). Flow đọc `reference_images` từ ổ đĩa của máy chủ Flow nên VM này không đưa được ảnh tham chiếu → chỉ làm được lượt 1 (text→ảnh). Flow không có Nano Banana 3 (chỉ nano2 / nano2-lite / nano-pro).
  - `none`: chỉ chấm các ảnh đã có.


### 4. Chữ vẽ tay tiếng Việt + phối với sans hiện đại
```bash
python3 scripts/07_fetch_hand_fonts.py     # tải & kiểm dấu tiếng Việt, -> pipeline/fonts/hand/
python3 scripts/08_font_specimen.py        # bảng mẫu chữ
```
- 55 font (12 marker, 10 bubble, 9 script, 9 casual, 15 sans) trong `pipeline/fonts/hand/hand_fonts.json`, đều đã kiểm đủ dấu tiếng Việt.
- 6 archetype mới trong `pipeline/hand_lettering.py`: `hand_marker_stack`, `hand_script_swash`, `hand_bubble_wobble`, `hand_notebook_doodle`, `hand_mix_ransom`, `hand_sans_duo` (3 công thức `overlay` / `keyword` / `frame`). Nét lắc từng chữ, vòng/mũi tên/sao vẽ tay, viền mực lem.
- Quy tắc phối chữ: `pipeline/prompts/hand_sans_pairing_rules.md`, rút từ skill `typeface-pairing` + `web-typography` (`pipeline/prompts/typography_skills/`, giấy phép MIT, nguồn trong README ở đó).
- Mẫu thử: `pipeline/hand_demo_concepts.json` → `pipeline/hand_demo_outputs/`.
- **Tối thiểu 1/3 mỗi batch (≥3 mẫu) phải dùng archetype `hand_*`**: cổng `01_ideation_spec.py` báo `hand-quota FAIL` (exit 1) nếu thiếu; `--no-hand-quota` để bỏ qua (batch_01 và demo cũ là bản trước quy tắc). `collection_prompt.py` đã đưa yêu cầu này vào prompt LLM.
- Viền bubble tự sáng lên + dày hơn khi mực viền quá tối trên áo tối; vòng khoanh notebook ôm sát chữ (không còn kéo giãn).

### 5. Dung lượng repo
`colorways/`, `*_model_code_*.png`, `*_print_300dpi.png` không còn được theo dõi (`.gitignore`) — chạy lại `03_mockup_studio.py` / `04_model_mockup.py` để tái tạo. Lịch sử cũ vẫn chứa các file này (`.git` ≈ 1.2 GB); thu nhỏ thật sự cần viết lại lịch sử (`git filter-repo`) + force-push, chưa làm vì cần anh đồng ý.

