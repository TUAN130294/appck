# Codex review + sửa lỗi bảo mật + chuyển UI sang Tauri

Ngày: 2026-08-21 | Codex CLI 0.144.4, effort high, 704s, 12 phát hiện

## 1. Codex tìm ra một rò rỉ THẬT mà test của tôi bỏ sót

**ISSUE-1 (critical).** Nhánh dự phòng giữ dòng Grand Total hở "1.5 dòng tính từ đáy mực".
Trên `Payoo.HPL.SMN.MWG.pdf` **trang 6**, ẩn hết mọi dòng mà file ra vẫn đọc được:

```
Hoàn tiền | 132 | (16,930,268) | (66,317,325) | (83,247,593) | SMARTPAY(SMARTNET)
```

Test rò rỉ của tôi trước đó trả "0 rò rỉ" vì hai lý do:
1. Chỉ thử TP/MWG với từ khóa `Apple, LG` — **không thử trường hợp ẩn hết**.
2. Chỉ đọc lại cột Hãng/Nhóm, **không đọc cột tiền** — mà tiền mới là thứ lộ.

Đã tự xác minh lại bằng ảnh render trước/sau trước khi sửa.

**Sửa:** chỉ hở ĐÚNG MỘT dải dòng. Thêm `_last_inked_row()` dò dòng cuối còn mực theo
đúng lưới dòng của cột, thay cho phép đo hình học "1.5 dòng".

| | Trước | Sau |
|---|---|---|
| Payoo p6, ẩn hết | dòng 55 hở 45%, dòng 56 hở 100% | **chỉ dòng 56 (Grand Total)** |

## 2. Các lỗi bảo mật khác — đã sửa và tự kiểm chứng

**ISSUE-3 (critical) — "Làm mờ" không phải là che.** Kernel Gaussian tính theo **bề rộng cột**,
nên cột hẹp gần như không mờ. Ảnh chụp cho thấy đọc được nguyên văn `Máy giặt (IMEI)`,
`Đồng hồ Nam Dây kim loại`, và **cột Số lượng sắc nét hoàn toàn**.
→ Đổi sang **pixel hóa theo chiều cao dòng** (`blk = row_h // 2`), không khôi phục được.

**ISSUE-5 (high) — từ khóa Nhóm khớp nhầm cột Hãng.** `match("Apple","Laptop",[],["Apple"])`
trả `True` → giữ nhầm dòng đáng lẽ phải che. Dự phòng chéo cột giờ chỉ chạy khi ô của
chính cột đó TRỐNG (cột Hãng vốn đã có điều kiện này, cột Nhóm thì thiếu).

**ISSUE-6/7 (high) — danh sách chuẩn.**
- Mỗi lần phân tích chốt **một bản** danh sách (`analyze_file(catalog=...)`, `cat_rev` gắn vào từng trang);
  trước đây bấm "Tải danh sách" giữa chừng làm các trang trong cùng file dùng hai danh sách khác nhau.
- Cache nay lưu kèm **URL nguồn**. Đổi Sheet mà mạng hỏng thì **không** lặng lẽ dùng cache của Sheet cũ.

**ISSUE-2/8 — đường tạo nhanh.** Ô từ khóa trống = giữ hết → nay hỏi lại rõ ràng.
Có dòng ✎/⚠ mà chưa xem → nay cảnh báo trước khi xuất.

**ISSUE-9/10/11 — luồng và ghi file.** Luồng nền không đụng widget nữa (hàng đợi + vòng bơm
trên luồng chính). PDF ghi ra file tạm rồi `os.replace` — tắt app giữa chừng không để lại file cụt.

## 3. Kết quả kiểm chứng sau khi sửa

| Kiểm tra | Kết quả |
|---|---|
| Độ chính xác OCR (192 ô có đáp án tay) | **5/192 sai — 97.4%**, CER 0.11% (không đổi) |
| Đọc ngược file đã che (TP + MWG) | **0 rò rỉ** / 37 chuỗi đọc được |
| Payoo p6 ẩn hết | chỉ dòng Grand Total hở, đúng thiết kế |
| Blur sau khi sửa | không đọc được gì, kể cả cột số |

## 4. Chạy song song — 3.7×

Đo trước khi làm: **88.5% thời gian nằm trong Tesseract** (tiến trình riêng), 11.8% OpenCV,
6.3% MuPDF, **~0% Python thuần**. Cả Tesseract lẫn OpenCV đều nhả GIL ⇒ dùng **luồng** là đủ,
không cần tiến trình (tránh hẳn rắc rối pickling/đóng gói trên Windows).

| File | Tuần tự | Song song (12 luồng) | |
|---|---|---|---|
| Payoo (14 trang) | 23.1s | **6.3s** | 3.7× |
| MWG (5 trang) | 6.8s | **2.4s** | 2.9× |
| TP (2 trang) | 2.9s | **2.0s** | 1.5× |

Kết quả trùng khớp 100% với bản tuần tự trên cả 3 file.

## 5. Vì sao KHÔNG viết lại engine bằng Rust/Go

Chính hồ sơ thời gian ở trên trả lời: Python chỉ là lớp keo, tốn ~0 giây. Rust/Go sẽ gọi
đúng Tesseract và OpenCV đó với cùng tốc độ. Viết lại nghĩa là dựng lại binding
pymupdf/OpenCV/Tesseract (opencv-rust trên Windows rất khổ) và **vứt toàn bộ phần đã kiểm chứng**.

→ **Tauri chỉ thay lớp UI**; lõi Python chạy như tiến trình phụ.

## 6. Kiến trúc mới

```
app-tauri/
├── engine/
│   ├── che_dong_engine.py     999 dòng — lõi xử lý, KHÔNG cần tkinter
│   └── che_dong_sidecar.py    tiến trình phụ, giao thức dòng-một-JSON qua stdio
├── src/                        giao diện: index.html + app.js + Tailwind dựng sẵn
│   └── fonts/                  Material Symbols để trong máy (Tauri chặn CDN)
└── src-tauri/                  vỏ Rust: bật tiến trình phụ, chuyển JSON, bắn tiến độ
```

Không mở cổng mạng — nói chuyện qua stdin/stdout, dữ liệu PDF không rời khỏi máy.
Quyền Tauri giới hạn ở `dialog:allow-open` và `dialog:allow-save`.

## Câu hỏi chưa giải quyết

1. **ISSUE-4 (high) chưa sửa**: luật giữ mực đỏ `is_red` giữ theo MÀU chứ không theo
   "có phải con dấu không", nên chữ màu trong ô bị che vẫn sót (đo được 0.8–1.8% pixel).
   Sửa đúng cần lọc theo thành phần liên thông cỡ con dấu. Có làm không?
2. **ISSUE-12 (bố cục co giãn)** đã làm trong bản ttkbootstrap; bản Tauri thì CSS lo.
3. Bản ttkbootstrap (`App_CheDong_PDF ver10.py`) giữ lại hay bỏ khi Tauri xong?
4. Đóng gói: cần PyInstaller gói engine thành .exe (~150MB cài đặt). Làm luôn không?
5. Vẫn treo: URL Apps Script thật để test, ai chốt danh sách Nhóm hàng.
