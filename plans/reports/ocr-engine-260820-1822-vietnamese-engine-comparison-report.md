# So sánh engine OCR tiếng Việt + audit toàn bộ input

Ngày: 2026-08-20 | Áp dụng vào: `App_CheDong_PDF ver10.py`

## 1. Audit toàn bộ thư mục input

3 file / 21 trang / 2136 ô dữ liệu.

| Chỉ số | Kết quả |
|---|---|
| Trang không đọc được bảng (phải che mù) | **0** |
| Dòng bị mất / lệch | **0** (đối chiếu tay TP p1, TP p2, MWG p1) |
| Dòng "trống" | 8 — đều là dải thừa 18–31px dưới đáy bảng (viền đôi), **0 pixel mực**, không phải dữ liệu |
| Ô sai ký tự (đo trên 192 ô có đáp án tay) | **15 → 92.2% ô đúng, CER 0.90%** |
| Ô sai làm **lọt dòng khi lọc từ khóa** | **0/15** — cả 15 vẫn khớp qua bộ so mờ |

E2E tạo PDF cho cả 3 file: chạy sạch, 0 trang lỗi.

## 2. Cải tiến đã áp dụng: `--oem 1`

Ép Tesseract chỉ dùng mạng LSTM, không rơi về engine cũ.

| Cấu hình | Ô sai /114 (TP p1) | CER |
|---|---|---|
| Mặc định `oem 3` | 8 | 0.66% |
| **`--oem 1`** ✅ | **5** | **0.47%** |

Đã kiểm tra lại 21 trang: không trang nào hồi quy.

## 3. So engine trên cùng 192 ô

Xuất từng ô thành ảnh (đã xóa kẻ), chạy 3 engine trên **cùng dữ liệu**, chấm bằng đáp án gõ tay.

| Engine | Ô sai /192 | Đúng % | CER | ms/ô |
|---|---|---|---|---|
| **Tesseract 5.4 `--oem 1`** ✅ | **15** | **92.2%** | **0.90%** | **17** |
| VietOCR vgg_seq2seq (ảnh cắt sát) | 29 | 84.9% | 1.81% | 31 |
| VietOCR vgg_transformer (ảnh cắt sát) | 31 | 83.9% | 1.86% | 56 |
| VietOCR vgg_seq2seq (ảnh ô nguyên) | 54 | 71.9% | 9.47% | 37 |
| PaddleOCR latin_PP-OCRv5_mobile_rec | 66 | 65.6% | 3.75% | 99 |
| PaddleOCR PP-OCRv5_mobile_rec | 69 | 64.1% | 4.44% | 97 |
| VietOCR vgg_transformer (ảnh ô nguyên) | 100 | 47.9% | 23.55% | 120 |

**PaddleOCR loại thẳng: nó nuốt dấu tiếng Việt.** `Máy tính bảng`→`Máy tnh bng`,
`Đồng hồ Nam Dây kim loại`→`Đng h Nam Dåy kim loal`. Model `latin`/`PP-OCRv5` không phủ đủ
bộ ký tự tiếng Việt. Pipeline đầy đủ của Paddle còn sập ở model dò chữ (lỗi oneDNN trên máy này),
phải chạy riêng phần nhận dạng.

Tách theo cột — Tesseract thắng **cả hai**, không có lai ghép nào tốt hơn:

| Engine | Hãng sai /96 | Nhóm sai /96 |
|---|---|---|
| Tesseract `--oem 1` | **6** | **9** |
| VietOCR seq2seq | 16 | 13 |
| VietOCR transformer | 14 | 17 |

**VietOCR còn có kiểu lỗi nguy hiểm hơn**: bịa thêm ký tự — `Oppo`→`Oppos`, `Realme`→`Realmen`,
`Sharp`→`Sharps`, `Samsung`→`Samsung 1`. Tesseract chỉ đọc nhầm, không thêm chữ.

Tesseract nhanh hơn 2–6 lần và chính xác gấp đôi engine tốt thứ nhì.

## 4. Các hướng đã thử và LOẠI

| Hướng | Kết quả | Lý do loại |
|---|---|---|
| `tessdata_best` | 6 ô sai (vs 5) | Nhóm khá hơn, Hãng tệ hơn, chậm 30% |
| Khớp về từ điển tự dựng | 5 → **6** ô sai | Từ điển tự dựng chứa luôn lỗi OCR. `Realme` bị snap thành **`Dreame`** (hãng khác có thật) |
| Tăng DPI render (200/225/300/400/500) | **15 ô sai ở mọi mức** | `fit_scale()` đã chuẩn hóa cỡ chữ; ảnh nhúng chỉ ~225dpi nên render cao hơn không thêm thông tin |
| `--psm 4` (ver9 dùng) | 32 ô sai | Sai hàng loạt |

## 5. Kết luận về 15 lỗi còn lại

Toàn bộ thuộc **một lớp lỗi duy nhất: i → l** và **le → te**:
`Casio→Caslo` (×4), `Huawei→Huawel`, `Pramie→Pramle`, `Unisex→Unlsex`, `Tivi→TIvl`,
`Apple→Appte` (×2), `loại→toại`, `giặt→diặt/aiặt`.

**Cả VietOCR lẫn PaddleOCR đều mắc y hệt** — cả ba engine độc lập đều đọc `Casio` thành `Caslo`
(VietOCR: `Dalkin`, `Arlston`, `Amazflt`) ⇒ lỗi nằm ở **pixel gốc**, không phải ở engine. Ảnh nhúng chỉ 1719×2477 (~225 dpi hiệu dụng); ở cỡ chữ đó nét `i` và `l` gần như trùng nhau.

Muốn hết lớp lỗi này chỉ có cách **scan lại ở 300–400 dpi**. Đổi engine không giải quyết được.

## Câu hỏi chưa giải quyết
1. Có thể scan lại nguồn ở 300–400 dpi không? Đó là cách duy nhất xóa hẳn 15 lỗi này.
2. Gói `vie` trên máy chạy app thật — đã có chưa? (bấm "Kiểm tra cài đặt" trong app)
3. Dọn môi trường thử nghiệm `%LOCALAPPDATA%\ocrb` (~2GB) và `%LOCALAPPDATA%\tessdata_best` (27MB)?
