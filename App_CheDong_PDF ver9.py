# -*- coding: utf-8 -*-
"""
==============================================================================
  APP CHE DÒNG TRÊN PDF ĐÃ KÝ  (giữ nguyên con dấu & chữ ký)
------------------------------------------------------------------------------
  Mục đích: từ file PDF biên bản đã ký (scan), CHE tất cả các dòng trong bảng,
  CHỈ ĐỂ LẠI các dòng khớp từ khóa (theo Hãng và/hoặc Nhóm hàng).
  Con dấu (mộc đỏ), chữ ký, tiêu đề, khung bảng đều được GIỮ NGUYÊN.

  Tính năng:
   - Nhập nhiều file PDF cùng lúc.
   - Nhập nhiều từ khóa, cách nhau bằng dấu phẩy (vd Hãng: "Apple, Samsung").
   - Xem trước & tích chọn tay từng dòng (bù các dòng OCR đọc sót).
   - Che kiểu "trắng" (che kín) hoặc "làm mờ".
   - Xử lý hàng loạt tất cả file với cùng từ khóa.

  Cài thư viện:
      pip install pymupdf opencv-python numpy pytesseract
  Cần Tesseract (đã cài, có gói 'vie'; 'eng' mặc định luôn có). KHÔNG cần Poppler.
==============================================================================
"""
import os, re, unicodedata, difflib, threading, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import numpy as np
    import cv2
    import pymupdf
    import pytesseract
    from pytesseract import Output
    LIBS_OK = True
    LIB_ERR = ""
except Exception as e:
    LIBS_OK = False
    LIB_ERR = str(e)

# Đường dẫn Tesseract (điền tay nếu app không tự tìm thấy)
TESSERACT_PATH = r""   # vd: r"C:\Program Files\Tesseract-OCR\tesseract.exe"

DPI = 300


# ============================ TIỆN ÍCH ========================================
def norm(s):
    s = str(s).replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())   # bỏ ký tự lạ do OCR (| ! ( ) ...)
    return re.sub(r"\s+", " ", s).strip()


