# CK Hub: vá lỗ rò mực đỏ, tạo hàng loạt, bộ Google Sheet, đổi tên & phóng to

Ngày 21/08/2026. Ba việc: ISSUE-4 (Codex), nút Tạo hàng loạt, bộ template Sheet.

---

## 1. ISSUE-4 — giữ mực đỏ theo cụm, không theo màu

### Vấn đề

`apply_mask` giữ **mọi** pixel thoả `r-g>12 & r-b>8 & r>60`. Ý định là giữ con dấu, thực tế
giữ luôn mọi thứ có màu — kể cả viền chữ đen bị máy scan làm ngả đỏ. Kết quả: bóng chữ mờ
còn lại khắp bảng sau khi che.

### Cách sửa

Thêm `_red_ink()` + `stamp_zone()` trong `che_dong_engine.py`. Nhận diện con dấu bằng **kích
thước cụm mực liền nhau**, không phải màu.

Số đo trên 3 file thật (`probe_red.py`):

| | Cao (px) | Rộng (px) |
|---|---|---|
| Dòng chữ đỏ / kẻ đỏ | 12–33 | 500–1150 |
| Con dấu, chữ ký | 113–448 | 76–469 |

Ngưỡng: cụm phải **cao VÀ rộng** ≥ 2.5 dải dòng (~85px). Cụm nào chạm vùng quanh mốc thì
cũng thuộc con dấu (nét chữ ký mảnh tự nó không đủ to). Tô đặc contour để giữ chữ trong
lòng dấu.

### Ba lỗi tự phát hiện trong lúc làm

1. **Tô đặc vùng dấu rồi giữ CẢ vùng** → chữ đen dưới con dấu thoát. Payoo p1 tăng
   12.33%→13.78% mực còn sót. Sửa: giao vùng với mặt nạ đỏ (`_red_ink(img) & zone`).
2. **Nở kernel ellipse 69×69** tốn 240ms/trang. Thay bằng cộng hình chữ nhật: 342→134ms.
3. **Cache mảng full-page** = 8.6MB/trang, file 14 trang cõng 120MB. Nén `np.packbits` → 1.1MB.

### Kết quả đo

Che sạch mọi dòng trên 21 trang, đo mực còn lại trong phạm vi bảng:

| | Cũ | Mới |
|---|---|---|
| Mực còn sót toàn bộ bảng | 7.31% | **3.63%** |
| Chuỗi OCR ngược đọc được | 254 | **54** |
| Con dấu còn nguyên | 100% | **100%** |

3.63% còn lại là **khung bảng** (giữ có chủ đích). 54 chuỗi = dòng tiêu đề + chữ in trên
con dấu (tên ngân hàng và mã số thuế in trên dấu), đã crop nhìn tận mắt: con dấu
và chữ ký của người duyệt đều còn nguyên vẹn.

Test cũ `test_leak.py` vẫn 0 rò rỉ. Áp dụng cho cả `che_dong_engine.py` và `ver10.py`.

---

## 2. Tạo hàng loạt

`cmd_batch` trong `che_dong_sidecar.py` + `batchMake()` trong `app.js`.

- Cùng một bộ từ khóa cho mọi file trong danh sách
- Ra `<tên gốc>_da_che.pdf` trong thư mục người dùng chọn
- **Không ghi đè**: tên trùng thì thêm `(2)`, `(3)` — chế độ này không ai nhìn từng file
- Chưa nhập từ khóa → hỏi lại trước khi chạy (kết quả sẽ là che sạch)
- Dùng lại kết quả OCR đã có nếu file đã mở, không đọc lại

Trả về từng file: giữ mấy dòng / tổng, mục lạ, trang không đọc được bảng. Bảng tổng kết
đánh dấu file cần mở lại soát tay (giữ 0 dòng hoặc có mục lạ).

Đo: 3 file / 21 trang / **18.1s**. Chạy lại lần 2 tạo `TP_da_che (2).pdf` đúng như thiết kế.
OCR ngược file batch tạo ra: chỉ đọc được dòng Apple/LG + chữ trên con dấu.

---

## 3. Bộ Google Sheet

`docs/apps-script-danh-sach-chuan.gs` — dán một lần, chạy `taoMau()` là Sheet tự có 3 tab
đã điền sẵn. `doGet()` phục vụ app.

