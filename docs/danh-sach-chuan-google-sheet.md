# Danh sách chuẩn trên Google Sheet — hướng dẫn

App đối chiếu chữ OCR đọc được với danh sách chuẩn trên Google Sheet để tự sửa lỗi đọc lệch
(`Caslo` → `Casio`). Thêm hãng mới chỉ cần gõ vào Sheet, **không phải phát hành lại app**.

App chỉ TẢI danh sách về. Không có dữ liệu nào trong PDF được gửi đi.

---

## 1. Tạo Sheet — 4 bước, không phải gõ tay

**Bước 1.** Tạo một Google Sheet trống (sheet.new).

**Bước 2.** Vào **Tiện ích mở rộng → Apps Script**, xoá hết code mẫu, dán toàn bộ nội dung
file [`apps-script-danh-sach-chuan.gs`](apps-script-danh-sach-chuan.gs) rồi bấm 💾 lưu.

**Bước 3.** Ở thanh trên, ô chọn hàm phải là **`taoMau`**, rồi bấm **▶ Chạy**.

```
▷ Chạy   ▷ Gỡ lỗi   [ taoMau ▾ ]   Nhật ký thực thi
                     ^^^^^^^^^^
                     phải là taoMau, không phải doGet
```

> **Chạy xong mà Sheet trống?** Gần như chắc chắn là chạy nhầm hàm. `doGet` xong sau một
> giây và không tạo gì cả. Chọn lại `taoMau` rồi chạy lần nữa.
Lần đầu Google hỏi quyền → *Xem lại quyền → Chọn tài khoản → Nâng cao → Đi tới … (không an toàn)
→ Cho phép*. (Cảnh báo này xuất hiện với mọi script tự viết, không phải lỗi.)

Xong bước này Sheet tự có **3 tab đã điền sẵn**:

| Tab | Nội dung cột A | Số mục có sẵn |
|---|---|---|
| `Hang` | Tên hãng, mỗi dòng một hãng | 114 |
| `Nhom` | Tên nhóm hàng | 66 |
| `BoQua` | Nhãn không phải hãng/nhóm | 5 |

**Bước 4.** **Đọc soát lại danh sách** — xem mục 2 bên dưới. Đây là bước bắt buộc.

> Dòng 1 mỗi tab là tiêu đề, app bỏ qua. Dữ liệu từ dòng 2 trở xuống.
> App lấy **y nguyên** chuỗi trong Sheet làm kết quả hiển thị, nên sai chính tả ở Sheet
> sẽ thành sai chính tả trên mọi file xuất ra.

### Triển khai

Trong Apps Script bấm **Triển khai → Tạo bản triển khai mới**:

- Loại: **Ứng dụng web**
- Thực thi với tư cách: **Tôi**
- Ai có quyền truy cập: **Bất kỳ ai** ← bắt buộc, nếu không app nhận về trang đăng nhập

Copy **URL ứng dụng web** (dạng `https://script.google.com/macros/s/..../exec`).

> Sửa code script thì phải **Triển khai lại**. Nhưng **thêm dòng vào Sheet thì không cần
> làm gì** — URL cũ tự trả về dữ liệu mới.

---

## 2. ⚠ Danh sách khởi đầu do MÁY đọc ra — phải soát

114 hãng và 66 nhóm trong `taoMau()` được rút từ chính 3 file mẫu (TP, MWG, Payoo — 21 trang,
2117 ô có chữ), gom các biến thể OCR lại thành một tên chuẩn. Nó bám sát dữ liệu thật nhưng
**không phải danh sách chính thức của công ty bạn**.

Cần làm hai việc:

**a) Xoá mục không phải hãng/nhóm.** Máy không phân biệt được tên hãng với chữ rác đọc từ
mép trang hay con dấu. Vài mục đáng ngờ còn sót:

| Mục | Ở tab | Nghi là |
|---|---|---|
| `MVW` | Hang | Có thể là OCR của `MWG` |
| `Robot`, `Merec`, `Pramie`, `Bobos`, `MODI`, `Jammy`, `Zenbos` | Hang | Hãng nhỏ có thật, hay chữ đọc lệch? |
| `Lò nướng` vs `Lò nướng âm` | Nhom | Hai nhóm khác nhau, hay một bị cắt cụt? |
| `Máy nước nóng` vs `Máy nước nóng lạnh` | Nhom | Xuất hiện 40 và 5 lần — nhiều khả năng là hai nhóm thật |

