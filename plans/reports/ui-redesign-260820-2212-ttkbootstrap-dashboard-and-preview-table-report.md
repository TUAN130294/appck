# Làm lại giao diện — xong

Ngày: 2026-08-20 | File: `App_CheDong_PDF ver10.py` (1667 dòng) | Ảnh + hướng dẫn: `docs/giao-dien-va-cai-dat.md`

## Đã làm

Thay toàn bộ khối giao diện bằng **ttkbootstrap**, giữ nguyên 100% phần OCR / che dòng.

| | Trước | Sau |
|---|---|---|
| Danh sách file | Listbox chỉ tên file | Bảng: tên, số trang, trạng thái phân tích |
| Xem trước | Chuỗi checkbox, cột lệch (font tỷ lệ + đệm khoảng trắng) | Bảng cột thẳng hàng, gom theo trang |
| Nhìn ra dòng bị che | Phải soi từng ô tích | **Dòng bị che xám đi**, dòng giữ chữ đậm |
| Chọn hàng loạt | Không có | Chọn/bỏ tất cả · chọn cả trang bằng ô Giữ ở dòng Trang |
| Tìm kiếm | Không có | Ô tìm nhanh + lọc "chỉ hiện dòng ⚠" |
| Đếm | Không có | `Giữ n / m dòng`, đổi thành `Hiện n dòng khớp` khi đang lọc |
| Nút chính | Ngang hàng nút phụ | *Tạo PDF* nền xanh, ngoài cùng phải theo quy ước Windows |
| Cảnh báo danh sách | Khối chữ tràn 3 dòng ở đầu | Gọn ở thanh dưới + dấu ⚠ nền nhạt từng dòng |
| Nền tối | Không có | Có, nhớ lựa chọn |
| Tiến trình | Chỉ dòng chữ | Thanh chạy khi đang xử lý |

Phím tắt: Space / Enter đổi trạng thái các dòng đang chọn. Bấm đúp file = mở Xem trước.

## Ba lỗi phải sửa dọc đường

**1. Cỡ chữ nổ tung gấp 2–3 lần.** Ban đầu tôi đổ lỗi cho ttkbootstrap đặt sai `tk scaling`
rồi tự đặt lại theo `GetDpiForSystem()` — làm hỏng thêm. Đo kỹ mới ra: máy test là phiên ảo
**1080×2416 @ 240 DPI**, chữ 45px là **đúng**. Lỗi thật là `geometry()` tính bằng pixel nên
cửa sổ 1060px chỉ rộng 4.4 inch. Sửa: cỡ chữ để đơn vị point (tự theo DPI), còn kích thước
cửa sổ nhân theo hệ số DPI và kẹp không vượt màn hình (`ui_scale` + `fit_window`).

**2. Font tự đặt bị thu gom rác.** `tkfont.Font(name="AppTitle", ...)` không giữ tham chiếu
thì Tk xóa luôn font, widget rơi về font mặc định. Sửa: giữ ở `root._fonts`.

**3. `main thread is not in main loop`.** Luồng nền gọi `self.after()` sau khi cửa sổ đã đóng.
Sửa: gom vào `_ui()` có bọc try/except, thay cho 5 chỗ gọi `after()` rải rác.

Thêm biến môi trường `CHEDONG_UI_SCALE` để ép hệ số phóng khi Windows báo sai DPI.

## Kiểm chứng

Viết bộ kiểm thử chức năng tự động (`test_gui_func.py`) — bấm thử từng nút không cần người ngồi click.
**20/20 đạt**: dựng cửa sổ, thêm/bỏ file, đổi nền tối, đổi màu nhãn trạng thái, phân tích,
dựng bảng 67 dòng, chọn/bỏ tất cả, chọn cả trang, tìm kiếm, lọc cảnh báo (47 dòng), tạo PDF
từ cả hai đường.

Ngoài ra:
- Engine OCR **không hồi quy**: vẫn 5/192 ô sai (97.4%), CER 0.11%.
- **Thiếu ttkbootstrap app vẫn chạy** — `HAS_TB=False`, rơi về ttk thường, mọi widget vẫn dựng đủ.
- Nút *Kiểm tra cài đặt* nay báo cả ttkbootstrap và số mục trong danh sách chuẩn.

## Cần thêm khi phát cho người dùng

Hướng dẫn cài đặt phải đổi thành:

```
pip install pymupdf opencv-python numpy pytesseract ttkbootstrap
```

Đã sửa dòng này trong phần đầu file .py và trong hộp thoại báo thiếu thư viện.

## Câu hỏi chưa giải quyết

1. File nay **1667 dòng**. Quy tắc dự án bảo tách module, nhưng app phát cho người dùng dạng
   một file .py. Tôi vẫn giữ một file. Tách thành `che-dong-pdf/` nhiều file + một file chạy
   thì có phiền cho người dùng không?
2. Máy test là màn hình ảo 1080×2416 @240 DPI — ảnh chụp đã ép về tỷ lệ 96 DPI cho dễ nhìn.
   **Bạn chạy thử trên máy thật xem cỡ chữ có ổn không**, nếu lệch thì dùng `CHEDONG_UI_SCALE`.
3. Vẫn treo từ trước: URL Apps Script thật để test, ai chốt danh sách Nhóm hàng,
   dọn `%LOCALAPPDATA%\ocrb` (~2GB).