Danh sách khởi đầu rút từ 3 file mẫu (2117 ô có chữ), gom biến thể OCR theo 3 mức:

1. Chỉ khác **dấu thanh** → gộp chắc chắn
2. **Cắt cụt giữa chừng một từ** → gộp (nhưng `Máy nước nóng` 40 lần ≠ `Máy nước nóng lạnh`
   5 lần, không gộp)
3. Lệch ≤2 ký tự → gộp nếu tần suất chênh ≥3× hoặc là nhầm `l`↔`t`

Khác nhau **cả một từ** (`Nam` / `Nữ`) thì giữ cả hai — không phải lỗi đọc.

Sửa tay 12 chỗ máy chọn nhầm bản sai (`Bếp điện ấm`→`âm`, `Haler`→`Haier`, …), loại chữ đọc
từ con dấu.

**Kết quả: 114 hãng, 66 nhóm, 5 nhãn bỏ qua.** Test qua HTTP như Apps Script thật:
**44 ô được tự sửa**, chuỗi lạ giảm **109 → 51** (còn lại gần hết là chữ bị cắt cụt do cột
hẹp — báo ⚠ ở đây là đúng).

### Một lỗi suýt lọt

Bộ lọc `len(x) >= 3` của tôi loại mất **`LG`** (38 lần) và **`HP`** (11 lần) — mà `LG` chính
là từ khóa hay dùng nhất. Đã hạ xuống `>= 2`.

---

## 4. Đổi thành CK Hub (nền tảng nhiều công cụ)

Yêu cầu: app dùng chung của phòng Chiết khấu, sau này sẽ thêm công cụ khác.

- Tên: **CK Hub** — "Bộ công cụ phòng Chiết khấu". Exe `ck-hub.exe`, id `vn.ckhub.tools`
- Bố cục 3 cột: thanh biểu tượng 56px | cột của công cụ 240px | vùng làm việc
- Danh mục công cụ nằm trong mảng `TOOLS` (`src/app.js`). Thêm công cụ = thêm một mục;
  thanh biểu tượng, tên cột và tiêu đề cửa sổ tự đọc từ đó
- Nút `+` mờ để người dùng thấy đây là một bộ, không phải app lẻ
- Thư mục cấu hình `~/.che_dong_pdf` → `~/.ck_hub`, kèm chuyển dữ liệu cũ sang để không
  mất URL Google Sheet đã dán
- Cửa sổ mặc định 1180 → 1280, tối thiểu 900 → 1000 (thanh biểu tượng ăn thêm 56px)

## 5. Phóng to / thu nhỏ ảnh trang

Nút `- Vừa khung +` trên thanh khung ảnh, kèm **Ctrl + lăn chuột**. Mức 50% → 400%,
100% = vừa đúng bề ngang khung xem.

Ảnh dựng ở **1.6× cỡ hiển thị** rồi mới thu lại nên phóng to vẫn nét; trần dựng ảnh trong
sidecar nâng 2200 → 4000px. Vùng cuộn dùng `justify-content: safe center` để ảnh phóng to
không bị đẩy mất mép trái.

## 6. Vụ "không thấy cột phải và thanh nút" — lỗi ở công cụ của tôi

Ảnh chụp app của tôi từ đầu tới giờ **bị cắt mất góc phải và đáy**. Tôi đã hai lần kết
luận đó là lỗi DPI của môi trường ảo.

Đo thẳng trong app (ghi số đo ra màn hình rồi chụp lại) cho thấy bố cục đúng hoàn toàn:

```
win 1920x1140 | settings 1600,56 320x1020 | mrows 56px 1020px 64px
```

Nhưng ảnh chụp chỉ ra 1295x797. Tỷ lệ 1920/1295 = 1.483 = đúng mức phóng màn hình.
Nguyên nhân: **`winshot.py` không khai báo DPI-aware**, nên `GetWindowRect` trả về toạ độ
đã bị Windows thu nhỏ trong khi `PrintWindow` vẽ ở kích thước thật → ảnh chỉ lấy được góc
trên-trái. Thêm `SetProcessDpiAwareness(2)` là chụp đủ 1942x1196, thấy hết.

