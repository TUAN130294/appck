# CK Hub — Bộ công cụ phòng Chiết khấu

Ứng dụng máy tính dùng chung của phòng Chiết khấu. Công cụ đầu tiên:
**Che dòng PDF** — che các dòng không cần thiết trên biên bản đối soát đã ký,
giữ nguyên con dấu, chữ ký và khung bảng.

Chạy hoàn toàn trên máy. **Không có dữ liệu nào trong PDF được gửi đi đâu.**

---

## Nguyên tắc quan trọng nhất

> **Dòng người dùng KHÔNG chọn thì không được đọc ra từ file xuất.**

Giữ nhầm một dòng là lộ dữ liệu tài chính đã ký. Che nhầm một dòng chỉ là phiền.
Hai việc đó **không ngang nhau**, nên mọi chỗ nghi ngờ đều phải nghiêng về che.

Ai sửa code phần che, đọc mục "Kiểm tra trước khi phát hành" bên dưới trước.

---

## Chạy thử

```
app-tauri\CHAY-THU.bat
```

Cần sẵn: Node 18+, Rust (stable, MSVC), Python 3.12, và Tesseract có gói `vie`.
Chưa có gói tiếng Việt thì chạy `app-tauri\ONE-TIME-CAI-TIENG-VIET.bat` một lần.

## Dựng bộ cài

```bat
cd app-tauri
npx tailwindcss -i src/input.css -o src/styles.css --minify

REM Đóng gói lõi Python thành exe (đường dẫn ngắn để tránh giới hạn 260 ký tự)
python -m PyInstaller --noconfirm --onedir --console --name sc ^
  --exclude-module tkinter --exclude-module matplotlib --exclude-module scipy ^
  --exclude-module pandas --exclude-module IPython --exclude-module PyQt5 ^
  --exclude-module PySide6 --exclude-module pytest --exclude-module setuptools ^
  --distpath %TEMP%\pk\d --workpath %TEMP%\pk\b --specpath %TEMP%\pk ^
  engine\che_dong_sidecar.py

REM Bỏ thư viện không dùng (-34MB), rồi dựng thư mục tài nguyên
del %TEMP%\pk\d\sc\_internal\cv2\opencv_videoio_ffmpeg*.dll
rmdir /s /q %TEMP%\pk\d\sc\_internal\lxml
```

Sau đó chép sang `app-tauri\dist-res\`:

- `dist-res\engine\` ← toàn bộ `%TEMP%\pk\d\sc\`, đổi `sc.exe` thành `che_dong_sidecar.exe`
- `dist-res\tesseract\` ← `tesseract.exe` + toàn bộ `*.dll` của Tesseract
- `dist-res\tesseract\tessdata\` ← `vie.traineddata`, `eng.traineddata`

Cuối cùng:

```bat
npx tauri build
```

Bộ cài nằm ở `src-tauri\target\release\bundle\nsis\`. Khoảng **97MB**, cài xong
chiếm **350MB** — đã kèm sẵn Tesseract nên máy người dùng không phải cài gì thêm.

---

## Bố cục mã nguồn

| Đường dẫn | Việc |
|---|---|
| `app-tauri/engine/che_dong_engine.py` | Dựng ảnh, dò lưới bảng, OCR, **che dòng**, đối chiếu danh sách chuẩn |
| `app-tauri/engine/che_dong_sidecar.py` | Máy chủ JSON qua stdio, giao diện gọi vào đây |
| `app-tauri/src/app.js` | Toàn bộ logic giao diện |
| `app-tauri/src/layout.css` | Khung bố cục — **cố ý để ngoài Tailwind** (bộ rút gọn từng nuốt mất thuộc tính) |
| `app-tauri/src-tauri/src/main.rs` | Vỏ Tauri: bật lõi Python, chuyển lệnh JSON |
| `docs/apps-script-danh-sach-chuan.gs` | Mã dán vào Google Apps Script |
| `docs/*.md` | Hướng dẫn dùng và dựng Google Sheet |
| `plans/reports/*.md` | Nhật ký các lỗi đã tìm ra, kèm số đo |

Phần OCR **cố ý viết bằng Python**: đo được 88% thời gian chạy nằm trong
Tesseract, 12% trong OpenCV. Viết lại bằng Rust không nhanh hơn.

## Thêm công cụ mới

Danh mục công cụ nằm ở mảng `TOOLS` trong `app-tauri/src/app.js`. Hiện `TOOLS`
mới lo thanh biểu tượng và nhãn — **state, DOM và event vẫn gắn cứng với công cụ
Che dòng PDF**. Thêm công cụ thứ hai cần tách trước: mỗi công cụ một khối giao
diện riêng, có `mount`/`unmount` và state riêng, router bật/tắt đúng khối.

---

## Kiểm tra trước khi phát hành

Sửa bất cứ thứ gì trong `apply_mask`, `_mask_rows`, `stamp_zone`, `is_header`,
`is_total`, `match` hay `Catalog.lookup` thì **phải chạy lại toàn bộ**:

1. **OCR ngược file đã che** — không được đọc ra dòng nào ngoài các dòng đã chọn.
2. **Mực con dấu** — đo lượng mực thuộc cụm có dáng con dấu (`min(rộng,cao) ≥ 80px`)
   bị mất. Phải bằng **0**.
3. **Chạy hàng loạt không nhập từ khóa** — phải giữ **0 dòng**.
4. **Độ chính xác OCR** — đối chiếu với bộ ô đã soát tay.

Số đo gần nhất (3 file mẫu, 21 trang):

| Phép đo | Kết quả |
|---|---|
| Ô OCR đúng | 97,4% (5 sai / 192) |
| Sau khi đối chiếu danh sách chuẩn | 100% |
| Rò rỉ khi OCR ngược | 0 |
| Mực con dấu bị mất | 0 px |

Đừng đo "phần còn lại trong vùng mình tự nhận là đúng" — đã từng mắc bẫy đó và
nó giấu mất nửa con dấu bị xoá suốt nhiều vòng kiểm tra. Đo trên toàn trang.

---

## Dữ liệu thật không nằm trong repo

`input/`, `output/` và `docs/images/` bị loại khỏi git: đó là biên bản đối soát
đã ký, có số tiền, con dấu và chữ ký thật. Muốn chạy thử thì tự bỏ file PDF của
mình vào `input/`.
