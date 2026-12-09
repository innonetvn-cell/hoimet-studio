# Hơi Mệt (`hoimet.co`) — Báo Cáo Crawl, Tách Mẫu In Rõ Chữ & Pipeline Sáng Tạo Mẫu In

## 1. Tổng Quan Dữ Liệu Đã Crawl & Tách Mẫu In

| Hạng Mục | Kết Quả Thực Tế | Ghi Chú Kỹ Thuật |
|---|---:|---|
| **Tổng collection trên site** | **95** | Bao gồm garment collections & thematic collections |
| **Tổng sản phẩm toàn site** | **2,822** | Lưu nén tại `data/products_all_raw.json.gz` |
| **Áo thun ngắn tay (`ao-thun`)** | **1,369 SKUs** | Form *Áo Thun Relaxed Fit* |
| **Áo thun dài tay (`ao-thun-dai-tay`)** | **341 SKUs** | Form *Áo Thun Dài Tay* |
| **Tổng áo thun mục tiêu** | **1,710 SKUs** | Gộp thành **1,350 mẫu thiết kế độc lập (`unique_designs`)** |
| **Phân bổ dáng áo theo mẫu** | **1,014** ngắn tay • **317** cả hai • **19** chỉ dài tay | Khử trùng lặp phiên bản ngắn & dài tay |
| **Tách mẫu in chính xác từng pixel** | **1,708 / 1,710** | Trừ nền phôi áo sạch bóng (99.7%); 2 mẫu *Basic* trơn |
| **Mẫu dùng ảnh phóng đại `c_nsau`** | **590 mẫu** | Độ phân giải chữ cực nét không mất viền |
| **Mẫu in 2 mặt cỡ lớn (`__side2`)** | **163 mẫu** | Tự động phát hiện và tách riêng mặt đối diện |
| **Đọc chữ OCR (`vie+eng`)** | **1,269 / 1,350 (94.0%)** | **1,073** tin cậy cao + **196** trung bình + **80** đồ họa thuần |

---

## 2. Hình Ảnh Minh Chứng Mẫu In Đã Tách Sạch

### Master Cross-Collection Showcase
![Master Showcase](../gallery/contact_sheets/master_showcase.png)

### Áo Thun Dài Tay Showcase
![Long Sleeve Showcase](../gallery/contact_sheets/long_sleeve_showcase.png)

### Bộ Sưu Tập LUV ISSUES & Chuyện Công Sở
![LUV ISSUES](../gallery/contact_sheets/sheet_luv_issues.png)
![Chuyện Công Sở](../gallery/contact_sheets/sheet_chuyen_cong_so.png)

---

## 3. Phân Tích DNA Thương Hiệu Hơi Mệt (Từ 1,350 Thiết Kế)

### Phân Bổ Collection Chủ Đề

| Thematic Collection | Số Mẫu Độc Lập | Tổng SKU Áo Thun | Trục Nội Dung Cốt Lõi |
|---|---:|---:|---|
| **LUV ISSUES** | 239 | 301 | Tình yêu éo le, "tư tưởng không thông", thả thính ngược |
| **Chuyện Thường Nhật** | 221 | 252 | Cà khịa thói quen hàng ngày, tự trào hài hước |
| **Muôn Thú Bất Ổn** | 132 | 162 | Mèo, chó, vịt meme kết hợp câu thoại ngắn bất lực |
| **Chuyện Công Sở** | 126 | 172 | Deadline, sếp, KPI, tăng ca, giả vờ chăm chỉ |
| **Cột Sống Người Trẻ** | 78 | 119 | Đau lưng, overthinking, lười biếng, mất ngủ |
| **Ngưỡng Thất Bại** | 63 | 104 | Gym, tập tạ, bỏ cuộc có văn hóa |
| **City** | 63 | 67 | Tự hào địa phương (`Hello From Bắc Ninh`, `Hà Nội Việt Nam`) |
| **Cầu Lông / Pickleball / Pilates** | 131 | 133 | Thể thao lifestyle + chơi chữ bắt trend |
| **Giải Khát / Mê Tiền / Con Sen** | 130 | 187 | Nhậu nhẹt, cần tiền, làm nô lệ cho chó/mèo |
| **Nhóm Ngách Khác** | 167 | 213 | Yêu Nước, Tết/Thơm Mùi Tiền, Mom Club, Noel, Hợp Tác Xã, Bắt Hình Bẻ Chữ |