Bài học: khi ảnh chụp và số đo mâu thuẫn nhau thì nghi **công cụ đo** trước.

---

## 7. Lỗi: sai DẤU không bao giờ được sửa

`apply_catalog` so kết quả tra cứu với chuỗi OCR bằng `norm()`:

```python
elif norm(name) != norm(txt):        # norm() bỏ hết dấu tiếng Việt
```

`norm("Máy lanh IMEI") == norm("Máy lạnh IMEI")` nên điều kiện sai → **không ghi đè**.
Nghĩa là loại lỗi OCR phổ biến NHẤT của tiếng Việt — mất dấu — chưa bao giờ được danh
sách chuẩn sửa, dù tra cứu trả về đúng tên với độ giống 1.000.

Phát hiện khi kiểm tra cảnh báo: `Thé Giới Di Đông` tra ra `Thế Giới Di Động` (giống
1.000) mà `hang_fixed` vẫn là `False`.

Sửa: so sát từng ký tự (`name != txt`). Đo lại trên 3 file mẫu:
**44 → 100 ô được tự sửa**. Những ca mới xuất hiện đều là sai dấu:
`Dién May Xanh → Điện Máy Xanh` (7), `Máy lanh IMEI → Máy lạnh IMEI` (6),
`Hòa Phat → Hòa Phát` (5), `Ốn Áp → Ổn Áp` (4), `Tủ lanh → Tủ lạnh` (3).

## 8. Cảnh báo mục lạ — đã kiểm chứng

Dựng Sheet giả qua HTTP, **cố tình xoá `Casio` và `Daikin`** khỏi danh sách rồi chạy
nguyên luồng sidecar (`catalog` → `analyze`):

```
CANH BAO tra ve cho giao dien (4 muc):
   ⚠ Daikin                        cot=Hãng        1 dong
   ⚠ Máy lạnh                      cot=Nhóm hàng   1 dong
   ⚠ Dịch vụ Bảo hành mở rộng T    cot=Nhóm hàng   1 dong
   ⚠ Dịch vu về sinh máy lanh Thị  cot=Nhóm hàng   1 dong
Trong bang: 4 dong co dau ⚠, 2 dong co dau ✎
```

Chạy đúng: bắt được hãng bị xoá khỏi Sheet, và bắt được chữ bị cắt cụt do cột hẹp.
Giao diện có chip **Cần kiểm tra**, nút ⚠ ở thanh trên, và hộp xác nhận trước khi tạo PDF.

## 9. Hướng dẫn dựng Sheet — đưa vào trong app

Tài liệu nằm trong `docs/` thì người dùng không tìm ra. Thêm nút **Hướng dẫn** ngay cạnh
ô URL, mở hộp 4 bước kèm nút **Chép mã script** — chép thẳng mã Apps Script vào bộ nhớ tạm,
không phải mở file đi copy.

Mã script nhúng qua `src/apps-script.js`, **sinh tự động** từ
`docs/apps-script-danh-sach-chuan.gs` để chỉ có một nguồn:

```
python -c "import io,json; gs=io.open('docs/apps-script-danh-sach-chuan.gs',encoding='utf-8').read(); io.open('app-tauri/src/apps-script.js','w',encoding='utf-8').write('window.APPS_SCRIPT = '+json.dumps(gs,ensure_ascii=False)+';')"
```

Chép có hai đường: API bộ nhớ tạm, hỏng thì rơi về `execCommand("copy")` — bước này hỏng
là người dùng kẹt hẳn, không có mã để dán.

## 10. Đổi "tổ" thành "phòng"

`tổ Chiết khấu` → `phòng Chiết khấu` trong 6 tệp: tiêu đề cửa sổ, chân cột công cụ,
chú thích `TOOLS`, hộp "Sắp có", `CHAY-THU.bat`, tài liệu.

---

## 11. Cấp quyền Google — không có token nào cả

Câu hỏi: có phải tạo service account / bật API / tải token về không? **Không.**

App gọi URL bằng GET trần, không header xác thực, không đọc tệp khoá:

```python
req = urllib.request.Request(url, headers={"User-Agent": "CheDongPDF"})
```

