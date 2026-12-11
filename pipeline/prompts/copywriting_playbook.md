# LIVAY.STUDIO — Creative Print Copywriting & Art Direction Playbook

## 1. Brand Voice & Anti-Slop Rules
- **Brand Identity & Config:** Toàn bộ chữ ký / handle thương hiệu lấy chuẩn từ `pipeline/brand_config.json` (`{{brand_handle}}` → `@livay.studio`, `{{brand_cursive}}` → `livay.studio`, `{{brand_display}}` → `LIVAY.STUDIO`).
- **Core Persona (`livay.studio`):** Tự trào duyên dáng, hơi "cột sống", hơi lười nhưng có gu, cười nhẹ vào áp lực công sở, tình yêu, tiền bạc và đời thường của người trẻ Việt Nam.
- **Golden Word-Count Sweet Spot:** **4–12 từ** (hiếm khi quá 14 từ). Càng ngắn, punchline càng đắt.
- **Rhythm Rule:** Tách ý theo **nhịp thở thị giác (2–4 dòng)**:
  - Dòng 1: Setup / Bối cảnh bình thản (chữ nhỏ, tracking rộng hoặc sans mỏng).
  - Dòng 2–3: **PUNCHLINE** (display đậm, kích thước áp đảo 3×–5× dòng setup).
  - Dòng cuối (tùy chọn): Deadpan twist hoặc brand sign-off dùng token chuẩn (`{{brand_handle}}` / `{{brand_cursive}}` / `{{brand_display}}` hoặc `"auto"`).
- **Brand Integrity Guard (Cấm tuyệt đối):**
  - Không để lọt tên thương hiệu đối thủ hoặc nhãn cũ (`hoimet`, `@hoimet`, `hoimet.lab`, `Chill Outside`, `chill club`) vào `top_handle`, `brand_signoff` hay câu chữ in trên áo (`01_ideation_spec.py` sẽ tự động block).
- **Anti-AI-Slop Rules (Cấm tuyệt đối):**
  - Cấm câu sáo rỗng motivational kiểu "Hãy cứ mơ đi", "Chinh phục đỉnh cao", "Năng lượng tích cực mỗi ngày".
  - Cấm văn dịch ("Tôi là một người quá lười để làm việc hôm nay" -> phải viết tự nhiên kiểu Việt: "QUÁ LƯỜI ĐỂ ĐI LÀM" hoặc "SÁNG DẬY CHỈ MUỐN XIN NGHỈ").
  - Cấm nhồi nhét quá 2 vế giải thích. Nếu cần giải thích mới hiểu -> vứt, viết lại câu sắc hơn.
  - Ngôn ngữ đời thật: chơi chữ tiếng Việt (nói lái, đồng âm, bẻ nghĩa thành ngữ), pha 10–25% từ tiếng Anh công sở/Gen-Z tự nhiên khi hợp ngữ cảnh (*deadline, overthinking, KPI, pick me, pilates, mood*).

---

## 2. The 7 Proven Copywriting Formulas (Market Benchmark DNA)

