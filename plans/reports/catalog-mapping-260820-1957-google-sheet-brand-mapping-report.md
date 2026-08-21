# Đối chiếu danh sách chuẩn từ Google Sheet — đã làm xong

Ngày: 2026-08-20 | File: `App_CheDong_PDF ver10.py` | Hướng dẫn: `docs/danh-sach-chuan-google-sheet.md`

## Kết quả

| | Ô sai /192 | Đúng % |
|---|---|---|
| Chỉ OCR | 5 | 97.4% |
| **OCR + danh sách chuẩn** | **0** | **100.0%** |

Toàn bộ 21 trang: sửa 50 ô (27 kiểu chuỗi), soát tay **không có ca nào sửa sai**.

## Đã thêm gì

| Thành phần | Vai trò |
|---|---|
| `class Catalog` | Giữ danh sách Hãng / Nhóm / BoQua, hàm `lookup()` tìm mục giống nhất |
| `fetch_catalog()` / `load_catalog()` | Tải từ Apps Script Web App, tự lưu bản sao, mất mạng thì dùng bản lưu |
| `apply_catalog()` | Đối chiếu từng dòng sau OCR, ghi vết `_raw` / `_fixed` / `_unknown` |
| `catalog_warnings()` | **Hàm bạn yêu cầu** — gom các chuỗi không khớp danh sách |
| `load_config()` / `save_config()` | Nhớ URL ở `%USERPROFILE%\.che_dong_pdf\cau-hinh.json` |
| Giao diện | Ô nhập URL + nút 🔄 Tải danh sách + dòng trạng thái |
| Màn Xem trước | ✎ dòng đã sửa (kèm chữ OCR gốc), ⚠ dòng chưa có trong danh sách, dòng tổng kết ở đầu |

Chưa cấu hình Sheet thì app chạy y như cũ — bước đối chiếu bị bỏ qua, không lỗi.

## Luật quyết định có sửa hay không

Sửa khi **cả ba** đúng (khớp 100% thì lấy luôn):

| Điều kiện | Giá trị | Lý do — đo trên dữ liệu thật |
|---|---|---|
| Độ giống | `≥ 0.80` | Chặn chuỗi khác hẳn |
| Hơn ứng viên nhì | `≥ 0.05` | **`Dreame` vs `Realme` giống nhau 0.833** — hai hãng có thật, đều bán ở MWG. Chỉ dùng ngưỡng sẽ snap nhầm |
| Số ký tự phải sửa | `≤ 1 + độ_dài // 6` | **`Bếp điện đôi` vs `Bếp điện âm` giống nhau 0.783** nhưng là hai nhóm khác nhau |

Trong 107 hãng thật chỉ có **3 cặp** giống nhau ≥0.70: `Dreame↔Realme` (0.833),
`DAIKIOSAN↔Daikin` (0.800), `TECNO↔Tineco` (0.727). Luật "hơn ứng viên nhì" xử được cả ba.

## Điều kiện thứ ba là bắt buộc — đo cụ thể

Ban đầu tôi chỉ dùng ngưỡng + khoảng cách. Chạy thật thì phát hiện **3 ca sửa SAI**:

| Sửa sai | Vì sao |
|---|---|
| `Bếp điện đôi` → `Bếp điện âm` (×7) | "Bếp điện đôi" là nhóm CÓ THẬT, danh sách test của tôi thiếu |
| `Máy nước nóng lạnh` → `Máy nước nóng` (×5) | Cũng là nhóm khác |
| `Máy nước nóng tạnh` → `Máy nước nóng` (×2) | Đúng ra là "Máy nước nóng lạnh" |

Thêm giới hạn số ký tự sửa, đo trên 26 ca (18 ca nên sửa, 8 ca không nên):

| Luật | Sửa đúng | Bỏ sót | **Sửa SAI** |
|---|---|---|---|
| Chỉ ngưỡng 0.75 | 18/18 | 0 | **5** |
| Chỉ ngưỡng 0.80 | 18/18 | 0 | **3** |
| **0.80 + giới hạn 1+dài//6** | **18/18** | **0** | **1** |

Ca sửa sai còn lại: `Đồng hồ Nữ Dây khác` → `Đồng hồ Nam Dây khác` — lệch 2 ký tự trên 20,
**không thuật toán chuỗi nào phân biệt được với lỗi OCR**.

## ⚠ Rủi ro còn lại mà bạn phải biết

**Danh sách thiếu mục nào thì app sửa SAI mục đó trong im lặng, không cảnh báo.**

Với app che dữ liệu, hậu quả cụ thể: `Bếp điện đôi` bị đổi thành `Bếp điện âm` → người lọc
từ khoá "Bếp điện âm" sẽ **giữ nhầm** dòng đó → **lộ dữ liệu đáng lẽ phải che**.

Phòng bằng 2 lớp:
1. Giữ Sheet đầy đủ (dùng dấu ⚠ trong Xem trước để bổ sung dần).
2. Dấu ✎ hiện mọi thay đổi kèm chữ OCR gốc — bạn nhìn thấy app đã tự đổi gì.

## Đã kiểm chứng

- Đường mạng: server giả lập Apps Script → tải → lưu bản sao → ngắt mạng dùng bản lưu →
  không URL không cache vẫn chạy → lưu/đọc cấu hình. Tất cả OK.
- `Dreame` không bị snap sang `Realme`; `Hoa Phat` (thiếu dấu) → `Hòa Phát` khớp 100%.
- 21 trang: số dòng, ô trống không đổi so với trước khi thêm tính năng.
- Tạo PDF cho cả 3 file: 0 trang lỗi.
- Không cấu hình Sheet: 5/192 ô sai (đúng như trước), app không lỗi.
- GUI khởi tạo OK.

## Câu hỏi chưa giải quyết

1. **Cần URL Apps Script của bạn để test thật.** Tôi mới test bằng server giả lập.
2. File `ver10.py` nay 1282 dòng. Theo quy tắc dự án thì nên tách module, nhưng app đang được
   phát cho người dùng cuối dưới dạng **một file .py duy nhất** — tách ra thì phải gửi kèm
   nhiều file. Tôi giữ một file, có tách mục rõ ràng bằng comment. Bạn muốn tách thật không?
3. Ai soạn danh sách Nhóm hàng? Tôi đếm được ~84 chuỗi nhóm khác nhau trong 3 file mẫu,
   nhưng cần người rành nghiệp vụ chốt danh sách chuẩn (phân biệt "Bếp điện đôi" / "Bếp điện âm",
   "Máy nước nóng" / "Máy nước nóng lạnh"...).
4. 3 việc treo từ trước: đồng bộ ver9/ver5, vết lấm tấm vùng che, dọn `%LOCALAPPDATA%\ocrb` (~2GB).