Script chạy **với tư cách chủ Sheet** nên đã có sẵn quyền. Chỉ có một lần bấm *Cho phép*
lúc chạy `taoMau`. Đánh đổi: URL `/exec` mở cho "Bất kỳ ai" → ai có URL cũng đọc được
danh sách, nên Sheet chỉ chứa tên hãng/nhóm, không để số liệu.

Rủi ro còn lại: chính sách Google Workspace chặn mức "Bất kỳ ai" thì cách này không dùng
được. Chưa kiểm chứng trên tài khoản công ty.

### Thông báo lỗi nói được việc

Trước đây mọi tình huống Google đòi đăng nhập đều rơi vào `json.loads` và báo
`Expecting value: line 1 column 1` — người dùng đọc xong không biết sửa gì.
Thêm `_chan_doan_url()`, kiểm chứng bằng máy chủ giả cho 6 tình huống:

| Tình huống | App báo |
|---|---|
| Dán URL của Sheet | *Đây là URL của Sheet, không phải của Apps Script...* |
| URL `/dev` | *URL kết thúc bằng /dev là bản thử, luôn đòi đăng nhập...* |
| Thiếu `/exec` | *URL phải kết thúc bằng /exec...* |
| Quyền ≠ "Bất kỳ ai" | *Google trả về trang đăng nhập. Vào Triển khai → ... = Bất kỳ ai* |
| Sheet trống | *Script chạy được nhưng danh sách rỗng — kiểm tra 3 tab...* |
| Đúng hết | *Đã tải 114 hãng, 66 nhóm từ Google Sheet.* |

---

## 12. Hai lỗi giao diện người dùng báo

### a) Chữ trong nút xuống dòng, tràn ra ngoài viền

Thanh công cụ khung ảnh dùng `h-11` (chiều cao cứng) + `flex` không cho xuống hàng.
Máy người dùng hiển thị chữ to hơn → hết chỗ → chữ TRONG NÚT tự xuống dòng và tràn.

Sửa: `min-h-[44px] flex flex-wrap py-1.5`, nút thêm `whitespace-nowrap shrink-0`.
Hết chỗ thì cả nhóm nút xuống hàng, không bóp chữ.

Bẫy: `setTab()` / `setView()` **ghi đè toàn bộ `className`** trong JS — sửa mỗi HTML thì
bấm nút một cái là hai lớp đó bay mất. Phải sửa cả hai nơi.

### b) Chỉ phóng to được một lần

`pageWidth()` lấy `#pg-scroll.clientWidth` làm mốc "vừa khung". `#page-view` là lưới
không khai báo `grid-template-columns`, nên cột ngầm co giãn theo nội dung: ảnh phóng to
làm **khung phình theo**, mốc sai đi, bấm tiếp không đổi được nữa.

Sửa: `#page-view { grid-template-columns: minmax(0,1fr); min-width: 0 }` và
`#pg-scroll { min-width: 0; width: 100% }`.

Đo lại bằng cách cho app tự bấm chuỗi nút rồi ghi kết quả ra màn hình:

| Thao tác | zoom | Bề ngang khung | Bề ngang ảnh |
|---|---|---|---|
| ban đầu | 1 | 1294 | 1254px |
| + | 1.25 | 1294 | 1568px |
| + | 1.5 | 1294 | 1881px |
| Vừa khung | 1 | 1294 | 1254px |
| + | 1.25 | 1294 | 1568px |
| + | 1.5 | 1294 | 1881px |

Khung đứng yên 1294 ở mọi mức — đúng chuỗi thao tác người dùng báo hỏng.

### c) `CHAY-THU.bat` ưu tiên bản release

Bản release nhẹ hơn, khởi động nhanh hơn; không có thì mới rơi về bản debug.

### d) Công cụ chụp ảnh (nội bộ)

Hai lỗi trong `test_flow.py` làm mất gần một tiếng dò lỗi ma:
- Tìm cửa sổ theo tiêu đề → vớ phải app người dùng đang mở (trùng tên). Lọc theo pid.
- `EnumWindowsProc(cb)` tạo mới mỗi lần gọi → ctypes thu gom callback giữa chừng enum →
  im lặng không tìm thấy gì. Phải giữ tham chiếu.

---

## 13. Zoom vẫn hỏng sau khi tôi báo "đã sửa"

