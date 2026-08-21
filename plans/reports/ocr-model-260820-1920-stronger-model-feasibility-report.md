# Host model OCR mạnh hơn có đáng không — và một lỗi tôi tự gây ra

Ngày: 2026-08-20 | Áp dụng vào: `App_CheDong_PDF ver10.py`

## ĐÍNH CHÍNH: 2/3 số lỗi là do tôi, không phải do scan

Báo cáo trước tôi kết luận "lỗi nằm ở pixel gốc, đổi engine không giải quyết được", dựa trên
việc cả 3 engine đều đọc `Casio` → `Caslo`. **Kết luận đó sai.**

`strip_lines()` có bước vá nét chữ dùng `MORPH_OPEN` kernel dọc **5px**. Khe sáng giữa dấu chấm
và thân chữ `i` chỉ ~3px, nên phép toán này **nuốt khe sáng, dính dấu chấm vào thân → chữ `i`
thành `l`**. Ảnh gốc có dấu chấm rõ:

```
GOC                    ->  C a s i o   (dau cham RO)
xoa ke, khong open     ->  C a s i o
xoa ke + MORPH_OPEN 5  ->  C a s l o   (dau cham bi nuot)
```

Và tôi đã đưa **đúng ảnh hỏng đó** cho VietOCR/PaddleOCR, nên "cả 3 engine cùng sai" chỉ chứng minh
cả 3 đều nhận cùng một ảnh hỏng — không chứng minh gì về giới hạn của scan.

**Sửa: kernel 5px → 3px.** Một dòng code, không thêm phụ thuộc.

| | Ô sai /192 | Đúng % | CER |
|---|---|---|---|
| Trước (kernel 5px) | 15 | 92.2% | 0.90% |
| **Sau (kernel 3px)** | **5** | **97.4%** | **0.11%** |

TP.pdf trang 1: **114/114 ô đúng tuyệt đối**. 21 trang không hồi quy.

## So lại 3 engine trên ảnh ĐÃ SỬA

| Engine | Ô sai /192 | Đúng % | CER | ms/ô |
|---|---|---|---|---|
| **Tesseract 5.4 `--oem 1`** | **5** | **97.4%** | **0.11%** | **16** |
| VietOCR vgg_seq2seq | 10 | 94.8% | 0.51% | 31 |
| VietOCR vgg_transformer | 25 | 87.0% | 1.16% | 58 |
| PaddleOCR latin_PP-OCRv5 | 51 | 73.4% | 1.75% | 93 |

(Bảng cũ 15/29/31/66/69 lỗi đo trên ảnh hỏng — bỏ.)

## Hai engine BÙ TRỪ nhau hoàn toàn

- VietOCR đọc đúng **5/5** ô Tesseract sai (`Appte`→`Apple`, `toại`→`loại`).
- Tesseract đọc đúng **9/10** ô VietOCR sai.
- **0 ô cả hai cùng sai** → trần lý thuyết nếu trọng tài hoàn hảo = **192/192**.

Nhưng **trọng tài tự động không đạt được trần đó**:

| Luật trọng tài | Tổng sai /192 |
|---|---|
| Luôn tin Tesseract | **5** |
| Chọn theo độ tự tin cao hơn | 5 |
| Dùng VietOCR khi conf Tesseract < 85 (hoặc < 90) | 5 |
| Luôn tin VietOCR | 10 |

Lý do: **độ tự tin không phân biệt được**. Tesseract báo conf 90–96 ngay cả khi đọc sai
(`Appte` conf 94.0, `toại` conf 94.5); VietOCR báo prob thấp hơn ngay cả khi đọc đúng.

VietOCR còn có kiểu lỗi riêng nguy hiểm hơn — **bịa thêm ký tự cuối từ**:
`Midea`→`Mideal`, `Oppo`→`Oppos`, `Realme`→`Realmen`, `Samsung`→`Samsung 1`, `Sharp`→`Sharps`,
`Laptop`→`Laptod`. Dùng nó thay Tesseract là tệ hơn.

## Điều DUY NHẤT chạy 2 engine mang lại: phát hiện ô đáng ngờ

| | |
|---|---|
| Hai engine đồng ý | 177/192 (92%) — **sai 0 ô** |
| Hai engine bất đồng | 15/192 (8%) — **chứa 100% số lỗi** |

Sự đồng thuận là tín hiệu đúng/sai hoàn hảo trên bộ dữ liệu này. Có thể dùng để **đánh dấu
"⚠ cần kiểm tra"** cho 15 ô đó trong màn Xem trước, thay vì bắt người dùng đọc cả 192 ô.

## Vì sao KHÔNG host model lớn (Qwen2.5-VL, dots.ocr, InternVL...)

Phần cứng máy này: **i7-14700, 32GB RAM, KHÔNG có GPU rời** (Intel UHD 770 tích hợp).
VLM 3–7B chạy CPU sẽ mất vài phút/trang. VietOCR (~200MB, 31ms/ô CPU) đã là cỡ hợp lý nhất
cho máy không GPU — và nó đã thua Tesseract.

## 5 lỗi còn lại: nguyên nhân và tác động

Cả 5 đều là `l → t`: `Apple`→`Appte` (×3), `loại`→`toại` (×2), chỉ ở MWG.pdf.
Đã kiểm ảnh gốc/đã xóa kẻ/hiện tại: **pixel giống hệt nhau** ⇒ không phải lỗi tiền xử lý.
Nguyên nhân là **kiểu chữ**: font trong MWG.pdf có chữ `l` chân cong sang phải, giống `t`.

**Tác động: 0.** Cả 5 vẫn khớp từ khóa qua bộ so mờ — không dòng nào bị lọt khi lọc.

## Khuyến nghị

Giữ Tesseract một mình. Bản sửa kernel 3px đã đưa độ chính xác lên 97.4% ô / CER 0.11% miễn phí.
Thêm VietOCR chỉ đáng nếu bạn muốn tính năng **đánh dấu ô đáng ngờ** trong Xem trước
(chi phí: ~700MB phụ thuộc torch, +31ms/ô).

## Câu hỏi chưa giải quyết
1. Có muốn thêm tính năng "⚠ cần kiểm tra" (chạy VietOCR song song, đánh dấu ô 2 engine bất đồng)?
   Đây là giá trị thực duy nhất của engine thứ hai.
2. Dọn `%LOCALAPPDATA%\ocrb` (~2GB) và `%LOCALAPPDATA%\tessdata_best` (27MB)?
3. Gói `vie` trên máy chạy app thật đã có chưa?