**b) Bổ sung mục còn thiếu.** Danh sách chỉ chứa những gì có trong 3 file mẫu. Hãng/nhóm chưa
từng xuất hiện thì chưa có. Cách bổ sung: chạy vài file thật, xem các dòng ⚠, thêm vào Sheet.

Đã sửa tay sẵn 12 chỗ máy chọn nhầm bản sai (`Bếp điện ấm`→`Bếp điện âm`, `Tủ đồng`→`Tủ đông`,
`Máy Ìn Fax`→`Máy in Fax`, `Ốn Áp`→`Ổn Áp`, `Haler`→`Haier`, `Huawel`→`Huawei`,
`Ferroll`→`Ferroli`…). Những chỗ hai bản khác nhau về **nghĩa** thì giữ cả hai —
`Đồng hồ Nam` và `Đồng hồ Nữ` là hai nhóm, không phải lỗi đọc.

---

---

## 3. Cấp quyền — chỉ một lần bấm, không có tệp khoá nào

Câu hỏi hay gặp: *có phải tạo service account, bật API, tải token về không?* **Không.**

| Thứ | Có cần không |
|---|---|
| Dự án Google Cloud | Không |
| Bật Google Sheets API | Không |
| Service account / tệp khoá `.json` | Không |
| OAuth client id / secret | Không |
| Token lưu trên máy người dùng | Không |
| Bấm **Cho phép** một lần khi chạy `taoMau` | **Có** |

Lần bấm đó là Google hỏi: *script này có được đọc/ghi Sheet của chính bạn không?* Script
chạy **với tư cách bạn**, nên nó đã có sẵn quyền vào Sheet của bạn — không cần cấp gì thêm.

App gọi URL bằng một lệnh tải trần:

```python
req = urllib.request.Request(url, headers={"User-Agent": "CheDongPDF"})
```

Không có header xác thực, không đọc tệp khoá nào. Vì vậy bản triển khai **bắt buộc** phải
đặt *Ai có quyền truy cập* = **Bất kỳ ai**.

### Đánh đổi: URL đó công khai

Ai có URL cũng đọc được danh sách. Nên Sheet **chỉ để tên hãng và tên nhóm hàng** — đừng
để số liệu, tên khách, hay bất cứ gì nhạy cảm vào đó. Bản thân danh sách tên hãng không
phải bí mật (in ngay trên chứng từ).

Nếu chính sách Google Workspace của công ty chặn mức "Bất kỳ ai", cách này không dùng
được — khi đó phải chuyển sang nhúng danh sách thẳng vào app và phát hành lại mỗi lần
thêm hãng.

### Khi hỏng, app nói rõ phải sửa gì

| Tình huống | App báo |
|---|---|
| Dán nhầm URL của Sheet | *Đây là URL của Sheet, không phải của Apps Script...* |
| Dùng URL `/dev` | *URL kết thúc bằng /dev là bản thử, luôn đòi đăng nhập...* |
| Thiếu đuôi `/exec` | *URL phải kết thúc bằng /exec...* |
| Quyền không phải "Bất kỳ ai" | *Google trả về trang đăng nhập. Vào Triển khai → ... = Bất kỳ ai* |
| Sheet còn trống | *Script chạy được nhưng danh sách rỗng — kiểm tra 3 tab...* |

---

## 4. Cấu hình trong app

Dán URL vào ô **"Danh sách chuẩn (Google Sheet)"** ở cột phải, bấm **🔄 Tải danh sách**.

Dòng chữ bên dưới báo kết quả: `Đã tải 114 hãng, 66 nhóm từ Google Sheet.`

URL được nhớ lại ở `%USERPROFILE%\.ck_hub\cau-hinh.json`. **Mỗi lần mở app, app tự tải lại
danh sách và báo có gì mới:**

| Tình huống | App báo |
|---|---|
| Lần đầu | *Đã tải 114 hãng, 66 nhóm từ Google Sheet. Đã lưu về máy.* |
| Sheet không đổi | *… Không có thay đổi so với bản trên máy.* |
| Sheet thêm mục | *… Mới thêm 3: Sanaky Plus, Toshiba Life, Xiaomi Pro.* |
| Sheet bỏ mục | *… Đã bỏ 2: MVW, Robot.* |

Nhờ vậy người thêm hãng mới vào Sheet biết chắc app đã nhận được.
Danh sách cũng được lưu ở `danh-sach-chuan.json` cùng thư mục — **mất mạng vẫn chạy được**
bằng bản lưu gần nhất.

