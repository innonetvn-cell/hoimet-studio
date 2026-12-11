# Quy tắc phối chữ: tay vẽ × sans hiện đại (livay.studio)

Rút từ skill `typeface-pairing` + `web-typography` (xem `typography_skills/README.md`), áp vào pipeline in áo.

1. **Tương phản rõ hoặc đồng nhất hẳn, không lửng lơ.** Chữ tay (cong, nét bút) đi với sans không chân (hình học, thẳng) là tương phản về *khung chữ*. Không ghép hai font tay gần giống nhau.
2. **Một chữ tay là "diễn viên chính", sans là "dàn nhạc".** Chữ tay = punchline / từ khoá. Sans = setup, sub, chữ ký (viết HOA, tracking rộng).
3. **Tối đa 2 họ chữ trong một mẫu** (ngoại trừ `hand_mix_ransom`, cố ý ransom-note, nhưng vẫn chỉ 1 sans phụ).
4. **Khớp x-height tại chỗ giao nhau.** `fs()` / `xh_match()` trong `hand_lettering.py` đổi cỡ sans theo x-height để hai họ trông cùng cỡ.
5. **Chữ viết tay/script chỉ làm điểm nhấn**, không dùng cho đoạn dài. Câu dài (sub) luôn là sans.
6. **Cả hai font phải đủ dấu tiếng Việt** (`vietnamese_coverage` trong `fonts/hand/hand_fonts.json` được kiểm bằng fontTools lúc tải). Font thiếu `đ`, dấu thanh bị loại.
7. **Độ đậm cùng hạng.** Sans 700–800 khi đứng cạnh marker/bubble 800; sans 600 cạnh script.
8. **Màu**: sans dùng mực chính (ink0), chữ tay dùng mực nhấn (ink1). Mực được chỉnh theo màu áo (WCAG) ở `03_mockup_studio.py`.
9. **Nét tay phải "đời"**: wobble từng chữ (seed theo concept_id), word-spacing 0.14em cho font bút, filter `hand_ink` làm méo mép nhẹ. Đừng bật cho sans partner nếu chữ nhỏ bị nhoè (filter áp cả stage ở tỉ lệ 7 nên vẫn đọc được).
10. **Đánh giá ở chỗ hai font gặp nhau**, không đánh giá từng font riêng.

## 3 công thức của `hand_sans_duo`
| duo_recipe | Cách làm |
|---|---|
| `overlay` | setup sans HOA cực đậm, punchline tay xoay nhẹ đè lên (margin âm) |
| `keyword` | cả câu sans HOA đậm, 1 từ (`accent_word`, mặc định từ cuối) là chữ tay to hơn, xoay, đè |
| `frame` | punchline tay ở giữa, setup/sub sans nhỏ tracking rộng kẹp giữa hai đường kẻ |

Override trong spec: `hand_fonts {headline, partner, accent, mix[]}`, `pairing: "hand"` (bỏ sans), `wobble`, `texture`, `duo_recipe`, `accent_word`.