Tailwind Preflight đặt `img, video { max-width: 100% }` cho MỌI ảnh. Ảnh trang được
đặt bề ngang bằng JS theo mức phóng to, nhưng luật đó kẹp lại đúng bằng bề ngang khung
— con số đổi thành 400% mà ảnh đứng yên.

**Lỗi đo của tôi:** lần trước tôi đọc `el.style.width` — con số tôi *đặt vào*, không phải
con số trình duyệt *vẽ ra*. Nên tôi thấy 1881px và kết luận đã sửa, trong khi thực tế
trình duyệt vẽ 1294px. Phải đọc `getBoundingClientRect().width`.

Đo lại đúng cách:

| Mức | Khung | Đặt | Vẽ ra | Cuộn ngang |
|---|---|---|---|---|
| 1 | 1294 | 1254px | 1254 | 1294 |
| 2 | 1294 | 2508px | 2508 | 2548 |
| 4 | 1294 | 5016px | 5016 | 5056 |

Bài học: đo cái trình duyệt VẼ RA, không đo cái mình ĐẶT VÀO.

## 14. Xem trước: cuộn liên tục thay vì bấm sang trang

Xếp dọc tất cả các trang trong `#pg-stack`. Mỗi ô được chừa sẵn đúng chiều cao theo tỉ lệ
trang (sidecar trả thêm `ratio` trong `cmd_analyze`) nên thanh cuộn dài đúng ngay từ đầu
và nội dung không nhảy khi ảnh nạp về.

`IntersectionObserver` (lề 700px) chỉ dựng ảnh cho trang sắp lọt vào tầm nhìn. Nút `‹ ›`
đổi thành cuộn tới trang; nhãn số trang tự đổi theo vị trí cuộn.

Đo trên Payoo 14 trang:

| Việc | Thời gian |
|---|---|
| Mở tab, trang 1 hiện ra | **382ms** (dựng 1 trang) |
| Nhảy xuống cuối, trang 13 | 227ms |
| Nhảy xuống cuối, trang 14 | 508ms |

Không dựng sẵn cả file nên mở tab không chậm đi. Dựng hết 14 trang sẽ mất ~5s đứng im —
tránh được.

Đổi mức phóng to dùng `resizeStack()` (đổi kích thước ô sẵn có) thay vì dựng lại khung,
để không mất chỗ người dùng đang cuộn tới.

**Sự cố trong lúc sửa:** khối thay thế của tôi ăn mất 5 hàm (`makePdf`, `setAll`,
`togglePage`, `setZoom`, `stepZoom`) → app chết ngay khi nạp. Bắt được nhờ ảnh chụp có
băng đỏ `makePdf is not defined`. Đã khôi phục từ bản lưu.

---

## 15. MẤT MỘC — bộ dò con dấu chỉ bắt được nửa dưới

Người dùng báo mất mộc. Đo trên TP.pdf trang 1 (giữ "Apple"): **6812 pixel mộc bị xoá** —
nửa trên con dấu TPBank (`M.S.D.N`, `NGÂN`, `THƯƠNG`).

Nguyên nhân: `stamp_zone()` lấy một cụm đủ to làm mốc rồi nới ra **một lần** 34px. Con dấu
in lem vỡ thành nhiều mảnh trải khắp ~400px; mốc nằm ở nửa dưới, các mảnh ở nửa trên cách
mốc quá xa nên không được vơ vào.

**Phép đo cũ của tôi bị vòng tròn logic:** tôi đo "mộc còn lại" CHỈ trong vùng mà chính tôi
nhận là mộc — nên luôn ra 100%, kể cả khi nửa con dấu ngoài vùng đó bị xoá sạch.

Sửa: **nới dần** theo khung bao — mảnh nào chạm vùng đang có thì kéo vùng rộng ra theo, lặp
tới khi không lớn thêm (tối đa 8 vòng). Kèm bộ lọc "dòng chữ" (thấp mà dài: `h ≤ 1.3×dải
dòng` và `w ≥ 2.5×h`) để một dòng chữ đỏ cạnh con dấu không nối tiếp sang dòng kế rồi ăn
lan hết trang.

Phép đo mới, đo trên TOÀN TRANG: mực đỏ mất đi thuộc cụm có dáng con dấu
(`min(rộng, cao) ≥ 80px`).