def setup_tesseract():
    import shutil
    for p in (TESSERACT_PATH,
              shutil.which("tesseract"),
              r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")):
        if p and os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p
            return p
    return None


# ============================ ENGINE =========================================
def render_page(page, dpi=DPI):
    pix = page.get_pixmap(dpi=dpi)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        return cv2.cvtColor(a, cv2.COLOR_RGBA2BGR)
    if pix.n == 1:
        return cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(a, cv2.COLOR_RGB2BGR)


def detect_grid(gray):
    bw = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                               cv2.THRESH_BINARY, 15, -2)
    H, W = bw.shape
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(10, W // 25), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(10, H // 40)))
    horiz = cv2.dilate(cv2.erode(bw, hk), hk)
    vert = cv2.dilate(cv2.erode(bw, vk), vk)

    def merge(idx, gap):
        if not idx:
            return []
        m = [idx[0]]
        for i in idx[1:]:
            if i - m[-1] > gap:
                m.append(i)
        return m

    hp = (horiz > 0).sum(axis=1); mx = hp.max()
    ys = merge([i for i, v in enumerate(hp) if v >= mx * 0.35], 10) if mx else []
    vp = (vert > 0).sum(axis=0); vmx = vp.max()
    xs = merge([i for i, v in enumerate(vp) if v >= vmx * 0.4], 8) if vmx else []

    grid = cv2.dilate(horiz | vert, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    cnts, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if cnts:
        x, y, w, h = cv2.boundingRect(max(cnts, key=cv2.contourArea))
        tleft, tright, top, bot = x, x + w, y, y + h
    else:
        tleft, tright = (xs[0] if xs else 0), (xs[-1] if xs else W - 1)
        top, bot = (ys[0] if ys else 0), (ys[-1] if ys else H - 1)
    return ys, xs, tleft, tright, top, bot


def col_ranges(xs, tleft):
    v = [x for x in xs if x >= tleft - 5]
    m = []
    for x in v:
        if m and x - m[-1] < 30:
            continue
        m.append(x)
    if len(m) >= 3:
        return (m[0], m[1]), (m[1], m[2])
    return (tleft, tleft + 440), (tleft + 440, tleft + 820)


def ocr_col(gray, x1, x2, y1, y2, lang, psm=6):
    strip = gray[y1:y2, x1:x2]
    if strip.size == 0:
        return []
    # CHỈ tăng tương phản khi ảnh in NHẠT (không có nét đậm) — tránh phá ảnh rõ
    if int(np.percentile(strip, 2)) > 120:
        lo, hi = np.percentile(strip, [25, 99])
        if hi - lo > 5:
            strip = np.clip((strip.astype(np.float32) - lo) * 255.0 / (hi - lo),
                            0, 255).astype(np.uint8)
    strip = cv2.resize(strip, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    d = pytesseract.image_to_data(strip, lang=lang, config=f"--psm {psm}",
                                  output_type=Output.DICT)
    out = []
    for i in range(len(d["text"])):
        t = d["text"][i].strip()
        try:
            c = int(d["conf"][i])
        except Exception:
            c = -1
        if t and c > 25:
            yc = y1 + (d["top"][i] + d["height"][i] / 2) / 2
            xc = x1 + (d["left"][i] + d["width"][i] / 2) / 2   # tọa độ X gốc
            out.append((yc, xc, t))
    return out


def ocr_cell(gray, x1, x2, y1, y2, lang):
    """OCR MỘT ô đơn (psm 7 - một dòng) — chính xác cho dòng mà OCR cả cột bỏ sót."""
    cell = gray[y1:y2, x1:x2]
    if cell.size == 0:
        return ""
    c2 = cv2.resize(cell, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    try:
        return pytesseract.image_to_string(c2, lang=lang, config="--psm 7").strip()
    except Exception:
        return ""


def split_rows(words, ys, split_x):
    """Gán chữ vào từng dòng và TÁCH thành Hãng (trái split_x) / Nhóm (phải)."""
    hang = [""] * (len(ys) - 1)
    nhom = [""] * (len(ys) - 1)
    for yc, xc, t in words:
        for r in range(len(ys) - 1):
            if ys[r] <= yc < ys[r + 1]:
                if xc < split_x:
                    hang[r] = (hang[r] + " " + t).strip()
                else:
                    nhom[r] = (nhom[r] + " " + t).strip()
                break
    return hang, nhom


def assign(words, ys):
    rows = [""] * (len(ys) - 1)
    for item in words:
        yc, t = (item[0], item[-1])
        for r in range(len(ys) - 1):
            if ys[r] <= yc < ys[r + 1]:
                rows[r] = (rows[r] + " " + t).strip()
                break
    return rows


def is_header(h, n):
    j = norm(h) + " " + norm(n)
    return "nhom hang" in j or norm(h) == "hang"


def is_total(h, n):
    if is_header(h, n):
        return False
    j = norm(h) + " " + norm(n)
    # Chỉ nhận dòng TỔNG thực sự; KHÔNG bắt chữ "tổng" lẻ (vd header "Tổng chi phí").
    return "grand total" in j or "tong cong" in j


def find_total_index(info):
    """Chỉ số dòng đọc được chữ 'Grand Total' (hoặc None)."""
    totals = [r for r, row in enumerate(info["rows"])
              if is_total(row["hang"], row["nhom"])]
    return max(totals) if totals else None


def _median_row_h(ys):
    if len(ys) < 2:
        return 40
    d = np.diff(ys)
    d = d[d > 5]
    return int(np.median(d)) if len(d) else 40


def page_has_total(info, H):
    """Trang này có dòng Grand Total không: đọc được chữ tổng, HOẶC là trang cuối
    section (bảng kết thúc sớm, phía dưới là chữ ký)."""
    if find_total_index(info) is not None:
        return True
    data_bot = max(info["bottom"], info["ys"][-1], info["rows"][-1]["y2"])
    return data_bot < H * 0.82


def blank_neutral(img):
    """Che an toàn: xóa mọi chữ/kẻ đen-xám (dữ liệu), GIỮ ink màu (mộc đỏ, chữ ký).
       Dùng cho trang không đọc được cấu trúc bảng, để không lộ dữ liệu."""
    b, g, r = img[:, :, 0].astype(int), img[:, :, 1].astype(int), img[:, :, 2].astype(int)
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = mx - mn
    gray = (r + g + b) // 3
    neutral_text = (sat < 25) & (gray < 240)
    out = img.copy()
    out[neutral_text] = 255
    return out


def analyze_page(gray):
    ys, xs, tl, tr, top, bot = detect_grid(gray)
    if len(ys) < 2:
        return None
    # Ranh giới cột từ ĐƯỜNG KẺ DỌC: Hãng|Nhóm (split_x) và Nhóm|Số lượng (nhom_r).
    W = gray.shape[1]
    lines = []
    for x in sorted(xs):
        if -5 <= x <= tr + 5 and (not lines or x - lines[-1] > 30):
            lines.append(x)
    # Nếu mép trái bảng bị dò nhầm ra sát mép TRANG (bất thường) -> lấy đường kẻ đầu.
    if tl < 0.05 * W and lines:
        tl = int(lines[0])
    w = tr - tl
    internal = [x for x in lines if x > tl + 0.04 * w]     # bỏ mép trái nếu có
    if len(internal) >= 2:
        split_x, nhom_r = int(internal[0]), int(internal[1])
    elif len(internal) == 1:
        split_x = int(internal[0]); nhom_r = split_x + int(0.16 * w)
    else:                                                  # không có đường kẻ trong
        split_x = tl + int(0.16 * w); nhom_r = tl + int(0.30 * w)
    # kẹp trong khoảng hợp lý để tránh cột quá rộng/hẹp
    split_x = int(min(max(split_x, tl + 0.06 * w), tl + 0.26 * w))
    nhom_r = int(min(max(nhom_r, split_x + 0.08 * w), tl + 0.46 * w))
    # OCR RIÊNG: cột Hãng dùng 'eng' (tên hãng Latin), cột Nhóm dùng 'vie' (nhóm VN).
    hang = assign(ocr_col(gray, tl, split_x, ys[0], ys[-1], "eng", psm=4), ys)
    nhom = assign(ocr_col(gray, split_x, nhom_r, ys[0], ys[-1], "vie", psm=6), ys)
    # Dòng nào Hãng TRỐNG nhưng có Nhóm (dòng dữ liệu) -> OCR lại TỪNG Ô cho chắc.
    for r in range(len(ys) - 1):
        if not norm(hang[r]).strip() and norm(nhom[r]).strip():
            hang[r] = ocr_cell(gray, tl, split_x, ys[r], ys[r + 1], "eng")
    rows = []
    for r in range(len(ys) - 1):
        rows.append(dict(y1=ys[r], y2=ys[r + 1], hang=hang[r], nhom=nhom[r],
                         text=(hang[r] + " " + nhom[r]).strip()))
    # Trang ĐẦU section: phía trên bảng có TIÊU ĐỀ văn bản (nhiều mực). Trang tiếp
    # thì phía trên trống. Dùng để LUÔN giữ dòng tiêu đề bảng dù OCR header hỏng.
    above = gray[:max(1, top), :]
    is_start = (int((above < 120).sum()) / max(1, above.size)) > 0.004
    return dict(ys=ys, tleft=tl, tright=tr, top=top, bottom=bot,
                rows=rows, is_start=is_start)


def _hit(text, kws, thr):
    if not kws:
        return True
    nt = norm(text)
    words = nt.split()
    spans = list(words)
    spans += [" ".join(words[i:i + 2]) for i in range(len(words) - 1)]
    spans += [" ".join(words[i:i + 3]) for i in range(len(words) - 2)]
    if nt:
        spans.append(nt)
    for kw in kws:
        k = norm(kw)
        if not k:
            continue
        if k in nt:                       # khớp chuỗi con (trường hợp OCR sạch)
            return True
        for s in spans:                   # khớp mờ (chịu lỗi OCR), có cụm nhiều từ
            if difflib.SequenceMatcher(None, k, s).ratio() >= thr:
                return True
    return False


def match(h, n, hk, nk):
    # Hãng: đối chiếu cột Hãng (ngưỡng chặt). Nhóm: đối chiếu cột Nhóm (nới hơn vì
    # OCR tiếng Việt hay sai). Dự phòng khi tách lệch: xét thêm ở cột kia.
    hang_ok = _hit(h, hk, 0.80) or (bool(hk) and not norm(h).strip() and _hit(n, hk, 0.80))
    nhom_ok = _hit(n, nk, 0.74) or (bool(nk) and _hit(h, nk, 0.74))
    return hang_ok and nhom_ok


def apply_mask(img, info, keep_flags, style="white", xinset=3, keep_total=True):
    tl, tr = info["tleft"], info["tright"]
    H = img.shape[0]
    ys = info["ys"]
    # Khung bảng CHẮC: hợp nhất contour với các đường kẻ đã dò
    data_top = min(info["top"], ys[0])
    data_bot = max(info["bottom"], ys[-1], info["rows"][-1]["y2"])

    mask_rows = np.ones(H, dtype=bool)
    mask_rows[:data_top] = False
    mask_rows[data_bot:] = False
    for r, row in enumerate(info["rows"]):
        if keep_flags[r] or is_header(row["hang"], row["nhom"]):
            mask_rows[max(0, row["y1"]):min(H, row["y2"])] = False

    # ---- LUÔN giữ dòng TIÊU ĐỀ bảng ----
    # Trang đầu section: dòng đầu (row 0) chắc chắn là tiêu đề -> giữ dù OCR hỏng.
    if info.get("is_start") and info["rows"]:
        r0 = info["rows"][0]
        mask_rows[max(0, r0["y1"]):min(H, r0["y2"])] = False

    # ---- Giữ Grand Total (mặc định giữ; có thể tắt trong Xem trước) ----
    if keep_total:
        tot_idx = find_total_index(info)
        if tot_idx is not None:
            # Đọc được chữ tổng -> giữ từ nhãn tổng xuống hết đáy bảng.
            mask_rows[info["rows"][tot_idx]["y1"]:data_bot] = False
        elif data_bot < H * 0.82:
            # Trang cuối section, OCR không đọc chữ tổng: tìm ĐÁY MỰC THỰC (dòng
            # cuối cùng có chữ/số = Grand Total), rồi giữ ~1.5 dòng tính từ đáy đó.
            # Bỏ qua băng trống ở đáy; KHÔNG ôm dòng Hoàn tiền phía trên.
            gray = img[:, :, :3].mean(axis=2)
            xa0, xb0 = int(tl + xinset), int(tr - xinset)
            seg = gray[data_top:data_bot, xa0:xb0]
            med = _median_row_h(ys)
            if seg.size:
                rowink = (seg < 120).sum(axis=1)
                thr = max(3, int(0.04 * rowink.max()))
                nz = np.where(rowink >= thr)[0]
                if len(nz):
                    eff_bot = data_top + int(nz[-1]) + 3
                    gt_top = max(data_top, eff_bot - int(1.5 * med))
                    mask_rows[gt_top:eff_bot] = False
                else:
                    mask_rows[max(data_top, data_bot - int(1.5 * med)):data_bot] = False

    xa, xb = int(tl + xinset), int(tr - xinset)
    idx = np.where(mask_rows)[0]
    if len(idx) == 0 or xb <= xa:
        return
    y0, y1 = idx[0], idx[-1] + 1
    reg = img[y0:y1, xa:xb]
    sub = mask_rows[y0:y1]
    b, g, r = reg[:, :, 0].astype(int), reg[:, :, 1].astype(int), reg[:, :, 2].astype(int)
    # Giữ mọi nét MỘC đỏ (kể cả đỏ nhạt/lem). Chữ đen xám có r≈g≈b nên vẫn bị xóa.
    is_red = (r - g > 12) & (r - b > 8) & (r > 60)
    keep = (~sub[:, None]) | is_red
    if style == "blur":
        k = max(9, ((xb - xa) // 15) | 1)
        rep = cv2.GaussianBlur(reg, (k, k), 0)
    else:
        rep = np.full_like(reg, 255)
    img[y0:y1, xa:xb] = np.where(keep[:, :, None], reg, rep)


def _rotate(img, k):
    k %= 4
    if k == 0:
        return img
    if k == 1:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if k == 2:
        return cv2.rotate(img, cv2.ROTATE_180)
    return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)


def _has_header(info):
    return bool(info) and any(is_header(r["hang"], r["nhom"]) for r in info["rows"])


def _ntext(info):
    if not info:
        return 0
    return sum(1 for r in info["rows"] if r["hang"].strip() or r["nhom"].strip())


def analyze_oriented(img):
    """Chọn hướng bằng ĐẾM ĐƯỜNG KẺ (không OCR). Chỉ xoay khi hướng xoay có
       nhiều đường kẻ hơn HẲN hướng gốc (tránh đường kẻ giả gây xoay nhầm)."""
    g0 = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    n0 = len(detect_grid(g0)[0])
    if n0 >= 20:                                  # đã chắc chắn là bảng dọc -> nhanh
        return analyze_page(g0), 0, img
    n1 = len(detect_grid(cv2.cvtColor(_rotate(img, 1), cv2.COLOR_BGR2GRAY))[0])
    n3 = len(detect_grid(cv2.cvtColor(_rotate(img, 3), cv2.COLOR_BGR2GRAY))[0])
    nr, kr = (n1, 1) if n1 >= n3 else (n3, 3)
    if nr > max(8, int(n0 * 1.5)):                # hướng xoay nhiều hơn HẲN -> xoay
        rimg = _rotate(img, kr)
        return analyze_page(cv2.cvtColor(rimg, cv2.COLOR_BGR2GRAY)), kr, rimg
    return analyze_page(g0), 0, img


def analyze_file(path, progress=None):
    """Trả về list các trang: {img (đã dựng đứng), info, rot, rw, rh}."""
    doc = pymupdf.open(path)
    pages = []
    for pno, page in enumerate(doc):
        if progress:
            progress(f"Đọc & OCR trang {pno + 1}/{len(doc)}...")
        img = render_page(page)
        info, rot, rimg = analyze_oriented(img)
        pages.append(dict(img=rimg, info=info, rot=rot,
                          rw=page.rect.width, rh=page.rect.height))
    doc.close()
    return pages


def generate_pdf(pages, out_path, keep_map, style="white"):
    """keep_map: dict (page_index, row_index)->bool. Thiếu key => che.
       Trả về danh sách trang KHÔNG đọc được bảng (chưa che)."""
    out = pymupdf.open()
    unparsed = []
    for pno, pg in enumerate(pages):
        img = pg["img"].copy()
        info = pg["info"]
        if info:
            flags = []
            for r, row in enumerate(info["rows"]):
                if is_header(row["hang"], row["nhom"]):
                    flags.append(True)
                else:
                    flags.append(bool(keep_map.get((pno, r), False)))
            apply_mask(img, info, flags, style,
                       keep_total=bool(keep_map.get((pno, "TOTAL"), True)))
        else:
            img = blank_neutral(img)   # che an toàn, không để lộ dữ liệu
            unparsed.append(pno + 1)
        img = _rotate(img, (4 - pg["rot"]) % 4)   # xoay ảnh về hướng gốc của trang
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        npage = out.new_page(width=pg["rw"], height=pg["rh"])
        npage.insert_image(pymupdf.Rect(0, 0, pg["rw"], pg["rh"]),
                           stream=buf.tobytes())
    out.save(out_path, deflate=True, garbage=3)
    out.close()
    return unparsed


def parse_keywords(s):
    return [x.strip() for x in str(s).split(",") if x.strip()]


# ============================ GIAO DIỆN ======================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Che dòng trên PDF đã ký — giữ con dấu & chữ ký")
        self.geometry("900x600")
        self.files = []            # danh sách đường dẫn PDF
        self.analyzed = {}         # path -> pages (cache sau khi phân tích)
        self._build()
        if not LIBS_OK:
            messagebox.showerror(
                "Thiếu thư viện",
                "Chưa cài đủ thư viện. Mở Command Prompt chạy:\n\n"
                "pip install pymupdf opencv-python numpy pytesseract\n\n"
                f"Chi tiết: {LIB_ERR}")
        else:
            setup_tesseract()

    def _build(self):
        top = ttk.Frame(self, padding=8); top.pack(fill="x")
        ttk.Button(top, text="➕ Thêm file PDF...", command=self.add_files).pack(side="left")
        ttk.Button(top, text="➖ Bỏ file chọn", command=self.remove_file).pack(side="left", padx=6)
        ttk.Button(top, text="🔧 Kiểm tra cài đặt", command=self.check_env).pack(side="left")

        body = ttk.Frame(self, padding=(8, 0)); body.pack(fill="both", expand=True)
        # Danh sách file
        left = ttk.LabelFrame(body, text="File PDF đã thêm", padding=6)
        left.pack(side="left", fill="both", expand=True)
        self.lst = tk.Listbox(left)
        self.lst.pack(fill="both", expand=True)

        # Bảng điều khiển
        right = ttk.LabelFrame(body, text="Từ khóa giữ lại", padding=8)
        right.pack(side="right", fill="y", padx=(8, 0))

        ttk.Label(right, text="Hãng (cách nhau dấu phẩy):").pack(anchor="w")
        self.ent_hang = ttk.Entry(right, width=32); self.ent_hang.pack(anchor="w", pady=(0, 8))
        ttk.Label(right, text="Nhóm hàng (tuỳ chọn):").pack(anchor="w")
        self.ent_nhom = ttk.Entry(right, width=32); self.ent_nhom.pack(anchor="w", pady=(0, 8))
        ttk.Label(right, text="Ví dụ Hãng: Apple, Samsung",
                  foreground="#888").pack(anchor="w", pady=(0, 8))

        ttk.Label(right, text="Kiểu che:").pack(anchor="w")
        self.style = tk.StringVar(value="white")
        ttk.Radiobutton(right, text="Che kín (trắng)", variable=self.style,
                        value="white").pack(anchor="w")
        ttk.Radiobutton(right, text="Làm mờ (blur)", variable=self.style,
                        value="blur").pack(anchor="w", pady=(0, 10))

        ttk.Button(right, text="👁 Xem trước & chỉnh (file đang chọn)",
                   command=self.preview).pack(fill="x", pady=3)
        ttk.Button(right, text="✅ Tạo PDF (file đang chọn)",
                   command=self.make_current).pack(fill="x", pady=3)
        ttk.Separator(right).pack(fill="x", pady=8)
        ttk.Button(right, text="⚡ Tạo PDF HÀNG LOẠT (tất cả file)",
                   command=self.make_all).pack(fill="x", pady=3)

        self.status = ttk.Label(self, text="Sẵn sàng.", relief="sunken", anchor="w")
        self.status.pack(fill="x")

    def set_status(self, m):
        self.status.config(text=m); self.update_idletasks()

    # ------------------------------------------------------------- file list
    def add_files(self):
        paths = filedialog.askopenfilenames(title="Chọn file PDF",
                                            filetypes=[("PDF", "*.pdf")])
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                self.lst.insert("end", os.path.basename(p))
        self.set_status(f"{len(self.files)} file trong danh sách.")

    def remove_file(self):
        sel = self.lst.curselection()
        if not sel:
            return
        i = sel[0]
        p = self.files.pop(i)
        self.analyzed.pop(p, None)
        self.lst.delete(i)

    def current_path(self):
        sel = self.lst.curselection()
        if not sel:
            if self.files:
                return self.files[0]
            return None
        return self.files[sel[0]]

    def check_env(self):
        import shutil
        lines = []
        lines.append(("[OK] " if LIBS_OK else "[THIẾU] ") +
                     "Thư viện Python (pymupdf, opencv, numpy, pytesseract)")
        if not LIBS_OK:
            lines.append("   -> pip install pymupdf opencv-python numpy pytesseract")
        tp = setup_tesseract() if LIBS_OK else None
        if tp:
            lines.append(f"[OK] Tesseract: {tp}")
            try:
                langs = pytesseract.get_languages(config="")
                lines.append(("[OK] " if "vie" in langs else "[THIẾU] ") + "Gói 'vie'")
                lines.append(("[OK] " if "eng" in langs else "[THIẾU] ") + "Gói 'eng'")
            except Exception:
                pass
        else:
            lines.append("[THIẾU] Tesseract (cài UB-Mannheim, tick Vietnamese)")
        messagebox.showinfo("Kiểm tra cài đặt", "\n".join(lines))

    # ------------------------------------------------------------- analyze
    def ensure_analyzed(self, path):
        if path in self.analyzed:
            return self.analyzed[path]
        pages = analyze_file(path, progress=self.set_status)
        self.analyzed[path] = pages
        return pages

    # ------------------------------------------------------------- preview
    def preview(self):
        if not LIBS_OK:
            return
        path = self.current_path()
        if not path:
            messagebox.showinfo("Chưa có file", "Hãy thêm và chọn 1 file PDF.")
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        self._run_bg(lambda: self._do_preview(path, hk, nk))

    def _do_preview(self, path, hk, nk):
        pages = self.ensure_analyzed(path)
        self.after(0, lambda: PreviewWindow(self, path, pages, hk, nk, self.style.get()))
        self.set_status("Xem trước sẵn sàng.")

    # ------------------------------------------------------------- generate
    def make_current(self):
        if not LIBS_OK:
            return
        path = self.current_path()
        if not path:
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        if not hk and not nk:
            if not messagebox.askyesno("Chưa có từ khóa",
                                       "Chưa nhập từ khóa nào -> sẽ che HẾT các dòng. Tiếp tục?"):
                return
        out = self._out_path(path, hk, nk)
        self._run_bg(lambda: self._gen_files([path], hk, nk, single_out=out))

    def make_all(self):
        if not LIBS_OK:
            return
        if not self.files:
            messagebox.showinfo("Chưa có file", "Hãy thêm file PDF.")
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        if not hk and not nk:
            messagebox.showinfo("Chưa có từ khóa", "Hãy nhập từ khóa (Hãng/Nhóm hàng).")
            return
        if not messagebox.askyesno(
                "Xử lý hàng loạt",
                f"Áp dụng từ khóa cho {len(self.files)} file?\n\n"
                "Lưu ý: chế độ hàng loạt dùng OCR tự động, nên KIỂM TRA lại "
                "vài file bằng 'Xem trước' để chắc không sót dòng."):
            return
        self._run_bg(lambda: self._gen_files(self.files, hk, nk))

    def _out_path(self, path, hk, nk):
        stem = os.path.splitext(path)[0]
        tag = "_".join(re.sub(r"\W+", "", norm(k)) for k in (hk + nk)) or "loc"
        return f"{stem}_{tag}.pdf"

    def _gen_files(self, paths, hk, nk, single_out=None):
        done = []
        warns = []
        for path in paths:
            self.set_status(f"Xử lý {os.path.basename(path)}...")
            pages = self.ensure_analyzed(path)
            keep_map = {}
            for pno, pg in enumerate(pages):
                if not pg["info"]:
                    continue
                for r, row in enumerate(pg["info"]["rows"]):
                    keep_map[(pno, r)] = match(row["hang"], row["nhom"], hk, nk)
                # Grand Total luôn giữ (cờ TOTAL mặc định True trong generate_pdf)
            out = single_out or self._out_path(path, hk, nk)
            bad = generate_pdf(pages, out, keep_map, self.style.get())
            done.append(out)
            if bad:
                warns.append(f"{os.path.basename(out)}: trang {bad}")
        msg = "Đã tạo:\n" + "\n".join(os.path.basename(d) for d in done)
        if warns:
            msg += ("\n\n⚠ Các trang sau KHÔNG đọc được cấu trúc bảng nên đã "
                    "CHE AN TOÀN toàn bộ chữ (vẫn giữ mộc & chữ ký). "
                    "Nếu trang đó có dữ liệu cần GIỮ, hãy xử lý riêng:\n"
                    + "\n".join(warns))
        self.after(0, lambda: messagebox.showwarning("Xong (có cảnh báo)", msg)
                   if warns else messagebox.showinfo("Xong", msg))
        self.set_status(f"Đã tạo {len(done)} file.")

    # ------------------------------------------------------------- bg thread
    def _run_bg(self, fn):
        def wrap():
            try:
                fn()
            except Exception as e:
                traceback.print_exc()
                self.after(0, lambda: messagebox.showerror("Lỗi", str(e)))
                self.set_status("Có lỗi xảy ra.")
        threading.Thread(target=wrap, daemon=True).start()


class PreviewWindow(tk.Toplevel):
    """Cửa sổ tích chọn từng dòng trước khi tạo PDF."""
    def __init__(self, master, path, pages, hk, nk, style):
        super().__init__(master)
        self.title("Xem trước & chỉnh — " + os.path.basename(path))
        self.geometry("640x640")
        self.path = path; self.pages = pages; self.style = style
        self.vars = {}   # (pno,r) -> BooleanVar

        top = ttk.Frame(self, padding=6); top.pack(fill="x")
        ttk.Label(top, text="☑ Tích = GIỮ hiển thị dòng.  ☐ Bỏ tích = CHE mờ.",
                  foreground="#060").pack(side="left")
        ttk.Button(top, text="Tạo PDF ▶", command=self.make).pack(side="right")

        cv = tk.Canvas(self, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        for pno, pg in enumerate(pages):
            if not pg["info"]:
                continue
            has_total = page_has_total(pg["info"], pg["img"].shape[0])
            ti = find_total_index(pg["info"])
            ttk.Label(inner, text=f"— Trang {pno + 1} —",
                      font=("", 10, "bold")).pack(anchor="w", pady=(8, 2))
            # Nút GIỮ GRAND TOTAL (tick sẵn) cho trang cuối section
            if has_total:
                tvar = tk.BooleanVar(value=True)
                self.vars[(pno, "TOTAL")] = tvar
                ttk.Checkbutton(
                    inner, variable=tvar,
                    text="◀ GIỮ dòng Grand Total của trang này (bỏ tick để che)"
                ).pack(anchor="w")
            for r, row in enumerate(pg["info"]["rows"]):
                if is_header(row["hang"], row["nhom"]):
                    continue
                if r == ti:               # dòng đọc được chữ tổng -> đã có nút riêng
                    continue
                if not (row["hang"].strip() or row["nhom"].strip()):
                    continue
                keep = match(row["hang"], row["nhom"], hk, nk)
                var = tk.BooleanVar(value=keep)   # True = GIỮ
                self.vars[(pno, r)] = var
                h = (row["hang"] or "").strip() or "·"
                n = (row["nhom"] or "").strip() or "·"
                txt = f"{h:14s} | {n}"
                txt = (txt[:64] + "…") if len(txt) > 64 else txt
                ttk.Checkbutton(inner, text=txt, variable=var).pack(anchor="w")

    def make(self):
        # var=True => GIỮ
        keep_map = {k: v.get() for k, v in self.vars.items()}
        out = os.path.splitext(self.path)[0] + "_loc.pdf"
        out = filedialog.asksaveasfilename(
            title="Lưu PDF kết quả", defaultextension=".pdf",
            initialfile=os.path.basename(out), filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        try:
            bad = generate_pdf(self.pages, out, keep_map, self.style)
        except Exception as e:
            messagebox.showerror("Lỗi", str(e)); return
        msg = f"Đã tạo:\n{out}"
        if bad:
            msg += ("\n\n⚠ Các trang KHÔNG đọc được cấu trúc bảng nên đã che "
                    f"an toàn toàn bộ chữ (giữ mộc & chữ ký): trang {bad}. "
                    "Nếu trang đó có dữ liệu cần giữ, hãy xử lý riêng.")
        messagebox.showinfo("Xong", msg)
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