Không cấu hình gì thì app vẫn chạy bình thường, chỉ là không có bước tự sửa.

---

## 5. Cách app quyết định có sửa hay không

Với mỗi ô, app so chuỗi OCR với từng mục trong danh sách rồi lấy mục giống nhất.
Chỉ sửa khi **cả ba** điều kiện đúng:

| Điều kiện | Giá trị | Vì sao cần |
|---|---|---|
| Độ giống ≥ ngưỡng | `0.80` | Chặn các chuỗi khác hẳn |
| Hơn ứng viên nhì | `≥ 0.05` | `Dreame` và `Realme` giống nhau **0.833** — hai hãng có thật. Không có điều kiện này sẽ snap nhầm hãng nọ sang hãng kia |
| Số ký tự phải sửa | `≤ 1 + độ_dài // 6` | Tỷ lệ giống không phân biệt được "OCR lệch 1 nét" với "mục khác chưa có trong danh sách". `Bếp điện đôi` và `Bếp điện âm` giống nhau 0.783 nhưng là **hai nhóm khác nhau** |

Khớp 100% thì lấy luôn, bỏ qua mọi điều kiện trên.

Không thoả điều kiện → **giữ nguyên chữ OCR** và đánh dấu ⚠ để người dùng xem lại.

---

## 6. ⚠ QUAN TRỌNG: danh sách thiếu thì app sửa SAI trong im lặng

Đây là rủi ro lớn nhất của cách làm này.

Nếu `Bếp điện đôi` **không có** trong tab `Nhom`, app sẽ thấy nó gần giống `Bếp điện âm`
và có thể đổi thành `Bếp điện âm`. Lúc đó người lọc từ khoá "Bếp điện âm" sẽ **giữ nhầm**
dòng "Bếp điện đôi" — tức là **lộ dữ liệu đáng lẽ phải che**.

Điều kiện "số ký tự phải sửa" đã chặn được phần lớn (đo trên dữ liệu thật: 5 ca sửa sai
giảm còn 1), nhưng **không chặn được hết**. Ví dụ còn lọt:
`Đồng hồ Nữ Dây khác` → `Đồng hồ Nam Dây khác` — lệch 2 ký tự trên 20, không thuật toán
nào phân biệt được với lỗi OCR.

**Cách phòng duy nhất: giữ danh sách ĐẦY ĐỦ.**

1. Chạy thử vài file, xem các dòng ⚠ trong màn Xem trước.
2. Dòng nào là hãng/nhóm có thật → thêm vào Sheet, bấm 🔄 Tải danh sách.
3. Dòng nào không phải hãng/nhóm (`Grand Total`, `Hoàn tiền`, chữ rác ở mép trang)
   → thêm vào tab `BoQua` để lần sau không báo nữa.

Lặp lại cho tới khi chỉ còn ⚠ ở các dòng thật sự không phải dữ liệu.

---

## 7. Ký hiệu trong màn Xem trước

| Dấu | Nghĩa | Cần làm gì |
|---|---|---|
| (không có) | OCR khớp 100% danh sách, hoặc chưa cấu hình danh sách | Không |
| ✎ (xanh) | App đã sửa theo danh sách. Dòng nhỏ bên dưới ghi chữ OCR gốc | Liếc qua xem sửa có hợp lý không |
| ⚠ (cam) | Không khớp mục nào | Nếu là hãng/nhóm mới → thêm vào Sheet |

Phía trên danh sách có dòng tổng kết: *"✎ Đã sửa N dòng"* và *"⚠ Chưa có trong danh sách: ..."*.

---

## 8. Kết quả đo trên dữ liệu thật

3 file trong `input/`, 21 trang, 2136 ô. Đối chiếu tay 192 ô (TP.pdf trang 1 + MWG.pdf trang 1):

| | Ô sai /192 | Đúng % |
|---|---|---|
| Chỉ OCR, không danh sách | 5 | 97.4% |
| **OCR + danh sách chuẩn** | **0** | **100.0%** |

Trên toàn bộ 21 trang: sửa **44 ô** (20 kiểu chuỗi), soát tay không có ca nào sửa sai.
Số chuỗi bị báo ⚠ giảm từ 109 xuống 51 — phần còn lại gần hết là chữ **bị cắt cụt**
do cột trong bản gốc quá hẹp (`Dịch vụ Bảo hành mở rộng Thự`), báo ⚠ ở đây là đúng.