| | Trước | Sau |
|---|---|---|
| Mực mộc mất (21 trang) | 157.622 px* | **0 px** |
| Mực còn sót trong bảng | 3,63% | 4,08% |
| Rò rỉ (OCR ngược) | 0 | **0** |

*Con số 157.622 đo bằng tiêu chí "cao ≥ 100px" và có lẫn đường kẻ dọc của bảng
(rộng 11–33px, cao tới 1477px) — kẻ bảng bị xoá là đúng. Đổi sang tiêu chí "vừa cao vừa
rộng" thì cả trước và sau đều chỉ tính đúng con dấu.

## 16. Nút bàn tay: kéo trang sau khi phóng to

Nút ✋ trên thanh khung ảnh, bật sẵn. Dùng Pointer Events + `setPointerCapture` để chuột
đi ra ngoài khung giữa chừng vẫn kéo tiếp.

Đo bằng cách gửi sự kiện chuột giả: kéo 200px ngang / 150px dọc → khung cuộn đúng 200/150.

---

## 17. Kéo tay chỉ ăn ở vài chỗ trên trang

Dòng chặn "bấm trúng thanh cuộn" của tôi:

```js
if (e.offsetX > sc.clientWidth || e.offsetY > sc.clientHeight) return;
```

`offsetX/offsetY` tính theo **phần tử bị bấm** — mà bấm là trúng tấm ảnh, không phải khung
cuộn. Ở 200% ảnh rộng 2506px trong khung 1294px, nên bấm nửa phải cho `offsetX > 1294`,
app tưởng trúng thanh cuộn và từ chối kéo. Ở mức "vừa khung" ảnh hẹp hơn khung nên không
lộ ra.

Sửa: quy về toạ độ của khung bằng `getBoundingClientRect()`.

Test bằng sự kiện chuột giả phát **trên tấm ảnh** (không phải trên khung) ở ba vị trí:

| Bấm ở | Cuộn được |
|---|---|
| mép trái | 180/120 |
| giữa | 180/120 |
| mép phải | 180/120 |

Bài học: test trước phát sự kiện thẳng vào khung cuộn nên `offsetX` vô tình đúng — test
phải bắt chước đúng nơi người dùng bấm.

## 18. Apps Script lỗi cú pháp dòng 53

`SyntaxError: Invalid or unexpected token`. Chuỗi trong `taoMau()` có **ký tự xuống dòng
thật** nằm giữa dấu nháy:

```js
'), BoQua (' + BO_QUA.length + ').
<dòng trống>
' +
```

Lúc sinh file, `

` trong mã Python bị nuốt mất một lớp gạch chéo thành ký tự xuống
dòng thật. Đã bỏ hẳn ký tự xuống dòng trong chuỗi đó.

**Tôi chưa hề chạy thử file .gs trước khi đưa cho người dùng.** Giờ có bài test: chạy
`taoMau()` và `doGet()` với Sheet giả bằng Node —

```
hop thoai: Xong. Đã tạo 3 tab: Hang (114), Nhom (66), BoQua (5)...
doGet tra ve: 114 hang, 66 nhom, 5 bo qua | co LG: true | co HP: true
```

**Lỗi nối tiếp:** lệnh sinh lại `src/apps-script.js` nằm sau `node --check` trong một chuỗi
`&&`. `node --check` không nhận đuôi `.gs` nên báo lỗi, chuỗi dừng, **lệnh sinh không chạy** —
mà tôi lại báo với người dùng là đã sửa. Người dùng bấm "Chép mã script" vẫn nhận bản hỏng.

Bài học: đừng nối lệnh kiểm tra và lệnh sinh bằng `&&`; và phải kiểm chứng ĐẦU RA, không
phải kiểm chứng "lệnh đã chạy".

Đã sinh lại và kiểm chứng ngay bên trong app đã dựng:

```
ma script trong app: 5381 ky tu | dong 53 = "    '), BoQua (' + BO_QUA.length + '). ' +"
con loi xuong dong giua chuoi: false | co ham taoMau: true
```

Phụ: Apps Script báo **"Không có hàm nào"** ở thanh chọn cũng do lỗi cú pháp này — file
không phân tích được thì không liệt kê được hàm. Sửa cú pháp là `taoMau` hiện ra.

---

## 19. Chạy script xong mà Sheet trống — chạy nhầm hàm

