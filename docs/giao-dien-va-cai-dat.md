# CK Hub — giao diện & cài đặt

**CK Hub** là ứng dụng chung của phòng Chiết khấu. Mỗi việc là một *công cụ* trong đó.
Hiện có một công cụ: **Che dòng PDF**.

## 1. Cách mở

Bấm đúp `app-tauri\CHAY-THU.bat`, hoặc chạy thẳng `ck-hub.exe`.
Kéo thả file PDF lên biểu tượng app cũng mở được ngay.

Cần **Tesseract OCR** (bản UB-Mannheim) có gói tiếng Việt. Chưa có thì chạy
`ONE-TIME-CAI-TIENG-VIET.bat` một lần. Bấm nút 🗒 ở thanh trái để xem còn thiếu gì.

## 2. Bố cục — ba cột

| Cột | Là gì |
|---|---|
| **Thanh biểu tượng** (ngoài cùng trái, hẹp) | Dấu `CK` ở trên, bên dưới là từng công cụ. Nút `+` mờ là chỗ dành cho công cụ sau này. Dưới cùng: kiểm tra cài đặt, đổi nền sáng/tối |
| **Cột công cụ** | Thuộc về công cụ đang mở. Với Che dòng PDF: nút Thêm file và danh sách tệp đang mở |
| **Vùng làm việc** | Bảng dòng / ảnh trang ở giữa, cột cài đặt bên phải, thanh nút ở dưới |

Thêm công cụ mới về sau chỉ cần thêm một mục vào mảng `TOOLS` trong `src/app.js` —
thanh biểu tượng, tên cột và tiêu đề cửa sổ tự đọc từ đó.

## 3. Công cụ Che dòng PDF

Hai cách nhìn, đổi bằng cặp nút **Bảng dòng** / **Ảnh trang**.

### Bảng dòng

**Dòng sẽ bị che thì chữ xám đi**, dòng giữ lại chữ đậm.

| Thành phần | Công dụng |
|---|---|
| Cột **Giữ dòng** | ✔ = giữ, để trống = che. Bấm để đổi |
| Dòng **TRANG n** | Chọn / bỏ chọn cả trang một lượt |
| Chip **Tất cả / Sẽ giữ / Sẽ che / Cần kiểm tra** | Lọc theo trạng thái. Nhập từ khóa xong app tự nhảy về *Sẽ giữ* để khỏi phải cuộn tìm |
| **Tìm nhanh** (góc phải trên) | Lọc theo tên hãng hoặc nhóm hàng |
| Cột **Ghi chú** | ✎ = app đã sửa theo danh sách chuẩn (kèm chữ OCR gốc), ⚠ = chưa có trong danh sách |

### Ảnh trang

Ảnh trang PDF **sau khi đã che thật** — đúng thứ sẽ nằm trong file xuất ra.

| Nút | Công dụng |
|---|---|
| `‹` `›` | Nhảy tới trang trước / sau (cuộn thẳng cũng được) |
| **Sau khi che** / **Bản gốc** | So hai bên với nhau |
| ✋ | Kéo trang bằng chuột. Bật sẵn; bấm để tắt |
| 🔍− `Vừa khung` 🔍+ | Phóng to / thu nhỏ. Bấm vào chữ ở giữa để về vừa khung. **Ctrl + lăn chuột** cũng được |

Mức phóng: 50% → 400%. Ảnh được dựng ở độ phân giải cao hơn cỡ hiển thị nên phóng
to vẫn đọc được chữ, không bị nhoè.

Các trang xếp dọc, **cuộn thẳng** từ trang đầu tới trang cuối, không phải bấm sang trang.
Số trang ở thanh trên tự đổi theo chỗ đang cuộn. App chỉ dựng ảnh cho trang sắp lọt vào
tầm nhìn: mở tab thấy trang đầu sau ~0,4 giây kể cả file 14 trang.

Phóng to xong thì **giữ chuột trái kéo** để di chuyển trang.

Tick / bỏ tick dòng nào thì ảnh tự vẽ lại theo.

---

## 4. Tạo hàng loạt