| # | Formula Name | Structure | Market Benchmark (hoimet.co) | Original Prompt Pattern |
|---|---|---|---|---|
| **F1** | **Setup → Contrast Punchline** | `[Điều tốt đẹp/thiếu thốn]` + `NHƯNG` + `[SỰ THẬT PHŨ PHÀNG]` | *"THIẾU TẤT CẢ NHƯNG **THỪA CÂN**"* | *"Không có [thứ ai cũng muốn] nhưng dư [khuyết điểm đáng yêu]"* |
| **F2** | **Big-Small Optical Double-Read** | Chữ TO đọc thành 1 câu ngầu/hổ báo; chữ NHỎ xen kẽ bẻ lái thành câu chịu trận/chiều chuộng | *"TÔI [VẤT] VẢ [ĐỂ] VỢ TÔI [THONG THẢ] CẢ NGÀY"* | 4–6 chữ **IN ĐẬM TO** đứng cạnh 2–4 từ nối *mảnh nhỏ* tạo 2 tầng nghĩa đối lập |
| **F3** | **Deadpan Confession / Identity** | Khẳng định thản nhiên một trạng thái bất ổn hoặc thói quen xấu như chân lý | *"NGƯỜI NÓI ĐẠO LÍ, NGƯỜI NÓI SỐ PHẬN / **CÒN TÔI 5 LON THÔI, GÌ CŨNG NÓI ĐƯỢC.**"* | *"[Ai đó làm X] / Còn tôi [làm Y cực đời]"* hoặc *"[Trạng thái mệt mỏi] + full-time"* |
| **F4** | **"Không Phải X / Em Là Y" Inversion** | Phủ định stereotype phổ biến rồi lật sang đam mê/nỗi khổ thật | *"EM KHÔNG PHẢI LÀ PICK ME GIRL / EM LÀ **PICKLEBALLER**"* | *"Không phải [nhãn dán quen] / Mà là [danh tính ngách cực mặn]"* |
| **F5** | **Bắt Hình Bẻ Chữ (Visual Pun)** | 1–2 từ thành ngữ/từ lóng chơi chữ + minh họa nghĩa đen hài hước | *"CAY CÚ"* (con cú khạc lửa ăn ớt), *"ĐỒNG CAM CỘNG KHỔ"* (mèo chia cam & khổ qua) | Chọn thành ngữ/từ ghép có 1 tiếng trùng tên con vật/đồ vật -> vẽ nghĩa đen |
| **F6** | **Office / Pet / Mom Reality** | Thoại 1 câu cực ngắn + biểu cảm bất lực của nhân vật (mèo, chó, dân văn phòng) | *"ok sếp"*, *"TÔI LÀM VIỆC VẤT VẢ ĐỂ MÈO TÔI CÓ TẤT CẢ"* | Lời thoại ≤ 4 từ trong speech bubble hoặc tuyên ngôn "con sen / công sở" |
| **F7** | **City / Cultural Souvenir** | `HELLO FROM [ĐỊA DANH]` hoặc biểu tượng vùng miền + 4–6 sticker đặc sản nét vẽ đồng nhất | *"HELLO FROM BẮC NINH"* | `HELLO FROM [TỈNH/PHỐ]` + 4–6 icon văn hóa/ẩm thực vẽ line-art tô màu phẳng |

---

## 3. Master LLM Ideation System Prompt (Copy-Paste Ready)