Nhật ký: bắt đầu 13:20:38, hoàn tất 13:20:39, không lỗi, Sheet không có gì.

Ô chọn hàm của Apps Script mặc định lấy **hàm đầu tiên trong tệp** — mà `doGet` đang đứng
đầu. `doGet` đọc 3 tab chưa tồn tại, trả về mảng rỗng, xong sau một giây, không tạo gì.

Sửa gốc thay vì chỉ dặn dò:

- **Đảo `taoMau` lên đầu tệp** → mặc định chọn đúng hàm cần chạy
- `taoMau` ném lỗi rõ nếu script chưa gắn Sheet (`getActiveSpreadsheet()` trả null)
- Đổi `alert` thành `toast` + `Logger.log`: alert đòi quyền giao diện và chặn luồng, toast
  hiện ngay trong Sheet
- Trong hộp Hướng dẫn của app: vẽ lại thanh công cụ Apps Script, khoanh ô chọn hàm, kèm ô
  cảnh báo "Chạy xong mà Sheet trống?"

## 20. Báo có gì mới mỗi lần mở app

Trước đây mở app chỉ thấy con số tổng — người thêm hãng vào Sheet không biết app đã nhận
được chưa. Thêm `_khac_biet()` so bản vừa tải với bản đã lưu:

| Tình huống | App báo |
|---|---|
| Lần đầu | *Đã lưu về máy.* |
| Không đổi | *Không có thay đổi so với bản trên máy.* |
| Thêm 3 mục | *Mới thêm 3: Sanaky Plus, Toshiba Life, Xiaomi Pro.* |
| Bỏ mục | *Đã bỏ 5: MVW, Robot, …* |

Kiểm chứng bằng Sheet giả, thay đổi nội dung giữa các lần tải. Bản lưu thật của người dùng
được sao ra rồi trả lại sau khi test.

---

## 21. Hộp hướng dẫn vỡ bố cục

Hai lỗi chồng lên nhau:

**a) Cả hộp cùng cuộn.** Đặt `overflow-y:auto` + `max-h-[86vh]` lên thẻ ngoài, nên máy nào
chữ to hơn thì tiêu đề trôi khỏi tầm nhìn và nút "Đã hiểu" bị cắt. Sửa: cột co giãn ba tầng
— tiêu đề và nút `shrink-0`, chỉ `#guide-body` cuộn. Ràng theo `100%` của khung phủ thay vì
`vh` (WebView2 có lúc báo `vh` lớn hơn vùng vẽ thật).

**b) Thừa một thẻ đóng.** Lúc chèn hình minh hoạ vào bước 3, đoạn thay thế của tôi ăn thiếu
một `</div>`, làm thẻ đóng sớm — nút "Đã hiểu" rơi ra ngoài thẻ và nội dung chồng lên nhau.

Sửa CSS mãi không ăn vì gốc rễ là HTML. Chỉ tìm ra khi **đếm thẻ mở/đóng** trong khối:

```
chenh lech the div trong khoi guide: -1
```

Dựng lại nguyên khối và kiểm tra cân bằng thẻ TRƯỚC khi ghi vào tệp.

Bài học: sửa CSS hai lần không đổi gì thì phải nghi cấu trúc DOM, đừng sửa CSS lần thứ ba.

## 22. Phóng to bám con trỏ

Trước đây chỉ đổi kích thước, giữ nguyên vị trí cuộn → nội dung trôi đi.

Neo theo **tỉ lệ trong chính ô trang** dưới con trỏ, không neo theo toạ độ chung: các trang
cách nhau 18px và khung có lề, mấy khoảng đó không giãn theo mức phóng nên quy đổi bằng một
phép nhân sẽ lệch dần khi cuộn xuống trang sau.

| Vị trí con trỏ | Mức | Lệch tỉ lệ (x, y) |
|---|---|---|
| trên-trái | 1 → 1.25 | 0.107 / 0.067 |
| giữa | → 1.5 | **0.000 / 0.000** |
| dưới-phải | → 2 | 0.001 / 0.000 |
| thu nhỏ | → 1.5 | 0.001 / 0.000 |

Ca đầu lệch vì lúc đó đang vừa khung, thanh cuộn đã ở mép trên-trái không lùi thêm được —
mọi trình xem PDF đều vậy.

