# Sửa OCR đọc thiếu text — App_CheDong_PDF ver10

Ngày: 2026-08-20 | File mới: `App_CheDong_PDF ver10.py` (ver9/ver5 giữ nguyên)

## Triệu chứng
Xem trước hiện `·`, `|_ Casper |`, `Hin © 2 OR eT cal ©`, `DRE Ger ea`, `FEET ORE ETT STITT]`.
Cả ver5 và ver9 lỗi giống nhau vì dùng chung lõi OCR.

## Nguyên nhân (5 lỗi độc lập)

1. **Không xóa đường kẻ bảng trước OCR** — `ocr_col()` cắt nguyên cột rồi đưa cả kẻ ngang/dọc
   vào Tesseract. Kẻ bị đọc thành ký tự (`|` `_` `©` `#§`), chữ ngắn ("Apple", "Dell") bị nát.
2. **Trang scan cong/vênh** — cùng một đường kẻ lệch 19–23px giữa hai mép, dòng chỉ cao 34–35px.
   Lưới dòng chung ⇒ chữ bị gán nhầm dòng hoặc cắt cụt.
3. **`detect_grid` mất/thừa dòng** — đường kẻ cong tạo 2 đỉnh cách 11px trên phép chiếu ⇒
   sinh "dòng ma" cao 11px, lệch chỉ số toàn bộ phần dưới bảng. Payoo trang 2: 148 dòng thay vì 75.
4. **Khung bảng lấy từ contour** — vết bẩn ở lề trái bị nối vào lưới, kéo mép trái lệch 273px
   (MWG.pdf) ⇒ cột "Hãng" trượt sang cột kế bên.
5. **Nhị phân hóa sai thứ tự** — `_prep` thêm viền trắng TRƯỚC Otsu, kéo ngưỡng lệch ⇒
   dòng Grand Total nền xám thành đen đặc, không đọc được.

## Đã sửa

| Hàm | Thay đổi |
|---|---|
| `line_masks()` (mới) | Dò kẻ chịu nghiêng: nở ±2px theo trục vuông góc + kernel ngắn (W/40) |
| `_thin_only()` (mới) | Bỏ mảng dày khỏi mặt nạ kẻ (bề dày = diện tích/chiều dài) — giữ dòng tô nền xám |
| `strip_lines()` (mới) | Xóa kẻ khỏi ảnh trước OCR, vá nét chữ bị cắt |
| `_line_centers()` (mới) | Mỗi đường kẻ = 1 thành phần liên thông ⇒ hết dòng ma |
| `detect_grid()` | Khung bảng lấy từ đường kẻ thay vì contour |
| `row_offsets()` (mới) | Lưới dòng RIÊNG từng cột, bám tuần tự (±9px/dòng) + chọn phương án ôm nhiều chữ nhất |
| `ocr_col()` | Chạy trên ảnh đã xóa kẻ, psm 4→6, phóng to tự động (~88px/dòng), lọc token rác |
| `ocr_cell()` | Otsu trước khi thêm viền, bỏ qua ô trắng, dùng lại cho ô đọc sót |
| `apply_mask()` | Che theo lưới RIÊNG từng cột ⇒ hết rò mép chữ dòng bên cạnh |
| `is_total()` | Khớp mờ ⇒ bắt được "Grend Total" (OCR sai do nền xám) |
| `LANG_HANG` | Cột Hãng dùng `vie+eng` (Hòa Phát, Sunhouse…), tự lùi về `eng` nếu thiếu gói vie |

Đã xóa code chết: `col_ranges`, `split_rows`, `_has_header`, `_ntext`.

## Kết quả đo (21 trang, 3 file)

Ô trống (OCR không ra chữ) mỗi trang — ver9 → ver10:

| File | ver9 | ver10 |
|---|---|---|
| TP.pdf p1 | 12 ô Hãng trống | **0** |
| TP.pdf p2 | 3 trống, dòng lệch | **0** |
| MWG.pdf p1–p5 | 0–6 trống, **cột lệch hẳn** (đọc nhầm cột) | **0–1** (dòng cuối rỗng thật) |
| Payoo p2 | **148 dòng** (75 thật), 73 trống | **75 dòng, 0 trống** |
| Payoo p3 | 98 dòng, 39 trống | **59 dòng, 0 trống** |

Đối chiếu tay TP.pdf trang 1: **57/57 dòng khớp 100%** với bản gốc (Acer…Sunhouse), trang 2: 11/11.
Dòng Grand Total: nhận đúng ở đúng 5 trang cuối section, 0 nhận nhầm.

Tốc độ: 1.0–2.3 s/trang (ver9: 0.5–4.0 s). Payoo p2 nhanh gấp ~2× do hết dòng ma.

## Kiểm chứng đã chạy
- Đối chiếu từng dòng ver9 vs ver10 trên TP.pdf p1/p2, MWG.pdf p1 (so với ảnh gốc).
- Quét 21 trang / 3 file: số dòng, ô trống, hướng xoay.
- End-to-end tạo PDF: TP (Apple/LG), MWG (Apple/LG), Payoo (Nhóm=Laptop) — 0 trang không đọc được.
- Xem ảnh PDF ra: dòng giữ đủ, dòng che sạch, mộc đỏ + chữ ký nguyên vẹn, dòng Grand Total giữ đúng 1 dòng.
- Khởi tạo GUI OK.

## Lỗi OCR còn lại (không cản khớp từ khóa)
`Máy diặt`, `Huawel`, `Pramle`, `Samsuna`, `Hòa Phat`, `Smartophone`…
Đã kiểm tra: đều vẫn khớp qua `_hit()` (ngưỡng mờ 0.80 cột Hãng / 0.74 cột Nhóm).

## Môi trường
Máy này trước đó **chưa có Tesseract** — đã cài Tesseract 5.4.0 (`C:\Program Files\Tesseract-OCR`).
Gói `vie` KHÔNG có trong bản cài; đã tải riêng vào `%LOCALAPPDATA%\tessdata` và test bằng
biến môi trường `TESSDATA_PREFIX`.

## Câu hỏi chưa giải quyết
1. Máy chạy app thật đã có gói `vie` chưa? Nếu chưa, cần cài lại Tesseract có tick Vietnamese,
   hoặc chép `vie.traineddata` vào `C:\Program Files\Tesseract-OCR\tessdata\` (cần quyền admin).
   App có nút "Kiểm tra cài đặt" báo thiếu/đủ gói.
2. Vết lấm tấm còn sót trong vùng đã che: do luật giữ mực đỏ `is_red` giữ lại nhiễu màu JPEG ở
   viền chữ. Có từ ver9, không đọc được nội dung. Siết luật này sẽ giảm lấm tấm nhưng có nguy cơ
   mất nét mộc đỏ nhạt — cần bạn quyết.
3. Có cần đồng bộ ver10 ngược lại vào ver9/ver5, hay bỏ 2 bản cũ?
