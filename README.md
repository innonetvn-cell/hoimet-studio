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
│   ├── 01_ideation_spec.py              # Validator + Brand Guard + check trùng 1,350 mẫu gốc
│   ├── 02_render_print.py               # Renderer 300 DPI (3000x3600 RGBA) cho 6 layout archetypes
│   ├── 03_mockup_studio.py              # Ghép áo tự động đa màu + cận cảnh + lookbook 4 màu
│   ├── demo_concepts.json               # 6 concept thử nghiệm (livay.studio)
│   ├── demo_outputs/                    # Artwork 300 DPI + mockup + lookbook 6 mẫu demo
│   └── batch_01/                        # Batch 01 — 6 mẫu in mới 100% (livay.studio)
├── scripts/                             # Bộ script crawl, trừ nền phôi áo, OCR & build gallery
└── docs/REPORT.md                       # Báo cáo phân tích chi tiết Brand DNA & Pipeline
```

## Xem nhanh Gallery & Chạy Pipeline

1. **Mở kho tra cứu offline:** Mở file `gallery/index.html` trực tiếp trong trình duyệt (hoạt động cả `file://`, hỗ trợ lọc theo Collection, Dáng áo, Mặt in, Loại đồ họa và tìm kiếm tiếng Việt có/không dấu).
2. **Chạy pipeline sáng tạo cho bộ concept mới:**
   ```bash
   python3 pipeline/run_demo_batch.py --spec pipeline/demo_concepts.json --out-dir pipeline/demo_outputs
   ```
   *(Cần Python 3.12 với `playwright`, `opencv-python-headless`, `numpy`, `pillow`.)*