### Thông Số Thiết Kế & Bố Cục
- **Mặt in:** **48.6%** In lưng (`656`) • **40.4%** In ngực (`545`) • **11.0%** Cả hai mặt (`149`).
- **Phong cách đồ họa:** **54.5%** Thuần chữ (`736`) • **31.9%** Minh họa chủ đạo (`431`) • **13.5%** Chữ + Đồ họa (`182`).
- **Số màu mực:** **43.9%** 1 màu (`593`) • **41.3%** 2–3 màu (`558`) • **14.7%** Đa sắc (`198`).
- **Độ dài câu chữ:** Trung vị **6 từ** (`P25 = 3` từ, `P75 = 10` từ, trung bình `9.26` từ).
- **Màu áo nền Hero (`1,710` SKUs):** Kem (`546`) → Đen (`442`) → Trắng (`294`) → Navy (`112`) → Hồng (`108`) → Đỏ (`89`) → Ghi (`82`) → Vàng (`36`).

### 7 Công Thức Copywriting Cốt Lõi
1. **Setup → Contrast Punchline:** *"THIẾU TẤT CẢ NHƯNG **THỪA CÂN**"*, *"ĐI LÀM THÌ KINH KHỦNG"*
2. **Big-Small Optical Double-Read:** *"**TÔI** vất **VẢ** để **VỢ TÔI** thong thả **CẢ NGÀY**"*
3. **Deadpan Confession / Identity:** *"NGƯỜI NÓI ĐẠO LÍ, NGƯỜI NÓI SỐ PHẬN / **CÒN TÔI 5 LON THÔI, GÌ CŨNG NÓI ĐƯỢC.**"*
4. **"Không Phải X / Em Là Y" Inversion:** *"EM KHÔNG PHẢI LÀ PICK ME GIRL / EM LÀ PICKLEBALLER"*
5. **Bắt Hình Bẻ Chữ (Visual Pun):** *"CAY CÚ"* (cú khạc lửa), *"ĐỒNG CAM CỘNG KHỔ"* (mèo chia cam & khổ qua)
6. **Office / Pet Deadpan Meme:** *"ok sếp"*, *"ĐAU SAO KHÔNG BUÔNG / vì còn yêu"*
7. **City / Cultural Souvenir:** *"HELLO FROM BẮC NINH"* + bộ sticker vector đặc sản

---

## 4. Pipeline Sáng Tạo Mẫu In 300 DPI & Kết Quả Thử Nghiệm

```mermaid
flowchart LR
  A["1. Ideation & Copy Playbook"] --> B["2. Originality Gate (01_ideation_spec.py)"]
  B -->|"Pass: Không trùng 1,350 mẫu"| C["3. Hybrid Asset Prep (AI Image, NO TEXT)"]
  B -->|"Pure Typo"| D["4. 300 DPI Vietnamese Renderer (02_render_print.py)"]
  C -->|"Tách nền trắng #FFFFFF"| D
  D -->|"3000x3600 Transparent PNG"| E["5. Multi-Colorway Mockup Studio (03_mockup_studio.py)"]
```

### 6 Mẫu Thử Nghiệm Mới 100% (`max_sim = 0.0`)
![Demo 6 Concepts Showcase](../pipeline/demo_outputs/demo_6_concepts_showcase.png)
![C06 Cháy Túi Lookbook](../pipeline/demo_outputs/C06_chay_tui_lookbook.png)
