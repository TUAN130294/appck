# CK Hub — Bộ công cụ phòng Chiết khấu

Ứng dụng máy tính dùng chung của phòng Chiết khấu. Công cụ đầu tiên:
**Che dòng PDF** — che các dòng không cần thiết trên biên bản đối soát đã ký,
giữ nguyên con dấu, chữ ký và khung bảng.

Chạy hoàn toàn trên máy. **Không có nội dung nào trong PDF được gửi đi đâu.**
Thứ duy nhất đi ra mạng là một lệnh tải danh sách tên hãng từ Google Sheet, và
chỉ khi bạn tự cấu hình.

---

## Mục lục

- [Nguyên tắc chi phối toàn bộ](#nguyên-tắc-chi-phối-toàn-bộ)
- [Bài toán](#bài-toán)
- [Cài và chạy](#cài-và-chạy)
- [Tính năng](#tính-năng)
- [Luồng xử lý](#luồng-xử-lý)
- [Danh sách chuẩn từ Google Sheet](#danh-sách-chuẩn-từ-google-sheet)
- [Kiến trúc](#kiến-trúc)
- [Dựng bộ cài](#dựng-bộ-cài)
- [Kiểm tra trước khi phát hành](#kiểm-tra-trước-khi-phát-hành)
- [Số đo](#số-đo)
- [Giới hạn đã biết](#giới-hạn-đã-biết)
- [Thêm công cụ mới](#thêm-công-cụ-mới)

---

## Nguyên tắc chi phối toàn bộ

> **Dòng người dùng KHÔNG chọn thì không được đọc ra từ file xuất.**

Giữ nhầm một dòng là **lộ dữ liệu tài chính đã ký**. Che nhầm một dòng chỉ là
**phiền**. Hai việc đó không ngang nhau.

Mọi chỗ nghi ngờ đều phải nghiêng về che. Cụ thể trong mã:

| Tình huống | Cách xử |
|---|---|
| Không đọc được cấu trúc bảng của trang | Che trắng **cả trang** |
| Không nhận chắc dòng tổng | Che (không đoán) |
| Không nhận chắc dòng tiêu đề | Che (mất tiêu đề chỉ khó đọc) |
| Không có từ khóa nào | Giữ **0 dòng** |
| Giá trị giữ/che sai định dạng | Coi là che |
| OCR đọc ra tên không có trong danh sách chuẩn | Giữ nguyên chữ OCR + cảnh báo ⚠ |

Ai sửa `apply_mask`, `_mask_rows`, `stamp_zone`, `is_header`, `is_total`,
`match` hay `Catalog.lookup` — đọc mục [Kiểm tra trước khi phát
hành](#kiểm-tra-trước-khi-phát-hành) trước.

---

## Bài toán

Biên bản đối soát chiết khấu là **bản scan đã ký và đóng dấu**. Mỗi trang là một
bảng vài chục tới vài trăm dòng, mỗi dòng một hãng và một nhóm hàng kèm số tiền.

Khi gửi biên bản cho một đối tác, chỉ được để họ thấy **các dòng thuộc về họ**.
Các dòng còn lại phải che, nhưng **con dấu, chữ ký và khung bảng phải giữ nguyên**
— che mất là biên bản mất giá trị.

Vì là bản scan nên không có lớp chữ để xoá: phải OCR ra, xác định ranh giới từng
dòng từng cột, rồi tô đè lên ảnh.

Ba khó khăn thực tế:

1. **Trang scan bị cong.** Cùng một dòng nằm ở độ cao khác nhau giữa các cột,
   lệch tới **23px** trong khi một dòng chỉ cao **34px**. Che theo một lưới ngang
   chung sẽ để lọt mép chữ của dòng bên cạnh.
2. **OCR tiếng Việt sai dấu.** `Máy lanh` / `Máy lạnh`, `Casio` / `Caslo`. Mà từ
   khóa lại quyết định giữ hay che — đọc sai là che nhầm hoặc giữ nhầm.
3. **Con dấu chồng lên bảng.** Phải phân biệt được nét mực của con dấu với chữ in
   màu nằm trong ô cần che.

---

## Cài và chạy

### Người dùng cuối

Chạy bộ cài `CK Hub_1.0.0_x64-setup.exe` (~97MB, cài xong chiếm ~350MB).

**Không cần cài gì thêm** — Tesseract và gói OCR tiếng Việt đã nằm sẵn trong bộ
cài. Windows 10/11 64-bit.

### Người phát triển

```
app-tauri\CHAY-THU.bat
```

Cần: Node 18+, Rust stable (MSVC), Python 3.12, Tesseract có gói `vie`.
Thiếu gói tiếng Việt thì chạy `app-tauri\ONE-TIME-CAI-TIENG-VIET.bat` một lần.

Thư viện Python: `pymupdf opencv-python numpy pytesseract`.

### Mở nhanh

- Kéo thả file PDF lên biểu tượng app
- Dòng lệnh: `ck-hub.exe "duong\dan.pdf" --hang="Apple,LG" --nhom="Laptop"`

---

## Tính năng

### Chọn dòng cần giữ

Hai cách, dùng chung được:

- **Theo từ khóa** — gõ tên hãng và/hoặc nhóm hàng, cách nhau dấu phẩy, bấm
  *Áp dụng từ khóa*. Để trống ô Nhóm hàng = không lọc theo nhóm.
- **Tick tay** — bấm vào từng dòng, hoặc bấm tiêu đề `TRANG n` để chọn cả trang.
  Bàn phím: Tab để di chuyển, Space hoặc Enter để đổi.

Sửa ô từ khóa mà chưa bấm *Áp dụng* thì nút đổi thành **"Áp dụng từ khóa (chưa
áp dụng)"** và viền vàng. Bấm *Tạo PDF* lúc đó app sẽ hỏi lại — bảng đang hiện
vẫn theo bộ từ khóa cũ.

### Hai cách nhìn

| | |
|---|---|
| **Bảng dòng** | Danh sách chữ. Dòng sẽ bị che thì chữ xám đi, dòng giữ lại chữ đậm |
| **Ảnh trang** | Ảnh trang PDF **đã che thật** — đúng thứ sẽ nằm trong file xuất |

Chip lọc theo trạng thái: `Tất cả` · `Sẽ giữ` · `Sẽ che` · `Cần kiểm tra`.
Nhập từ khóa xong app tự nhảy về **Sẽ giữ** — không thì các dòng được giữ nằm
rải rác giữa hàng trăm dòng, phải cuộn đi tìm.

### Khung xem ảnh trang

- **Cuộn liên tục** qua tất cả các trang, không phải bấm sang trang. Số trang ở
  thanh trên tự đổi theo chỗ đang cuộn.
- **Phóng to 50%–400%**: nút `🔍−` `Vừa khung` `🔍+`, hoặc **Ctrl + lăn chuột**.
  Phóng to **bám điểm dưới con trỏ**, không nhảy về giữa.
- **Kéo trang bằng chuột** — nút ✋, bật sẵn.
- **Sau khi che ⇄ Bản gốc** để so.

Chỉ dựng ảnh cho trang sắp lọt vào tầm nhìn: mở tab thấy trang đầu sau **~0,4
giây** kể cả file 14 trang. Dựng sẵn cả file sẽ mất ~5 giây đứng im.

Tick/bỏ tick dòng nào thì ảnh tự vẽ lại theo.

### Kiểu che

| Kiểu | Cách làm | Ghi chú |
|---|---|---|
| **Che kín (trắng)** | Tô trắng | An toàn nhất |
| **Ô vuông mờ (pixel hóa)** | Hạ mẫu theo chiều cao dòng rồi phóng lại bằng nội suy gần nhất | Mỗi chữ chỉ còn một hai ô màu, không khôi phục được |

> Bản đầu dùng làm mờ Gaussian với kernel tính theo **bề rộng cột** — cột hẹp
> như *Số lượng* hầu như không mờ, số đọc được nguyên vẹn. Đó không phải che.

### Tạo hàng loạt

Nhiều file, **cùng một bộ từ khóa**. Mỗi file ra một PDF mới tên
`<tên gốc>_da_che.pdf` trong thư mục bạn chọn.

- **Không ghi đè** — tên trùng thì tự thêm `(2)`, `(3)`
- Xong hiện bảng tổng kết từng file: giữ mấy dòng, có mục lạ nào
- **Đánh dấu file cần mở lại soát tay** — giữ 0 dòng, hoặc có mục lạ
- Không nhập từ khóa thì hỏi lại trước khi chạy

Đo: 3 file / 21 trang / **18 giây**.

### Cảnh báo

| Dấu | Nghĩa | Cần làm gì |
|---|---|---|
| ✎ | App đã sửa theo danh sách chuẩn, kèm chữ OCR gốc | Liếc xem sửa có hợp lý không |
| ⚠ | Không khớp mục nào trong danh sách chuẩn | Hãng/nhóm mới → thêm vào Sheet |
| **Thiếu OCR tiếng Việt** | Máy chưa có `vie.traineddata` | Chạy `ONE-TIME-CAI-TIENG-VIET.bat` |

Thiếu gói tiếng Việt thì Tesseract lặng lẽ đọc bằng tiếng Anh, sai dấu rất
nhiều — mà từ khóa lại quyết định giữ hay che. App **chặn và hỏi lại** trước khi
tạo file hoặc chạy hàng loạt.

Trước khi tạo file, app hỏi lại nếu: chưa áp dụng từ khóa · giữ 0 dòng · giữ tất
cả · có mục lạ hoặc ô đã tự sửa.

---

## Luồng xử lý

```
PDF scan
   │ pymupdf, 300 DPI
   ▼
ảnh trang ──► dò lưới bảng (OpenCV)
   │              │ không đọc được cấu trúc
   │              └──────────────► che trắng cả trang
   ▼
xóa đường kẻ ──► dò ranh giới dòng RIÊNG TỪNG CỘT
   │
   ▼
OCR cột Hãng + cột Nhóm hàng (Tesseract)
   │
   ▼
đối chiếu danh sách chuẩn (sửa lỗi OCR)
   │
   ▼
đối chiếu từ khóa ──► cờ giữ/che từng dòng
   │
   ▼  người dùng xem lại, sửa tay
   ▼
tô che từng cột theo lưới dòng của chính cột đó
   │ chừa vùng con dấu
   ▼
PDF mới (ghi qua file tạm rồi đổi tên)
```

### 1. Dựng ảnh — `render_page`

`DPI = 300`. Dựng tuần tự vì đối tượng `Document` của pymupdf không an toàn khi
nhiều luồng cùng đọc. Phần OCR mới đem chạy song song
(`MAX_WORKERS = min(12, số nhân CPU)`).

Đo trên file Payoo 14 trang: **23,1s → 6,3s** (nhanh 3,7 lần). Tesseract và
OpenCV nhả GIL nên `ThreadPoolExecutor` cho song song thật, không cần đa tiến trình.

### 2. Dò lưới bảng — `detect_grid`, `line_masks`

Ngưỡng thích nghi rồi lọc theo hình thái để lấy mặt nạ đường kẻ ngang/dọc. Kernel
ngắn, nở ±2px để bắt cả đường kẻ nghiêng.

Bề dày đường kẻ tính bằng **diện tích / chiều dài**, *không* dùng chiều cao khung
bao — đường kẻ cong có khung bao rất cao, dùng chiều cao sẽ xoá nhầm đường kẻ thật.

Chọn hướng trang bằng cách **đếm đường kẻ** ở 3 hướng xoay, không OCR. Chỉ xoay
khi hướng xoay nhiều đường kẻ hơn *hẳn* hướng gốc.

### 3. Xóa đường kẻ trước khi OCR — `strip_lines`

Đường kẻ bảng lọt vào Tesseract làm chữ đọc ra sai be bét. Xoá chúng trước là
bước quyết định độ chính xác.

Sau khi xoá thì mở hình thái với kernel cao **3px**.

> **Không được cao hơn.** Kernel 5px nuốt mất khe sáng giữa dấu chấm và thân chữ
> `i`, biến mọi chữ i thành l: `Casio → Caslo`, `Huawei → Huawel`. Riêng chỗ này
> làm số ô sai giảm từ 15 xuống 5.

### 4. Ranh giới dòng theo từng cột — `row_offsets`

Trang cong nên "một dòng" không phải là dải ngang thẳng. Mỗi cột dò lưới dòng
riêng, bám theo lượng mực của chính cột đó.

### 5. OCR — `ocr_col`, `ocr_cell`

Cột Hãng dùng `vie+eng` (có cả tên Latin lẫn tiếng Việt), cột Nhóm hàng dùng
`vie`. Chế độ `--oem 1 --psm 6`. Không thụt lề trái vì chữ nằm sát đường kẻ,
thụt vào là mất ký tự đầu.

Dòng nào đọc sót thì OCR lại **từng ô** với `--psm 7`.

### 6. Đối chiếu danh sách chuẩn — `Catalog.lookup`, `apply_catalog`

So chuỗi OCR với danh sách tên chuẩn, lấy mục giống nhất. Chỉ sửa khi **cả ba**
điều kiện đúng:

| Điều kiện | Giá trị | Vì sao cần |
|---|---|---|
| Độ giống ≥ ngưỡng | `MAP_THR = 0.80` | Chặn chuỗi khác hẳn |
| Hơn ứng viên nhì | `MAP_MARGIN = 0.05` | `Dreame` và `Realme` giống nhau **0.833** — hai hãng có thật |
| Số ký tự phải sửa | `≤ 1 + độ_dài // 8` | Tỷ lệ giống không phân biệt được "OCR lệch 1 nét" với "mục mới chưa có trong danh sách" |

`MAP_EDIT_DIV` là **8**, không phải 6. Với 6, một tên 6 chữ được phép sửa 2 ký
tự: Sheet thiếu `Realme` thì OCR `Realme` bị nắn thành `Dreame`, lọc *Dreame* sẽ
**giữ nhầm** dòng Realme. Đo được: 8 chặn đúng ca đó mà vẫn sửa đúng cả 8 ca
lệch thật.

So khớp bằng **so sát từng ký tự**, không so qua chuỗi đã bỏ dấu.

> Bản trước so qua hàm bỏ dấu, nên `Máy lanh` và `Máy lạnh` thành một chuỗi và
> **không bao giờ được sửa** — đúng loại lỗi OCR tiếng Việt phổ biến nhất. Sửa
> xong: số ô được tự sửa từ 44 lên **100**.

Không thoả điều kiện → giữ nguyên chữ OCR, đánh dấu ⚠.

### 7. Đối chiếu từ khóa — `match`, `_hit`

Cột Hãng ngưỡng `0.80`, cột Nhóm hàng nới hơn `0.74` (OCR tiếng Việt hay sai).
Khớp cả chuỗi con lẫn khớp mờ, có xét cụm 2–3 từ.

Dự phòng chéo cột **chỉ khi ô của chính cột đó trống** (OCR tách lệch).

> Bản trước cột Nhóm không có điều kiện này, nên từ khóa Nhóm = `Apple` khớp
> luôn với cột Hãng và **giữ nhầm** dòng `Apple | Laptop`.

Không có từ khóa nào ở **cả hai ô** → trả về "không giữ".

### 8. Nhận dòng tiêu đề và dòng tổng — `is_header`, `is_total`

Cả hai **so nguyên chuỗi**, không dò chuỗi con.

> Luật cũ dò chuỗi con: một dòng dữ liệu thật `Sunhouse | Nhóm hàng gia dụng` bị
> coi là tiêu đề, `Tổng Công ty May 10` bị coi là dòng tổng — mà tiêu đề và dòng
> tổng đều **được tự động giữ**. Tức là để lộ đúng dòng phải che.

Dòng tổng chỉ được giữ khi **đọc được chữ tổng**. Không đoán bằng "dòng cuối còn
mực" — đoán sai là hở một dòng dữ liệu thật, mà mỗi cột đoán riêng nên có thể hở
các dòng khác nhau ở các cột khác nhau.

### 9. Tô che — `apply_mask`, `_mask_rows`

Che **riêng từng cột**, theo lưới dòng của chính cột đó. Che theo lưới chung là
để lọt mép trên/dưới chữ của dòng bên cạnh — đúng thứ app này phải giấu.

### 10. Giữ con dấu — `stamp_zone`, `_red_ink`

Nhận con dấu bằng **kích thước cụm mực liền nhau**, không phải bằng màu.

Đo trên chứng từ thật:

| | Chiều cao |
|---|---|
| Dòng chữ đỏ, đường kẻ đỏ | 12–33 px |
| Con dấu, chữ ký | 113–448 px |

Cụm phải **vừa cao vừa rộng** hơn 2,5 dải dòng mới được làm mốc. Con dấu in lem
vỡ thành nhiều mảnh trải khắp ~400px nên phải **nới dần**: mảnh nào chạm vùng
đang có thì kéo vùng rộng ra theo, lặp tới khi không lớn thêm.

Kèm bộ lọc "dòng chữ" (thấp mà dài) để một dòng chữ đỏ cạnh con dấu không nối
tiếp sang dòng kế rồi ăn lan hết trang.

Vùng dấu được **giao với mặt nạ mực đỏ**, không lấy nguyên vùng — vùng được tô
đặc để giữ chữ trong lòng dấu, lấy cả vùng thì chữ **đen** nằm dưới con dấu cũng
thoát.

> Bản đầu giữ **mọi** pixel đỏ. Máy scan làm viền chữ đen hơi ngả đỏ, nên sau khi
> che vẫn còn **bóng chữ mờ khắp bảng**. Sửa xong: mực còn sót trong vùng bị che
> giảm từ 7,31% xuống 3,63% (phần còn lại là khung bảng, giữ có chủ đích), số
> chuỗi OCR ngược đọc được giảm từ 254 xuống 54 — và 54 chuỗi đó đều là dòng
> tiêu đề hoặc chữ in trên con dấu.

### 11. Trang không đọc được cấu trúc — `blank_neutral`

Che trắng **cả trang**, chỉ chừa mực đỏ nằm trong vùng đã xác nhận là con dấu.

> Bản trước chỉ xoá mực xám-đen ít bão hoà, nên chữ **in màu** và chữ xám nhạt
> vẫn còn đọc được — trong khi giao diện lại nói "đã che an toàn toàn bộ chữ".

### 12. Ghi file — `generate_pdf`

Ghi ra file tạm rồi `os.replace` — mất điện hay lỗi giữa chừng thì không để lại
file PDF hỏng nửa vời mang tên file thật.

---

## Danh sách chuẩn từ Google Sheet

Duy trì một Sheet chứa tên hãng và tên nhóm hàng chuẩn. App tải về và dùng để
sửa lỗi OCR. **Thêm hãng mới chỉ cần gõ vào Sheet, không phải phát hành lại app.**

Trong app: cột phải → **Hướng dẫn** → 4 bước, có nút **Chép mã script**.

Tóm tắt: tạo Sheet trống → *Tiện ích mở rộng → Apps Script* → dán mã trong
[`docs/apps-script-danh-sach-chuan.gs`](docs/apps-script-danh-sach-chuan.gs) →
chạy hàm **`taoMau`** (Sheet tự có 3 tab đã điền sẵn 114 hãng, 66 nhóm) →
*Triển khai → Ứng dụng web*, quyền **Bất kỳ ai** → dán URL vào app.

Chi tiết: [`docs/danh-sach-chuan-google-sheet.md`](docs/danh-sach-chuan-google-sheet.md).

### Về khoản cấp quyền

**Không** cần tạo dự án Google Cloud, **không** bật API, **không** tải tệp khoá
hay token. Chỉ có **một** lần bấm *Cho phép* — Google hỏi script có được đọc
Sheet của chính bạn không. Script chạy với tư cách chủ Sheet nên đã có sẵn quyền.

App gọi URL bằng một lệnh tải trần, không mang theo tài khoản nào:

```python
req = urllib.request.Request(url, headers={"User-Agent": "CheDongPDF"})
```

Đổi lại, bản triển khai **bắt buộc** để "Bất kỳ ai" — ai có URL cũng đọc được
danh sách. Nên Sheet **chỉ chứa tên hãng và tên nhóm hàng**, đừng để số liệu vào.

### Lưu và cập nhật

URL dán **một lần cho mỗi máy**, nhớ ở `~/.ck_hub/cau-hinh.json`. Danh sách lưu
ở `~/.ck_hub/danh-sach-chuan.json` — mất mạng vẫn chạy được.

Mỗi lần mở app tự tải lại và báo có gì mới:

| Tình huống | App báo |
|---|---|
| Lần đầu | *Đã tải 114 hãng, 66 nhóm. Đã lưu về máy.* |
| Không đổi | *Không có thay đổi so với bản trên máy.* |
| Thêm mục | *Mới thêm 3: Sanaky Plus, Toshiba Life, Xiaomi Pro.* |
| Bỏ mục | *Đã bỏ 2: MVW, Robot.* |

Bản lưu ghi kèm URL nguồn: bản lưu của URL khác **không** được dùng thay. Không
có điều đó thì đổi Sheet mà mạng hỏng là app lặng lẽ dùng danh sách của Sheet cũ
và ánh xạ sai tên.

### Khi hỏng, app nói rõ phải sửa gì

| Làm sai | App báo |
|---|---|
| Dán URL của Sheet | *Đây là URL của Sheet, không phải của Apps Script...* |
| Dùng URL `/dev` | *URL `/dev` là bản thử, luôn đòi đăng nhập. Dùng `/exec`* |
| Thiếu đuôi `/exec` | *URL phải kết thúc bằng /exec* |
| Quyền không phải "Bất kỳ ai" | *Google trả về trang đăng nhập. Vào Triển khai → đặt = Bất kỳ ai* |
| Sheet còn trống | *Script chạy được nhưng danh sách rỗng — kiểm tra 3 tab...* |

---

## Kiến trúc

```
┌─────────────────────────────────────────┐
│  Giao diện — HTML/CSS/JS trong WebView2 │
│  src/app.js, index.html, layout.css     │
└───────────────┬─────────────────────────┘
                │ window.__TAURI__.invoke
┌───────────────▼─────────────────────────┐
│  Vỏ Tauri (Rust) — src-tauri/src/main.rs│
│  bật lõi, chuyển JSON, bắn tiến độ      │
└───────────────┬─────────────────────────┘
                │ JSON từng dòng qua stdio
┌───────────────▼─────────────────────────┐
│  Lõi xử lý (Python)                     │
│  che_dong_sidecar.py  ← máy chủ lệnh    │
│  che_dong_engine.py   ← ảnh, OCR, che   │
└─────────────────────────────────────────┘
```

Rust chỉ làm ba việc: bật tiến trình Python, chuyển lệnh JSON qua lại, bắn sự
kiện tiến độ lên giao diện.

**Vì sao phần OCR vẫn là Python:** đo được **88% thời gian nằm trong Tesseract**
(tiến trình riêng) và **12% trong OpenCV**. Rust gọi cùng thư viện đó với cùng
tốc độ — viết lại không nhanh hơn.

### Giao thức

Mỗi dòng một đối tượng JSON. Lệnh mang `id`, kết quả trả về cùng `id`.

| Lệnh | Việc |
|---|---|
| `env` | Kiểm tra Tesseract, gói ngôn ngữ, URL đã lưu |
| `catalog` | Tải danh sách chuẩn từ Sheet |
| `analyze` | OCR một file, trả từng dòng kèm cờ giữ/che ban đầu |
| `render` | Ảnh một trang sau khi che, để xem trước |
| `generate` | Tạo PDF đã che |
| `batch` | Che nhiều file bằng cùng bộ từ khóa |
| `forget` | Bỏ kết quả đã phân tích khỏi bộ nhớ |

Giá trị giữ/che **chỉ nhận đúng boolean JSON `true`**. `bool("false")` trong
Python là `True` — dữ liệu hỏng mà hỏng theo hướng **làm lộ**. Mục sai định dạng
bị bỏ, tức là che.

Sidecar chết giữa chừng (hết bộ nhớ) thì Rust **báo lỗi ngay** cho mọi lệnh đang
chờ, không để giao diện đứng im tới lúc hết hạn 30 phút.

### Quyền của app

```json
["core:default", "core:event:default", "dialog:allow-open", "dialog:allow-save"]
```

Chỉ mở/lưu file qua hộp thoại hệ thống. **Không có quyền mạng, không đọc file
tùy tiện.** CSP chỉ cho nạp tài nguyên từ chính app.

Bản phát hành **bắt buộc** dùng lõi đóng gói kèm. Rơi về chạy `.py` bằng Python
của máy là tìm qua `PATH` và tìm script theo thư mục làm việc — trên máy người
dùng thì hoặc không chạy được, hoặc chạy nhầm thứ người khác đặt sẵn.

### Bố cục mã nguồn

| Đường dẫn | Việc |
|---|---|
| `app-tauri/engine/che_dong_engine.py` | Ảnh, lưới bảng, OCR, **che dòng**, danh sách chuẩn (49 hàm) |
| `app-tauri/engine/che_dong_sidecar.py` | Máy chủ JSON qua stdio |
| `app-tauri/src/app.js` | Toàn bộ logic giao diện |
| `app-tauri/src/index.html` | Khung giao diện |
| `app-tauri/src/layout.css` | Bố cục — **cố ý để ngoài Tailwind** |
| `app-tauri/src/apps-script.js` | Mã Apps Script nhúng sẵn (**sinh tự động** từ `docs/*.gs`) |
| `app-tauri/src-tauri/src/main.rs` | Vỏ Tauri |
| `docs/*.md`, `docs/*.gs` | Hướng dẫn dùng, mã Google Apps Script |

> `layout.css` để ngoài Tailwind vì bộ rút gọn của Tailwind từng **nuốt mất**
> thuộc tính: `#work` mất `grid-template-columns`, `html/body` mất `height`.
> Tệp riêng nạp sau `styles.css` thì không ai đụng vào.

---

## Dựng bộ cài

```bat
cd app-tauri
npx tailwindcss -i src/input.css -o src/styles.css --minify

REM Đóng gói lõi Python (đường dẫn ngắn để tránh giới hạn 260 ký tự của Windows)
python -m PyInstaller --noconfirm --onedir --console --name sc ^
  --exclude-module tkinter --exclude-module matplotlib --exclude-module scipy ^
  --exclude-module pandas --exclude-module IPython --exclude-module PyQt5 ^
  --exclude-module PySide6 --exclude-module pytest --exclude-module setuptools ^
  --distpath %TEMP%\pk\d --workpath %TEMP%\pk\b --specpath %TEMP%\pk ^
  engine\che_dong_sidecar.py

REM Bỏ thư viện không dùng: -34MB
del %TEMP%\pk\d\sc\_internal\cv2\opencv_videoio_ffmpeg*.dll
rmdir /s /q %TEMP%\pk\d\sc\_internal\lxml
```

Dựng thư mục tài nguyên `app-tauri\dist-res\`:

| Đích | Nguồn |
|---|---|
| `dist-res\engine\` | toàn bộ `%TEMP%\pk\d\sc\`, đổi `sc.exe` → `che_dong_sidecar.exe` |
| `dist-res\tesseract\` | `tesseract.exe` + toàn bộ `*.dll` của Tesseract |
| `dist-res\tesseract\tessdata\` | `vie.traineddata`, `eng.traineddata` |

```bat
npx tauri build
```

Bộ cài ở `src-tauri\target\release\bundle\nsis\`.

### Kích thước

| | Trên ổ | Trong bộ cài |
|---|---|---|
| Lõi Python (OpenCV + MuPDF + numpy) | 173 MB | 51 MB |
| Tesseract + `vie` + `eng` | 172 MB | 42 MB |
| Vỏ Tauri | 6 MB | ~2 MB |
| **Tổng** | **350 MB** | **97 MB** |

Ba file nặng nhất: `libtesseract-5.dll` 97MB, `cv2.pyd` 74MB, `mupdfcpp64.dll` 25MB.

### Nếu sửa file `.gs`

`src/apps-script.js` **sinh tự động** từ `docs/apps-script-danh-sach-chuan.gs`.
Sửa file `.gs` xong phải sinh lại, không thì nút *Chép mã script* trong app vẫn
chép bản cũ:

```bat
python -c "import io,json; gs=io.open('docs/apps-script-danh-sach-chuan.gs',encoding='utf-8').read(); io.open('app-tauri/src/apps-script.js','w',encoding='utf-8').write('window.APPS_SCRIPT = '+json.dumps(gs,ensure_ascii=False)+';')"
```

---

## Kiểm tra trước khi phát hành

Sửa bất cứ thứ gì trong `apply_mask`, `_mask_rows`, `stamp_zone`, `is_header`,
`is_total`, `match` hay `Catalog.lookup` thì **phải chạy lại cả bốn**:

**1. OCR ngược file đã che.** Dựng lại ảnh từ PDF xuất ra, OCR lần nữa, đối chiếu
**theo nội dung** chứ không theo chỉ số dòng — file đã che khi OCR lại cho lưới
dòng khác hẳn. Không được đọc ra dòng nào ngoài các dòng đã chọn.

**2. Mực con dấu.** Đo lượng mực thuộc cụm **có dáng con dấu**
(`min(rộng, cao) ≥ 80px`) bị mất đi. Phải bằng **0**.

**3. Chạy hàng loạt không nhập từ khóa.** Phải giữ **0 dòng**.

**4. Độ chính xác OCR.** Đối chiếu với bộ ô đã soát tay.

### Hai cái bẫy đã mắc

**Đo trong vùng mình tự nhận là đúng.** Từng đo "mộc còn lại" *chỉ trong vùng mà
chính mình nhận là mộc* — luôn ra 100%, kể cả khi nửa con dấu nằm ngoài vùng đó
bị xoá sạch. Phải đo trên **toàn trang**.

**Đo cái mình đặt vào thay vì cái vẽ ra.** Từng đọc `el.style.width` để xác nhận
phóng to hoạt động — con số *đặt vào*, không phải con số trình duyệt *vẽ ra*.
Tailwind có luật `img { max-width: 100% }` kẹp ảnh lại, nên thấy 1881px trong khi
thực tế vẽ 1294px. Phải đọc `getBoundingClientRect()`.

---

## Số đo

3 file mẫu, 21 trang, 2130 ô có chữ. 192 ô soát tay.

| Phép đo | Kết quả |
|---|---|
| Ô OCR đúng | **97,4%** (5 sai / 192), CER 0,11% |
| Sau khi đối chiếu danh sách chuẩn | **100%** |
| Ô được tự sửa | 100 |
| Rò rỉ khi OCR ngược | **0** |
| Mực con dấu bị mất | **0 px** |
| Mực còn sót trong vùng bị che | 3,6% (là khung bảng, giữ có chủ đích) |
| OCR song song | 23,1s → 6,3s (3,7×) |
| Chạy hàng loạt | 3 file / 21 trang / 18s |
| Dựng ảnh xem trước | ~0,2–0,5s mỗi trang |

So sánh engine OCR trên cùng ảnh đã xử lý: Tesseract 5 lỗi, VietOCR seq2seq 10,
VietOCR transformer 25, PaddleOCR 51 (PaddleOCR bỏ dấu tiếng Việt).

---

## Giới hạn đã biết

Từ đợt audit trước phát hành. Đã sửa 11 vấn đề; ba cái dưới đây **cố ý chưa
đụng** vì rủi ro sửa lớn hơn rủi ro để nguyên:

**Xác thực lưới bảng còn lỏng.** Chỉ cần dò được hai đường ngang là trang được
coi là đọc được. Mất mép ngoài hoặc một phần lưới thì phần nằm ngoài không được
che. Siết chặt thì nhiều trang đang chạy tốt sẽ bị coi là "không đọc được" rồi
che sạch — cần bộ mẫu lớn hơn 3 file mới dám sửa.

**Chạy hàng loạt báo bất thường sau khi đã ghi file.** Nên tách thành chạy thử
rồi mới ghi.

**Bộ nhớ.** Engine giữ toàn bộ ảnh 300 DPI của cả file; chạy hàng loạt giữ mọi
tài liệu trong bộ nhớ. File rất lớn có thể hết bộ nhớ — giờ báo lỗi ngay thay vì
treo, nhưng chưa có giới hạn số trang.

**Bố cục ở mức phóng chữ lớn.** Ba cột cố định 56px + 240px + 320px, chưa co lại
thành ngăn kéo ở cửa sổ hẹp. Cửa sổ tối thiểu 1000×560.

---

## Thêm công cụ mới

Danh mục nằm ở mảng `TOOLS` trong `app-tauri/src/app.js`:

```js
const TOOLS = [
  { id: "che-dong", name: "Che dòng PDF", sub: "Biên bản đã ký",
    icon: "shield_lock", pane: "colmain" },
];
```

Thanh biểu tượng, tên cột và tiêu đề cửa sổ đọc từ đây.

**Nhưng `TOOLS` chưa phải chỗ nối đủ để thêm công cụ thứ hai.** Thuộc tính `pane`
chưa được dùng; `openTool` mới đổi nhãn và trạng thái nút. Toàn bộ state, id DOM
và event handler vẫn gắn cứng với Che dòng PDF — thêm một mục vào `TOOLS` sẽ vẫn
mở cùng một giao diện.

Muốn thêm công cụ thật thì phải tách trước: mỗi công cụ một khối giao diện riêng
có `mount`/`unmount`, state riêng, và router thật sự bật/tắt đúng khối.

---

## Dữ liệu thật không nằm trong repo

`input/`, `output/` và `docs/images/` bị loại khỏi git — đó là biên bản đối soát
đã ký, có số tiền, con dấu và chữ ký thật. Muốn chạy thử thì tự bỏ file PDF của
mình vào `input/`.

Cũng không đưa lên: bản thử nghiệm đầu bằng tkinter (`App_CheDong_PDF ver*.py`)
và nhật ký làm việc (`plans/`). Bản tkinter đã bị bản Tauri thay hoàn toàn, mà
giữ hai bản của cùng đoạn mã che dòng thì mỗi lần sửa lỗi bảo mật phải vá cả
hai — sớm muộn cũng lệch nhau. Phần cần nhớ trong nhật ký đã gộp vào README này.