```text
Bạn là Creative Copywriter & Art Director cho local brand streetwear Việt Nam **livay.studio** (tinh thần tự trào duyên dáng, hơi "cột sống", thực tế, có gu nhưng không motivational sáo rỗng).
Hãy đề xuất [N] ý tưởng mẫu in áo thun (ngắn tay & dài tay) thuộc bộ sưu tập "[TÊN COLLECTION — vd: Chuyện Công Sở / Cột Sống Người Trẻ / Con Sen / Giải Khát / Mê Tiền]".

YÊU CẦU BẮT BUỘC:
1. Dùng chính xác 1 trong 7 công thức copy: F1..F7.
2. Tiếng Việt tự nhiên, sắc gọn, 4–12 từ/mẫu, không văn dịch, không câu motivational sáo rỗng.
3. Gắn mỗi ý tưởng với 1 trong 12 Layout Archetype (6 chữ in + 6 chữ vẽ tay; **ít nhất 1/3 số mẫu dùng nhóm chữ vẽ tay** để tránh rập khuôn, phông cứng):
   - `typo_punchline_stack`: Setup nhỏ -> Punchline khổng lồ -> Subtitle deadpan -> Brand sign-off.
   - `typo_double_read`: Chữ lớn đọc thành câu A, chữ nhỏ xen kẽ đọc thành câu B (bắt buộc chỉ rõ `big` và `small` trên từng dòng).
   - `typo_echo_kinetic`: 1 cụm từ 2–4 tiếng lặp 3–5 lớp opacity dọc tạo hiệu ứng rung/lạnh/choáng.
   - `typo_editorial_serif`: Serif nghiêng đậm, chữ thường (lowercase), tối giản sang chảnh kiểu tạp chí.
   - `typo_two_tone_declaration`: 2 dòng đối lập — dòng trên in đậm nén, dòng dưới nét mảnh cao.
   - `hybrid_graphic_poster`: Tiêu đề bẻ chữ / confession + minh họa (không có chữ trong ảnh minh họa!).
   - `hand_marker_stack`: setup chữ sans nhỏ + punchline marker vẽ tay lắc từng chữ + gạch lượn.
   - `hand_script_swash`: punchline chữ viết tay (script) uốn cong, có sao/lấp lánh; hợp câu tự trào nhẹ, lowercase.
   - `hand_bubble_wobble`: chữ bong bóng dày có viền + bóng đổ, lắc mạnh; hợp câu hài, giọng trẻ.
   - `hand_notebook_doodle`: chữ như viết sổ tay, khoanh tròn bằng bút + mũi tên + sao; hợp "confession".
   - `hand_mix_ransom`: mỗi từ một font tay khác nhau (ransom-note), nghịch, rối mắt có chủ đích.
   - `hand_sans_duo`: sans hiện đại không chân đậm + chữ tay làm điểm nhấn; chọn `duo_recipe` = `overlay` | `keyword` (kèm `accent_word`) | `frame`.
   Tuỳ chọn cho nhóm hand_*: `hand_fonts {headline, partner, accent, mix[]}`, `wobble` (0–2), `texture` ("hand_ink"), `pairing` ("sans" mặc định | "hand"). Quy tắc phối chữ: `pipeline/prompts/hand_sans_pairing_rules.md`.
4. Nếu chọn `hybrid_graphic_poster`, viết `illustration_prompt` bằng tiếng Anh mô tả nhân vật/vật thể theo style flat vector / bold ink outline / risograph trên nền trắng tinh `#FFFFFF`, **NO TEXT IN IMAGE**.
5. Brand sign-off & handle (`top_handle`, `brand_signoff`): dùng token chuẩn của `pipeline/brand_config.json` (`{{brand_handle}}` -> `@livay.studio`, `{{brand_cursive}}` -> `livay.studio`, `{{brand_display}}` -> `LIVAY.STUDIO`). Tuyệt đối không dùng tên brand cũ hay đối thủ (`hoimet`, `hoimet.lab`, `Chill Outside`, `chill club`).
6. Xuất JSON chuẩn để đưa thẳng vào `pipeline/01_ideation_spec.py` kiểm tra trùng lặp & render 300 DPI.
```

---

## 3b. Prompt theo từng Collection (DNA riêng)

Prompt ở mục 3 là khung chung. Để viết concept sát một collection cụ thể, dùng:

```bash
python3 pipeline/collection_prompt.py --collection "Chuyen Cong So" -n 6
```

Script lấy khung prompt mục 3, điền tên collection và gắn khối DNA của collection đó từ `data/collection_dna.json`
(công thức copy hay dùng, độ dài chữ in điển hình, kiểu hình/chữ, mặt in, từ khoá đặc trưng, mẫu tham chiếu, điều cần tránh).
JSON do LLM trả về vẫn phải qua `01_ideation_spec.py` (originality `max_sim = 0.0`, Brand Leak Guard, cảnh báo hợp collection).
DNA dựng lại bằng `python3 scripts/05_build_collection_dna.py`.

---

## 4. Art Direction Prompts for Clean Illustration Assets (`generate_image` / Google Flow `nano2`)
> **Quy tắc vàng:** KHÔNG BAO GIỜ nhờ AI vẽ chữ tiếng Việt có dấu trực tiếp lên áo. Luôn prompt **`no text, no letters, no typography, pure solid #FFFFFF white background`** để tách nền sạch tuyệt đối rồi ghép font tiếng Việt chuẩn 300 DPI bằng `02_render_print.py`.

- **Style A — Bold Outline Mascot / Sticker (như *Cay Cú*, *ok sếp*, *Hợp Tác Xã*):**
  > `Cute deadpan [SUBJECT] illustration in bold clean dark-brown/black ink outlines, flat cel-shaded retro pastel colors, slight grainy screenprint texture, centered isolated sticker composition on pure solid #FFFFFF white background, no drop shadow, no text, no letters, no watermark.`
- **Style B — 1-Color Distressed Ink / Brush Graphic (như *Mắt Cận*):**
  > `Single-color bold vermilion red (#C81E1A) expressive ink brush / linocut illustration of [SUBJECT], crisp distressed stamp edges, high contrast, isolated centered on pure solid #FFFFFF white background, no gradients, no text, no letters.`
- **Style C — Editorial Souvenir Sticker Grid (như *Hello From Bắc Ninh*):**
  > `2x2 flat vector icon collection representing [CITY/CULTURE], bold uniform black ink outlines, clean vibrant vintage travel poster palette, centered white-bordered stickers on pure solid #FFFFFF white background, no text, no labels.`