Dùng khi nhiều file cùng lọc theo **một bộ từ khóa**. Nút **Tạo hàng loạt** ở thanh dưới.

Trình tự: nhập từ khóa → chọn kiểu che → bấm **Tạo hàng loạt** → chọn thư mục lưu.
Mỗi file vào ra một file mới tên `<tên gốc>_da_che.pdf`. **File gốc không bị đụng tới**,
và nếu tên đích đã tồn tại thì app tự thêm `(2)`, `(3)` chứ không ghi đè.

Xong việc app hiện bảng tổng kết từng file:

```
• TP_da_che.pdf — giữ 9/66 dòng
• MWG_da_che.pdf — giữ 12/195 dòng
• Payoo_da_che.pdf — giữ 51/780 dòng  ⚠ 3 mục lạ: Hút bụi, Tivi LED, Máy lạn

Nên mở lại 1 file có dấu ⚠ hoặc giữ 0 dòng để soát bằng mắt trước khi gửi đi.
```

⚠ **Chế độ này KHÔNG có bước soát từng dòng.** Hai chỗ cần để ý:

- **Giữ 0 dòng** nghĩa là không dòng nào khớp từ khóa — thường là gõ sai từ khóa,
  hoặc file đó dùng cách viết tên hãng khác. Mở file đó ra xem lại.
- **Mục lạ** là chuỗi chưa có trong Danh sách chuẩn. Có thể bị lọc sai. Xem
  `danh-sach-chuan-google-sheet.md` mục 5.

Không nhập từ khóa nào thì app hỏi lại trước khi chạy: kết quả sẽ là mọi dòng đều bị che.

---

## 5. Con dấu và chữ ký được giữ như thế nào

Chỗ bị che thì xoá sạch, **trừ nét mực đỏ nằm trong vùng con dấu**. App nhận ra con dấu
bằng **kích thước cụm mực**, không phải bằng màu: đo trên chứng từ thật, dòng chữ đỏ và
đường kẻ đỏ chỉ cao 12–33px còn con dấu / chữ ký cao 113–448px.

Trước đây app giữ **mọi** pixel đỏ, nên viền màu của từng chữ trong bảng (máy scan làm nét
chữ đen hơi ngả đỏ) vẫn còn lại thành bóng chữ mờ khắp trang. Đo lại sau khi sửa: lượng mực
còn sót trong vùng bị che giảm từ 7.31% xuống 3.63% (phần còn lại là khung bảng, giữ có chủ
đích), số chuỗi OCR ngược đọc được giảm từ 254 xuống 54 — và 54 chuỗi đó đều là dòng tiêu đề
hoặc chữ in trên con dấu. Con dấu vẫn còn nguyên 100% trên mọi trang có dấu.

---

## 6. Nếu chữ trong app quá to hoặc quá nhỏ

Rất hiếm, xảy ra khi Windows báo sai DPI màn hình. Đặt biến môi trường trước khi chạy:

```
set CHEDONG_UI_SCALE=1.0
python "App_CheDong_PDF ver10.py"
```

`1.0` = cỡ chuẩn, `1.5` = to hơn 50%, `0.8` = nhỏ đi.

## 7. So với bản cũ

| | Trước | Sau |
|---|---|---|
| Danh sách file | Listbox chỉ có tên | Bảng: tên, số trang, trạng thái |
| Xem trước | Chuỗi checkbox, cột không thẳng hàng | Bảng có cột, gom theo trang, tìm kiếm, lọc, chọn hàng loạt |
| Thấy dòng nào bị che | Phải soi từng ô tích | Dòng bị che xám đi |
| Nút chính | Ngang hàng nút phụ | Nút *Tạo PDF* nổi bật, nằm ngoài cùng phải |
| Cảnh báo danh sách | Khối chữ tràn 3 dòng | Gọn ở thanh dưới + đánh dấu ⚠ từng dòng |
| Nền tối | Không có | Có, nhớ lựa chọn |
| Tiến trình | Chỉ có dòng chữ | Thanh chạy khi đang xử lý |

![Bản cũ](images/truoc-khi-sua-chinh.png)