## 23. URL Google Sheet: dán một lần cho mỗi máy

Trước đây URL chỉ nằm trong `localStorage` của trình duyệt nhúng — xoá dữ liệu WebView là
mất, và tài liệu của tôi ghi sai là đã lưu ở `cau-hinh.json`.

Giờ `load_catalog()` ghi URL vào `~/.ck_hub/cau-hinh.json` mỗi lần tải thành công;
`cmd_env` trả URL đó về; app lấy `localStorage` trước, không có thì hỏi lõi xử lý.

---

## Đã sửa file

| File | Sửa gì |
|---|---|
| `app-tauri/engine/che_dong_engine.py` | `_red_ink`, `stamp_zone`, `_stamp_ink_cached`, `apply_mask`, `apply_catalog` (so sát ký tự), `_chan_doan_url` |
| `App_CheDong_PDF ver10.py` | như trên |
| `app-tauri/engine/che_dong_sidecar.py` | `_analyzed`, `_free_path`, `cmd_batch`, `_ty_le` (tỉ lệ trang), trần ảnh 4000px |
| `app-tauri/src/app.js` | `batchMake()`, `TOOLS`/`renderRail`/`openTool`, `pageWidth`/`setZoom`/`stepZoom` |
| `app-tauri/src/index.html` | thanh biểu tượng CK Hub, nút phóng to, hộp hướng dẫn Sheet |
| `app-tauri/src/apps-script.js` | mới — mã Apps Script nhúng sẵn (sinh tự động) |
| `app-tauri/src/layout.css`, `input.css`, `tailwind.config.js` | cột thanh biểu tượng, màu `rail`, vùng cuộn ảnh |
| `app-tauri/src-tauri/tauri.conf.json`, `Cargo.toml`, `package.json` | đổi tên sang CK Hub |
| `app-tauri/CHAY-THU.bat` | tên exe mới |
| `docs/apps-script-danh-sach-chuan.gs` | mới |
| `docs/danh-sach-chuan-google-sheet.md` | viết lại mục 1–2 theo `taoMau()`, thêm mục 3 về cấp quyền |
| `docs/giao-dien-va-cai-dat.md` | viết lại cho CK Hub, thêm hàng loạt / con dấu / phóng to |

---

## Còn treo

1. **Dán URL Apps Script thật vào app** — chưa test đường mạng thật, mới test qua máy chủ
   giả trên máy. Trong app đã có nút **Hướng dẫn** dẫn từng bước.
2. **Soát danh sách khởi đầu** — cần người rành nghiệp vụ. Đáng ngờ: `MVW` (có thể là OCR
   của `MWG`), `Lò nướng` vs `Lò nướng âm`, mấy hãng nhỏ `Robot` `Merec` `Pramie` `Bobos`.
3. **Đóng gói PyInstaller** — đã dựng thử và chạy đúng, chưa nối vào bộ cài Tauri.
   Số đo (21/08):

   | | Trên ổ | Nén LZMA |
   |---|---|---|
   | Lõi Python (đã cắt ffmpeg + lxml, −34MB) | 173 MB | 51 MB |
   | Tesseract + `vie` + `eng` | 171 MB | 42 MB |
   | Vỏ Tauri (release) | 6.3 MB | ~2 MB |
   | **Không kèm Tesseract** | **180 MB** | **~55 MB** |
   | **Trọn gói** | **350 MB** | **~95 MB** |

   Bản đóng gói cho kết quả trùng khít bản Python (9/66, 12/195, 51/780), chậm hơn
   22.2s vs 18.1s cho 21 trang. Ba file nặng nhất: `cv2.pyd` 74MB,
   `libtesseract-5.dll` 97MB, `mupdfcpp64.dll` 25MB.
4. **Dọn ổ đĩa** — `%LOCALAPPDATA%\ocrb` (~2GB), `tessdata_best` (27MB),
   `src-tauri/target` (~2GB).
5. **Số phận `ver10.py`** — giữ làm bản dự phòng hay bỏ.
6. ~~Cột cài đặt bên phải + thanh nút dưới~~ — đã tìm ra: lỗi ở công cụ chụp ảnh của tôi,
   không phải ở app (mục 6 bên trên).
