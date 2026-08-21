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
      pip install pymupdf opencv-python numpy pytesseract ttkbootstrap
  Cần Tesseract (đã cài, có gói 'vie'; 'eng' mặc định luôn có). KHÔNG cần Poppler.
==============================================================================
"""
import os, io, re, json, unicodedata, difflib, threading, traceback
import queue
import urllib.request
from concurrent.futures import ThreadPoolExecutor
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

# Số luồng phân tích chạy song song. Dùng LUỒNG chứ không phải tiến trình: gần
# 90% thời gian nằm trong Tesseract (tiến trình riêng) và OpenCV — cả hai đều
# nhả GIL, nên luồng song song thật. Đo trên Payoo 14 trang: 22.4s -> 4.0s.
MAX_WORKERS = min(12, max(1, (os.cpu_count() or 4)))

# Ngôn ngữ OCR — gán lại trong setup_tesseract() nếu máy thiếu gói 'vie'.
LANG_HANG = "vie+eng"
LANG_NHOM = "vie"
# oem 1 = chỉ dùng mạng LSTM. Mặc định (oem 3) cho phép rơi về engine cũ và
# engine cũ đọc sai nhiều hơn hẳn trên bảng scan này (8 ô sai -> 5 ô sai).
OEM = 1


# ============================ TIỆN ÍCH ========================================
def norm(s):
    s = str(s).replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())   # bỏ ký tự lạ do OCR (| ! ( ) ...)
    return re.sub(r"\s+", " ", s).strip()


import shutil as _shutil          # phai o cap module: nhanh sys.executable
import sys as _sys                # va ham chuyen cau hinh cu deu can toi


def _tesseract_kem_theo():
    """Bản Tesseract đóng gói kèm app, nếu có.

    Tìm quanh chính tệp đang chạy chứ không dựa vào thư mục làm việc: tiến trình
    này do app bật lên, thư mục làm việc là của app chứ không phải của nó.
    """
    goc = []
    try:
        goc.append(os.path.dirname(os.path.abspath(_sys.executable)))
    except Exception:
        pass
    goc.append(os.path.dirname(os.path.abspath(__file__)))
    for g in list(goc):
        goc.append(os.path.dirname(g))
    for g in goc:
        p = os.path.join(g, "tesseract", "tesseract.exe")
        if os.path.exists(p):
            return p
    return None


def _tro_toi_tessdata(exe):
    """Trỏ TESSDATA_PREFIX vào gói ngôn ngữ đi kèm nếu máy chưa có gói tiếng Việt."""
    kem = os.path.join(os.path.dirname(exe), "tessdata")
    if not os.path.exists(os.path.join(kem, "vie.traineddata")):
        return
    dang = os.environ.get("TESSDATA_PREFIX", "")
    if dang and os.path.exists(os.path.join(dang, "vie.traineddata")):
        return                      # máy đã có gói tiếng Việt riêng -> tôn trọng
    os.environ["TESSDATA_PREFIX"] = kem


def setup_tesseract():
    import shutil
    for p in (TESSERACT_PATH,
              _tesseract_kem_theo(),      # bản đi kèm được ưu tiên
              shutil.which("tesseract"),
              r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")):
        if p and os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p
            _tro_toi_tessdata(p)
            _pick_langs()
            return p
    return None


def _pick_langs():
    """Thiếu gói 'vie' thì lùi về 'eng' để app vẫn chạy thay vì lỗi."""
    global LANG_HANG, LANG_NHOM
    try:
        have = set(pytesseract.get_languages(config=""))
    except Exception:
        return
    if "vie" not in have:
        LANG_HANG = LANG_NHOM = "eng"


# ==================== DANH SÁCH CHUẨN & ÁNH XẠ ================================
# OCR đọc "Casio" thành "Caslo" là chuyện thường với ảnh scan ~225dpi. Thay vì đổi
# engine, ta đối chiếu chuỗi OCR với DANH SÁCH CHUẨN do người soạn (Google Sheet)
# rồi lấy mục giống nhất. Danh sách nằm trên Sheet nên thêm hãng mới KHÔNG phải
# phát hành lại app.
#
# Chỉ TẢI danh sách về. Không có dữ liệu nào trong PDF được gửi đi.

CATALOG_URL = ""          # URL Apps Script Web App; để trống = chỉ dùng bản đã lưu
_APPDIR = os.path.join(os.path.expanduser("~"), ".che_dong_pdf")
CATALOG_CACHE = os.path.join(_APPDIR, "danh-sach-chuan.json")
CONFIG_FILE = os.path.join(_APPDIR, "cau-hinh.json")

MAP_THR = 0.80            # điểm giống tối thiểu để chấp nhận sửa
MAP_MARGIN = 0.05         # phải hơn ứng viên nhì bấy nhiêu mới dám sửa
MAP_EDIT_DIV = 8   # 6 cho phep sua 2 ky tu voi ten 6 chu: Sheet thieu
                   # 'Realme' la OCR 'Realme' bi nan thanh 'Dreame' (0.833),
                   # loc Dreame se giu nham dong Realme. 8 chan duoc ca do
                   # ma van sua dung ca 8 ca lech that da do.          # số ký tự được phép sửa = 1 + độ_dài // MAP_EDIT_DIV
# Vì sao cần MARGIN: có những cặp hãng THẬT rất giống nhau — "Dreame" và "Realme"
# giống nhau 0.833, cao hơn cả ngưỡng. Chỉ dùng ngưỡng sẽ snap nhầm hãng này sang
# hãng kia. Bắt buộc phải bỏ xa ứng viên nhì thì mới dám sửa.
#
# Vì sao cần thêm GIỚI HẠN SỐ KÝ TỰ SỬA: tỷ lệ giống không phân biệt được "OCR đọc
# lệch 1 nét" với "đây là mục khác chưa có trong danh sách". "Bếp điện đôi" và
# "Bếp điện âm" giống nhau 0.783 nhưng là HAI nhóm hàng khác nhau — sửa nhầm sẽ
# làm lộ dòng khi lọc. Đếm số ký tự phải sửa thì tách được: lỗi OCR thường chỉ 1
# ký tự, còn mục khác thì lệch cả từ.

# Nhãn KHÔNG PHẢI tên hãng/nhóm — có sẵn để app dùng được ngay khi Sheet chưa khai.
SKIP_DEFAULT = ["Hãng", "Nhóm hàng", "Grand Total", "Tổng cộng", "Hoàn tiền"]


class Catalog:
    """Danh sách tên chuẩn cho cột Hãng và cột Nhóm hàng."""

    _next_rev = 0

    def __init__(self, hang=None, nhom=None, skip=None, source="chưa tải", url=""):
        Catalog._next_rev += 1
        self.rev = Catalog._next_rev   # số hiệu bản, dùng để phát hiện dữ liệu cũ
        self.url = (url or "").strip()
        self.source = source
        self.skip = [norm(x) for x in (skip or SKIP_DEFAULT) if str(x).strip()]
        self.hang = self._prep(hang)
        self.nhom = self._prep(nhom)

    @staticmethod
    def _prep(names):
        out, seen = [], set()
        for x in (names or []):
            x = str(x).strip()
            k = norm(x)
            if x and k and k not in seen:
                seen.add(k)
                out.append((x, k))
        return out

    def ready(self, col):
        return bool(self.hang if col == "hang" else self.nhom)

    def is_skip(self, txt):
        n = norm(txt)
        return bool(n) and n in self.skip

    @staticmethod
    def _edits(a, b):
        """Số ký tự phải sửa để biến a thành b (khoảng cách Levenshtein)."""
        if len(a) < len(b):
            a, b = b, a
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]

    def lookup(self, txt, col):
        """-> (tên chuẩn | None, điểm, điểm ứng viên nhì).

        None nghĩa là KHÔNG đủ tin cậy — giữ nguyên chuỗi OCR và đánh dấu để người
        dùng xem lại (thường là hãng mới chưa có trong Sheet).
        """
        names = self.hang if col == "hang" else self.nhom
        n = norm(txt)
        if not names or not n:
            return None, 0.0, 0.0
        best_s = second_s = 0.0
        best_name = None
        for raw, key in names:
            r = difflib.SequenceMatcher(None, n, key).ratio()
            if r > best_s:
                best_s, second_s, best_name = r, best_s, raw
            elif r > second_s:
                second_s = r
        if best_s >= 0.999:                       # khớp tuyệt đối
            return best_name, best_s, second_s
        if best_s < MAP_THR or best_s - second_s < MAP_MARGIN:
            return None, best_s, second_s
        key = norm(best_name)
        cap = 1 + max(len(n), len(key)) // MAP_EDIT_DIV
        if self._edits(n, key) > cap:             # lệch quá nhiều -> coi là mục mới
            return None, best_s, second_s
        return best_name, best_s, second_s


CATALOG = Catalog()       # rỗng cho tới khi tải được; app vẫn chạy bình thường


def _read_json(path):
    try:
        with io.open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _parse_catalog(data, source, url=""):
    """Nhận nhiều dạng trả về cho đỡ phụ thuộc script cụ thể."""
    if isinstance(data, list):                    # ["Acer", "Apple", ...]
        return Catalog(hang=data, source=source, url=url)
    if not isinstance(data, dict):
        return None
    low = {str(k).strip().lower(): v for k, v in data.items()}

    def pick(*keys):
        for k in keys:
            v = low.get(k)
            if isinstance(v, list):
                return v
        return None

    hang = pick("hang", "h\u00e3ng", "brands", "brand")
    nhom = pick("nhom", "nh\u00f3m", "nhom_hang", "groups", "group")
    skip = pick("bo_qua", "skip", "ignore")
    if hang is None and nhom is None:
        return None
    return Catalog(hang=hang, nhom=nhom, skip=skip, source=source,
                   url=url or str(low.get("_url", "")))


def _chan_doan_url(url, body):
    """Vì sao không lấy được danh sách — nói bằng thứ người dùng sửa được.

    App gọi URL bằng một lệnh GET trần, không mang theo tài khoản nào. Nên mọi
    trường hợp Google đòi đăng nhập đều trả về TRANG HTML chứ không phải dữ liệu,
    và `json.loads` sẽ báo "Expecting value: line 1 column 1" — người dùng đọc
    xong không biết phải sửa gì.
    """
    u = url.strip().lower()
    if "/edit" in u or "docs.google.com/spreadsheets" in u:
        return ("Đây là URL của Sheet, không phải của Apps Script. Cần URL dạng "
                "https://script.google.com/macros/s/.../exec — lấy ở bước Triển khai.")
    if u.endswith("/dev"):
        return ("URL kết thúc bằng /dev là bản thử, luôn đòi đăng nhập. Dùng URL "
                "kết thúc bằng /exec ở mục Triển khai.")
    if not u.endswith("/exec"):
        return "URL phải kết thúc bằng /exec. Lấy đúng 'URL ứng dụng web' ở bước Triển khai."
    low = (body or "")[:4000].lower()
    if "<html" in low or "<!doctype" in low:
        if "accounts.google.com" in low or "signin" in low or "đăng nhập" in low:
            return ("Google trả về trang đăng nhập. Vào Triển khai → sửa bản triển khai, "
                    "đặt 'Ai có quyền truy cập' = Bất kỳ ai, rồi Triển khai lại.")
        return ("Google trả về trang web chứ không phải dữ liệu — thường là do bản "
                "triển khai chưa đặt quyền 'Bất kỳ ai', hoặc script còn lỗi.")
    return ""


def fetch_catalog(url, timeout=10):
    """Tải danh sách từ Apps Script Web App. Ném lỗi để nơi gọi hiện thông báo."""
    goi_y = _chan_doan_url(url, "")
    if goi_y:
        raise ValueError(goi_y)
    req = urllib.request.Request(url, headers={"User-Agent": "CheDongPDF"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        data = json.loads(body)
    except ValueError:
        raise ValueError(_chan_doan_url(url, body) or
                         "Script không trả về dữ liệu JSON hợp lệ.")
    cat = _parse_catalog(data, "Google Sheet", url)
    if cat is None or not (cat.hang or cat.nhom):
        raise ValueError("Script chạy được nhưng danh sách rỗng — kiểm tra 3 tab "
                         "Hang / Nhom / BoQua đã có dữ liệu từ dòng 2 chưa.")
    return cat, body


def _khac_biet(cu, moi):
    """Mục có thêm / bị bỏ so với bản đã lưu trên máy -> (thêm, bỏ).

    So cả ba cột trong một danh sách chung: người dùng chỉ cần biết "Sheet có gì
    mới", không cần biết nó nằm ở tab nào.
    """
    if not isinstance(cu, dict):
        return [], []
    truoc = set()
    for k in ("hang", "nhom", "bo_qua"):
        truoc.update(str(x).strip() for x in (cu.get(k) or []) if str(x).strip())
    sau = set(x for x, _ in moi.hang) | set(x for x, _ in moi.nhom) | set(moi.skip)
    return sorted(sau - truoc), sorted(truoc - sau)


def load_catalog(url=None, use_cache=True):
    """Tải mới nếu có URL; hỏng mạng thì dùng bản đã lưu. -> (Catalog, thông báo)."""
    global CATALOG
    url = (url if url is not None else CATALOG_URL).strip()
    err = ""
    if url:
        try:
            cat, body = fetch_catalog(url)
            # So với bản đã lưu để biết Sheet có gì mới. Không có bước này thì mỗi
            # lần mở app chỉ thấy con số tổng, người thêm hãng mới không biết app
            # đã nhận được hay chưa.
            cu = _read_json(CATALOG_CACHE)
            if not (isinstance(cu, dict) and str(cu.get("_url", "")).strip() == url):
                cu = None
            them, bot = _khac_biet(cu, cat)
            try:
                # Lưu kèm URL nguồn: bản lưu của URL khác KHÔNG được dùng thay,
                # nếu không đổi Sheet mà mạng hỏng là app lặng lẽ dùng danh sách
                # của Sheet cũ và ánh xạ sai tên.
                os.makedirs(_APPDIR, exist_ok=True)
                blob = {"_url": url, "hang": [x for x, _ in cat.hang],
                        "nhom": [x for x, _ in cat.nhom], "bo_qua": list(cat.skip)}
                tmp = CATALOG_CACHE + ".tmp"
                with io.open(tmp, "w", encoding="utf-8") as f:
                    json.dump(blob, f, ensure_ascii=False)
                os.replace(tmp, CATALOG_CACHE)    # ghi đè nguyên khối, không nửa vời
            except Exception:
                pass                              # không lưu được thì vẫn dùng được
            CATALOG = cat
            # Nhớ URL ở cùng chỗ với bản danh sách: người dùng chỉ phải dán một
            # lần cho máy của mình, và không mất khi trình duyệt nhúng bị xoá dữ liệu.
            try:
                cfg = load_config()
                if cfg.get("catalog_url") != url:
                    cfg["catalog_url"] = url
                    save_config(cfg)
            except Exception:
                pass
            msg = "Đã tải %d hãng, %d nhóm từ Google Sheet." % (len(cat.hang), len(cat.nhom))
            if cu is None:
                msg += " Đã lưu về máy."
            elif them or bot:
                if them:
                    msg += " Mới thêm %d: %s%s." % (
                        len(them), ", ".join(them[:6]), " …" if len(them) > 6 else "")
                if bot:
                    msg += " Đã bỏ %d: %s%s." % (
                        len(bot), ", ".join(bot[:4]), " …" if len(bot) > 4 else "")
            else:
                msg += " Không có thay đổi so với bản trên máy."
            return cat, msg
        except Exception as e:
            err = str(e)
    if use_cache:
        raw = _read_json(CATALOG_CACHE)
        same = isinstance(raw, dict) and str(raw.get("_url", "")).strip() == url
        cat = _parse_catalog(raw, "bản lưu trên máy", url) if (raw and same) else None
        if raw and not same:
            err = (err + " | " if err else "") + \
                  "bản lưu trên máy là của URL khác nên không dùng"
        if cat:
            CATALOG = cat
            msg = "Dùng bản lưu trên máy: %d hãng, %d nhóm." % (len(cat.hang), len(cat.nhom))
            if err:
                msg += " (không tải được bản mới: %s)" % err
            return cat, msg
    CATALOG = Catalog()
    return CATALOG, ("Không tải được danh sách: %s" % err if err
                     else "Chưa cấu hình danh sách chuẩn — bỏ qua bước đối chiếu.")


def load_config():
    return _read_json(CONFIG_FILE) or {}


def save_config(cfg):
    try:
        os.makedirs(_APPDIR, exist_ok=True)
        with io.open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def apply_catalog(rows, catalog=None):
    """Đối chiếu từng dòng với danh sách chuẩn. Sửa tại chỗ, ghi lại dấu vết.

    Mỗi dòng được thêm: <cột>_raw (chuỗi OCR gốc), <cột>_fixed (đã sửa),
    <cột>_unknown (không khớp mục nào — nhiều khả năng là hãng/nhóm mới).
    Dòng tiêu đề, dòng tổng, dòng thiếu một cột đều BỎ QUA: chúng không phải dữ
    liệu nên đối chiếu chỉ sinh cảnh báo rác.
    """
    cat = catalog or CATALOG
    for row in rows:
        h, n = row.get("hang", ""), row.get("nhom", "")
        for col in ("hang", "nhom"):
            row[col + "_raw"] = row.get(col, "")
            row[col + "_fixed"] = False
            row[col + "_unknown"] = False
        if is_header(h, n) or is_total(h, n):
            continue
        if not (h.strip() and n.strip()):         # thiếu một cột -> không phải dòng dữ liệu
            continue
        for col in ("hang", "nhom"):
            txt = row[col]
            if not cat.ready(col) or cat.is_skip(txt):
                continue
            name, best, _ = cat.lookup(txt, col)
            if name is None:
                row[col + "_unknown"] = True
            elif name != txt:
                # So SÁT TỪNG KÝ TỰ, không so qua norm(): norm() bỏ dấu tiếng
                # Việt nên "Máy lanh" và "Máy lạnh" thành một, mà sai dấu lại
                # đúng là lỗi OCR hay gặp nhất — so qua norm() là bỏ sót hết.
                row[col] = name
                row[col + "_fixed"] = True
        row["text"] = (row["hang"] + " " + row["nhom"]).strip()
    return rows


def catalog_warnings(pages):
    """Gom chuỗi không khớp danh sách -> [(chuỗi, cột, số dòng)] để hiện cảnh báo."""
    seen = {}
    for pg in pages:
        info = pg.get("info") if isinstance(pg, dict) else None
        if not info:
            continue
        for row in info["rows"]:
            for col, label in (("hang", "Hãng"), ("nhom", "Nhóm hàng")):
                if row.get(col + "_unknown"):
                    k = (row.get(col + "_raw", "").strip(), label)
                    seen[k] = seen.get(k, 0) + 1
    return sorted(((t, c, n) for (t, c), n in seen.items()), key=lambda x: -x[2])


# ============================ ENGINE =========================================
def render_page(page, dpi=DPI):
    pix = page.get_pixmap(dpi=dpi)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        return cv2.cvtColor(a, cv2.COLOR_RGBA2BGR)
    if pix.n == 1:
        return cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(a, cv2.COLOR_RGB2BGR)


# ---- Xử lý ảnh trước OCR: xóa đường kẻ, dò ranh giới dòng theo từng cột ----
_JUNK = re.compile(r"^[^0-9A-Za-zÀ-ỹ]+$")


def clean_tok(t):
    """Bỏ token chỉ gồm ký tự rác do đường kẻ bảng sinh ra (| _ — · © #§ ...)."""
    t = t.strip(" |_-–—·•.,:;()[]{}©®#§~^*\"'`")
    return "" if (not t or _JUNK.match(t)) else t


def line_masks(gray, tol=2, hdiv=40, vdiv=45):
    """Mặt nạ đường kẻ ngang / dọc của bảng.

    Trang scan bị cong nên đường kẻ KHÔNG thẳng (lệch tới ~19px giữa hai mép,
    trong khi 1 dòng chỉ cao ~34px). Kernel dài kiểu cũ trượt khỏi đường kẻ
    nghiêng nên bỏ sót nửa dưới trang. Ở đây dùng kernel ngắn hơn và nở ảnh
    theo trục vuông góc `tol` px trước khi erode để bắt được cả kẻ nghiêng.
    """
    inv = cv2.adaptiveThreshold(~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                cv2.THRESH_BINARY, 15, -2)
    H, W = inv.shape
    kh = cv2.getStructuringElement(cv2.MORPH_RECT, (max(35, W // hdiv), 1))
    kv = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(35, H // vdiv)))
    pad_v = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 2 * tol + 1))
    pad_h = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * tol + 1, 1))
    horiz = cv2.dilate(cv2.erode(cv2.dilate(inv, pad_v), kh), kh)
    vert = cv2.dilate(cv2.erode(cv2.dilate(inv, pad_h), kv), kv)
    return _thin_only(horiz, 0), _thin_only(vert, 1)


def _thin_only(mask, axis, max_thick=12):
    """Bỏ các mảng DÀY khỏi mặt nạ đường kẻ.

    Dòng tô nền xám (Grand Total) cũng là một dải ngang liền mạch nên lọt vào
    mặt nạ, và xóa "đường kẻ" đó sẽ xóa luôn chữ trong dòng. Đường kẻ thật chỉ
    dày vài px, nền tô dày hàng chục px — lọc theo bề dày là tách được.

    Bề dày tính bằng diện tích chia chiều dài, KHÔNG dùng chiều cao khung bao:
    trang cong làm đường kẻ dài trôi lên xuống cả chục px nên khung bao của nó
    cũng cao như một dải tô, dùng khung bao sẽ xóa nhầm hết đường kẻ thật.
    """
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if n <= 1:
        return mask
    dim = cv2.CC_STAT_WIDTH if axis == 0 else cv2.CC_STAT_HEIGHT
    thick = [i for i in range(1, n)
             if stats[i, cv2.CC_STAT_AREA] / max(1, stats[i, dim]) > max_thick]
    if not thick:
        return mask
    out = mask.copy()
    for i in thick:
        out[lab == i] = 0
    return out


def strip_lines(gray):
    """Xóa đường kẻ bảng khỏi ảnh xám trước khi OCR.

    Tesseract coi đường kẻ là ký tự nên chữ ngắn ("Apple", "Dell") bị nát thành
    "|", "_", "·". Đây là bước quyết định độ chính xác.
    """
    horiz, vert = line_masks(gray)
    lines = cv2.dilate(horiz | vert,
                       cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    paper = int(np.percentile(gray, 92))          # màu nền giấy thực tế
    out = gray.copy()
    out[lines > 0] = max(paper, 200)
    # Nối lại nét dọc của chữ bị đường kẻ ngang cắt (erode làm tối khe sáng nhỏ).
    # Kernel cao 3px, KHÔNG được cao hơn: kernel 5px nuốt luôn khe sáng giữa dấu
    # chấm và thân chữ "i", biến mọi chữ i thành l (Casio->Caslo, Huawei->Huawel).
    return cv2.morphologyEx(out, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_RECT, (1, 3)))


def row_offsets(gray, clean, x1, x2, ys, step=9):
    """Ranh giới dòng chỉnh riêng cho dải cột [x1,x2] — chống trang cong/vênh.

    Trang scan cong nên cùng một đường kẻ lệch tới ~23px giữa hai cột, trong khi
    một dòng chỉ cao ~35px: dùng lưới chung thì chữ bị gán nhầm dòng hoặc cắt cụt.

    Hai bước:
    1) Bám đường kẻ của riêng cột theo kiểu TUẦN TỰ — độ lệch chỉ đổi chưa tới
       1px mỗi dòng nên mỗi dòng chỉ dò quanh độ lệch của dòng trước ±`step`.
       Dò độc lập từng dòng trong cửa sổ rộng sẽ bám nhầm đường kẻ kế bên khi độ
       lệch vượt nửa chiều cao dòng, làm lệch cả phần dưới bảng.
    2) Chạy lại với ba mốc xuất phát lệch nhau một dòng rồi chọn phương án CẮT
       VÀO CHỮ ÍT NHẤT. Khi đường kẻ đầu cột bị mất (trang cắt cụt ở mép), mốc
       xuất phát bám nhầm sang đường kẻ kế bên và lệch nguyên một dòng — chỉ có
       vị trí chữ mới phân định được phương án nào đúng.

    Số dòng giữ nguyên để chỉ số dòng vẫn khớp lưới dùng khi che.
    """
    ys = [int(y) for y in ys]
    x1, x2 = max(0, int(x1)), min(gray.shape[1], int(x2))
    if x2 - x1 < 40 or len(ys) < 3:
        return ys
    horiz, _ = line_masks(gray[:, x1:x2], hdiv=2)
    loc = _line_centers(horiz, axis=0, min_frac=0.5)
    if len(loc) < 3:
        return ys
    loc = np.asarray(loc)
    pitch = _median_row_h(ys)
    tol = max(6, pitch // 2 - 2)
    # Mực của riêng cột (ảnh đã xóa kẻ), chỉ trong phạm vi bảng -> để chấm điểm.
    ink = (clean[:, x1 + 3:max(x1 + 4, x2 - 3)] < 150).sum(axis=1).astype(np.int64)
    ink[:max(0, ys[0] - pitch)] = 0
    ink[min(len(ink), ys[-1] + 4):] = 0        # chặn chữ NGOÀI bảng (tên, chữ ký)

    def near(y, half):
        k = int(np.argmin(np.abs(loc - y)))
        d = int(loc[k]) - y
        return d if abs(d) <= half else None

    def track(off):
        out = []
        for y in ys:
            d = near(y + off, step)
            if d is not None:
                off += d
            out.append(y + off)
        for k in range(1, len(out)):               # đảm bảo tăng dần
            if out[k] <= out[k - 1]:
                out[k] = out[k - 1] + 1
        return out

    def score(bounds):
        """Ôm được nhiều chữ nhất, trừ nặng phần chữ bị ranh giới cắt qua.

        Ba phương án đều nằm trên đường kẻ THẬT nên chỉ khác nhau ở chỗ bắt đầu
        từ đường kẻ nào: phương án lệch một dòng sẽ bỏ rơi hẳn một dòng chữ ở
        đầu bảng và ôm thêm một dải trắng ở cuối.
        """
        inside = int(ink[max(0, bounds[0]):bounds[-1]].sum())
        cut = sum(int(ink[max(0, b - 3):b + 4].sum()) for b in bounds)
        return inside - 4 * cut

    seed = [d for d in (near(y, tol) for y in ys[:5]) if d is not None]
    base = int(np.median(seed)) if seed else 0
    best, best_score = None, None
    for off in (base, base - pitch, base + pitch):   # base trước: hòa điểm thì giữ base
        cand = track(off)
        sc = score(cand)
        if best_score is None or sc > best_score:
            best, best_score = cand, sc
    return best


def fit_scale(ys, target=88.0):
    """Hệ số phóng to sao cho chiều cao 1 dòng ~88px — vùng Tesseract đọc tốt nhất."""
    h = _median_row_h(ys)
    return float(min(4.0, max(1.5, target / max(8.0, float(h)))))


def _line_centers(mask, axis=0, min_frac=0.30):
    """Tâm của từng đường kẻ trong mặt nạ, mỗi đường kẻ đúng MỘT giá trị.

    Không dùng ngưỡng trên phép chiếu: đường kẻ cong/dày cho hai đỉnh cách nhau
    ~11px, sinh "dòng ma" cao 11px làm lệch chỉ số của toàn bộ phần dưới bảng.
    Mỗi đường kẻ là một thành phần liên thông nên lấy tâm của nó là đủ.
    `axis=0` cho đường ngang (trả về y), `axis=1` cho đường dọc (trả về x).
    """
    n, _, stats, cent = cv2.connectedComponentsWithStats(mask, 8)
    if n <= 1:
        return []
    dim = cv2.CC_STAT_WIDTH if axis == 0 else cv2.CC_STAT_HEIGHT
    span = [int(stats[i, dim]) for i in range(1, n)]
    if not span:
        return []
    lim = max(30.0, max(span) * min_frac)
    out = sorted(int(round(cent[i][1 - axis]))
                 for i in range(1, n) if stats[i, dim] >= lim)
    merged = []
    for v in out:                                  # gộp nốt các tâm sát nhau
        if merged and v - merged[-1] < 8:
            continue
        merged.append(v)
    return merged


def detect_grid(gray):
    """Dò lưới bảng: ranh giới dòng (ys), đường kẻ dọc (xs) và khung bảng."""
    horiz, vert = line_masks(gray)
    H, W = gray.shape
    ys = _line_centers(horiz, axis=0)
    xs = _line_centers(vert, axis=1)

    # Khung bảng lấy từ chính ĐƯỜNG KẺ. Dùng contour thì một vết bẩn ở lề bị nối
    # vào lưới sẽ kéo mép bảng lệch hàng trăm px, làm lệch luôn ranh giới cột.
    if len(xs) >= 2 and len(ys) >= 2:
        return ys, xs, int(xs[0]), int(xs[-1]), int(ys[0]), int(ys[-1])
    grid = cv2.dilate(horiz | vert, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    cnts, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if cnts:
        x, y, w, h = cv2.boundingRect(max(cnts, key=cv2.contourArea))
        tleft, tright, top, bot = x, x + w, y, y + h
    else:
        tleft, tright = (xs[0] if xs else 0), (xs[-1] if xs else W - 1)
        top, bot = (ys[0] if ys else 0), (ys[-1] if ys else H - 1)
    return ys, xs, tleft, tright, top, bot


PAD = 16          # lề trắng thêm quanh mẩu ảnh gửi cho Tesseract


def _prep(strip, scale, binarize=False):
    """Chuẩn hóa 1 mẩu ảnh trước khi đưa vào Tesseract.

    Nhị phân hóa PHẢI làm trước khi thêm lề: lề trắng chiếm diện tích lớn sẽ kéo
    ngưỡng Otsu lệch hẳn, biến ô có nền tô xám (dòng Grand Total) thành đen đặc.
    """
    if int(np.percentile(strip, 2)) > 120:        # chỉ kéo tương phản khi in nhạt
        lo, hi = np.percentile(strip, [25, 99])
        if hi - lo > 5:
            strip = np.clip((strip.astype(np.float32) - lo) * 255.0 / (hi - lo),
                            0, 255).astype(np.uint8)
    strip = cv2.resize(strip, None, fx=scale, fy=scale,
                       interpolation=cv2.INTER_CUBIC)
    if binarize:
        strip = cv2.threshold(strip, 0, 255,
                              cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    # Viền trắng: Tesseract cần lề, thiếu lề thì bỏ sót chữ sát mép ô.
    return cv2.copyMakeBorder(strip, PAD, PAD, PAD, PAD,
                              cv2.BORDER_CONSTANT, value=255)


def ocr_col(gray, x1, x2, y1, y2, lang, psm=6, scale=2.0, conf_min=12):
    """OCR cả một cột. Ảnh đưa vào PHẢI đã xóa đường kẻ (strip_lines)."""
    strip = gray[y1:y2, x1:x2]
    if strip.size == 0:
        return []
    d = pytesseract.image_to_data(_prep(strip, scale), lang=lang,
                                  config=f"--psm {psm} --oem {OEM}",
                                  output_type=Output.DICT)
    out = []
    for i in range(len(d["text"])):
        t = clean_tok(d["text"][i])
        if not t:
            continue
        try:
            c = int(d["conf"][i])
        except Exception:
            c = -1
        if c < conf_min:
            continue
        yc = y1 + (d["top"][i] - PAD + d["height"][i] / 2) / scale
        xc = x1 + (d["left"][i] - PAD + d["width"][i] / 2) / scale
        out.append((yc, xc, t))
    return out


def ocr_cell(gray, x1, x2, y1, y2, lang, psm=7, scale=3.0):
    """OCR MỘT ô đơn — dùng lại cho dòng mà OCR cả cột đọc sót.

    Thụt vào 3px mỗi phía để không dính đường kẻ còn sót, và bỏ qua ô gần như
    trắng (Otsu trên ô trắng sinh nhiễu -> ra ký tự rác).
    """
    y1, y2 = int(y1) + 3, int(y2) - 3
    x1, x2 = int(x1) + 3, int(x2) - 3
    if y2 - y1 < 6 or x2 - x1 < 6:
        return ""
    cell = gray[y1:y2, x1:x2]
    if cell.size == 0 or (cell < 150).sum() < 12:      # ô trống thật -> khỏi OCR
        return ""
    c2 = _prep(cell, scale, binarize=True)
    try:
        raw = pytesseract.image_to_string(c2, lang=lang,
                                          config=f"--psm {psm} --oem {OEM}")
    except Exception:
        return ""
    toks = [clean_tok(t) for t in raw.split()]
    return " ".join(t for t in toks if t)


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
    """Dong TIEU DE bang.

    So NGUYEN CHUOI, khong do chuoi con: luat cu ("nhom hang" nam trong
    chuoi) nhan nham mot dong du lieu that nhu Sunhouse | "Nhom hang gia
    dung" la tieu de, ma tieu de thi duoc tu dong giu -- tuc la de lo dung
    dong phai che.
    """
    a, b = norm(h).strip(), norm(n).strip()
    if a == "hang" and b.startswith("nhom hang"):
        return True
    j = (a + " " + b).strip()
    return difflib.SequenceMatcher(None, j, "hang nhom hang").ratio() >= 0.85


def is_total(h, n):
    if is_header(h, n):
        return False
    j = (norm(h) + " " + norm(n)).strip()
    # So NGUYEN CHUOI voi nhan tong. Luat cu do chuoi con nen mot dong du
    # lieu that ten "Tong Cong ty May 10" bi coi la dong tong va DUOC TU
    # DONG GIU. Van khop mo vi dong tong co nen to xam, OCR hay ra "Grend".
    return any(difflib.SequenceMatcher(None, j, k).ratio() >= 0.85
               for k in ("grand total", "tong cong", "tong cong chi phi"))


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
    """Che TOAN TRANG -- dung cho trang khong doc duoc cau truc bang.

    Ban truoc chi xoa muc xam-den it bao hoa, nen chu IN MAU va chu xam
    nhat (gray >= 240) van con nguyen va doc duoc, trong khi giao dien lai
    noi voi nguoi dung la "da che an toan toan bo chu". Trang khong doc
    duoc cau truc la trang ta khong biet gi ve no -- phai xoa sach.

    Ngoai le duy nhat: muc do nam trong vung da xac nhan la con dau.
    """
    out = np.full_like(img, 255)
    zone = stamp_zone(img, 34)      # 34px: chieu cao dai dong thuong gap o 300dpi
    if zone is not None:
        giu = (_red_ink(img) & zone) > 0
        out[giu] = img[giu]
    return out


def analyze_page(gray, catalog=None):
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
    # ---- Xóa đường kẻ bảng TRƯỚC khi OCR (bước quyết định độ chính xác) ----
    clean = strip_lines(gray)
    scale = fit_scale(ys)
    # Ranh giới dòng dò riêng cho từng cột -> chống trang scan bị cong/vênh.
    ys_h = row_offsets(gray, clean, tl, split_x, ys)
    ys_n = row_offsets(gray, clean, split_x, nhom_r, ys)
    # OCR RIÊNG: cột Hãng có cả tên Latin lẫn tiếng Việt (Hòa Phát, Sunhouse...).
    # Không thụt lề trái: chữ nằm sát đường kẻ, thụt vào là mất luôn ký tự đầu.
    hang = assign(ocr_col(clean, tl, split_x, ys_h[0], ys_h[-1],
                          LANG_HANG, psm=6, scale=scale), ys_h)
    nhom = assign(ocr_col(clean, split_x, nhom_r, ys_n[0], ys_n[-1],
                          LANG_NHOM, psm=6, scale=scale), ys_n)
    # Dòng nào đọc sót -> OCR lại TỪNG Ô (psm 7) cho chắc.
    for r in range(len(ys) - 1):
        if not norm(hang[r]).strip():
            hang[r] = ocr_cell(clean, tl, split_x, ys_h[r], ys_h[r + 1], LANG_HANG)
        if not norm(nhom[r]).strip():
            nhom[r] = ocr_cell(clean, split_x, nhom_r, ys_n[r], ys_n[r + 1], LANG_NHOM)
    rows = []
    for r in range(len(ys) - 1):
        rows.append(dict(y1=ys[r], y2=ys[r + 1], hang=hang[r], nhom=nhom[r],
                         text=(hang[r] + " " + nhom[r]).strip()))
    apply_catalog(rows, catalog)  # đối chiếu danh sách chuẩn, sửa OCR đọc lệch
    # Ranh giới dòng riêng cho TỪNG cột. Trang cong nên một "dòng" không phải là
    # dải ngang thẳng: che theo lưới chung sẽ để lọt mép chữ của dòng bên cạnh.
    cuts = [tl] + [int(x) for x in sorted(xs) if tl + 20 < x < tr - 20] + [tr]
    segs = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 12:
            continue
        if (a, b) == (tl, split_x):
            seg_ys = ys_h
        elif (a, b) == (split_x, nhom_r):
            seg_ys = ys_n
        else:
            seg_ys = row_offsets(gray, clean, a, b, ys)
        segs.append((a, b, seg_ys))
    # Trang ĐẦU section: phía trên bảng có TIÊU ĐỀ văn bản (nhiều mực). Trang tiếp
    # thì phía trên trống. Dùng để LUÔN giữ dòng tiêu đề bảng dù OCR header hỏng.
    above = gray[:max(1, top), :]
    is_start = (int((above < 120).sum()) / max(1, above.size)) > 0.004
    return dict(ys=ys, tleft=tl, tright=tr, top=top, bottom=bot,
                rows=rows, is_start=is_start, segs=segs)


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
    # Dự phòng chéo cột CHỈ khi ô của chính cột đó trống (OCR tách lệch). Trước
    # đây cột Nhóm không có điều kiện này nên từ khóa Nhóm="Apple" khớp luôn với
    # cột Hãng và GIỮ NHẦM dòng Apple|Laptop — tức là để lộ dòng đáng lẽ phải che.
    # Khong co TIEU CHI NAO thi khong giu gi ca. Truoc day tra ve True, nen
    # chay hang loat ma bo trong tu khoa se cho ra file gan nhu KHONG che --
    # trong khi hop thoai noi nguoc lai.
    if not hk and not nk:
        return False
    hang_ok = _hit(h, hk, 0.80) or (bool(hk) and not norm(h).strip()
                                    and _hit(n, hk, 0.80))
    nhom_ok = _hit(n, nk, 0.74) or (bool(nk) and not norm(n).strip()
                                    and _hit(h, nk, 0.74))
    return hang_ok and nhom_ok


def _last_inked_row(img, ys_seg, xa, xb, top, bot):
    """Chỉ số dải dòng CUỐI CÙNG còn mực trong khoảng [top,bot] của cột này.

    Dùng khi OCR không đọc được chữ "Grand Total": dòng cuối cùng còn mực chính
    là dòng tổng. Trả về chỉ số dòng để nơi gọi chỉ hở ĐÚNG dải dòng đó.
    """
    gray = img[:, :, :3].mean(axis=2)
    seg = gray[:, max(0, int(xa)):max(1, int(xb))]
    if seg.size == 0:
        return None
    ink = (seg < 120).sum(axis=1)
    thr = max(3, int(0.04 * ink.max())) if ink.max() else 3
    for r in range(len(ys_seg) - 2, -1, -1):
        y1, y2 = ys_seg[r], ys_seg[r + 1]
        if y2 <= top or y1 >= bot:
            continue
        if int(ink[max(0, y1):min(len(ink), y2)].sum()) >= thr:
            return r
    return None


def _mask_rows(img, info, keep_flags, ys_seg, xa, xb, keep_total):
    """Các dải y CẦN CHE trong một cột, tính theo ranh giới dòng của chính cột đó."""
    H = img.shape[0]
    data_top = min(info["top"], ys_seg[0])
    data_bot = max(info["bottom"], ys_seg[-1])

    mask_rows = np.ones(H, dtype=bool)
    mask_rows[:data_top] = False
    mask_rows[data_bot:] = False
    for r, row in enumerate(info["rows"]):
        if keep_flags[r] or is_header(row["hang"], row["nhom"]):
            mask_rows[max(0, ys_seg[r]):min(H, ys_seg[r + 1])] = False

    # KHONG con tu giu dong dau chi vi phia tren trang co nhieu muc: mep tren
    # bang do lech mot dong la dong du lieu that duoc mien che. Tieu de chi
    # duoc giu khi is_header() nhan ra; nhan sot thi mat dong tieu de -- chi
    # kho doc, khong lo du lieu.

    # ---- Giữ Grand Total (mặc định giữ; có thể tắt trong Xem trước) ----
    # Chỉ hở ĐÚNG MỘT dải dòng. Bản trước hở "1.5 dòng tính từ đáy mực" nên trên
    # Payoo trang 6 nó ăn lem sang dòng "Hoàn tiền" phía trên và làm lộ số tiền
    # của một dòng đáng lẽ phải che.
    if keep_total:
        tot_idx = find_total_index(info)
        span_to_bottom = (tot_idx is not None
                          and tot_idx >= len(info["rows"]) - 2)
        # KHONG doan dong tong theo "dong cuoi con muc" nua: doan sai la ho
        # mot dong du lieu that, ma moi cot doan rieng nen co the ho cac dong
        # khac nhau o cac cot khac nhau. Doc duoc chu tong thi giu, khong thi che.
        if tot_idx is not None and 0 <= tot_idx < len(ys_seg) - 1:
            y1 = ys_seg[tot_idx]
            # Dòng tổng nằm ở cuối bảng -> hở tới đáy bảng cho trọn phần số;
            # nếu nó KHÔNG ở cuối thì chỉ hở đúng dải của nó, tránh lộ dòng khác.
            y2 = data_bot if span_to_bottom else min(ys_seg[tot_idx + 1], data_bot)
            mask_rows[max(data_top, y1):max(data_top, y2)] = False
    return mask_rows


def _red_ink(img):
    """Mặt nạ mực đỏ: con dấu, chữ ký đóng dấu — và cả chữ in màu."""
    b = img[:, :, 0].astype(int)
    g = img[:, :, 1].astype(int)
    r = img[:, :, 2].astype(int)
    return ((r - g > 12) & (r - b > 8) & (r > 60)).astype(np.uint8)


def stamp_zone(img, row_h):
    """Vùng CON DẤU — nơi duy nhất mực đỏ được phép sống sót khi che.

    Trước đây mọi pixel đỏ đều được giữ, nên một dòng chữ in màu nằm trong ô
    phải che vẫn còn đọc được nguyên vẹn: che theo màu thì không phân biệt
    được con dấu với chữ.

    Con dấu khác chữ ở chiều CAO. Đo trên chứng từ thật: dòng chữ đỏ và đường
    kẻ đỏ cao 12-33px, còn con dấu / chữ ký cao 113-448px (ảnh dựng 300dpi).

    Con dấu in lem thường vỡ thành nhiều mảnh rời rạc trải khắp 400px, nên
    không thể lấy một mảnh rồi nới ra một lần là xong — phải NỚI DẦN: mảnh nào
    chạm vùng đang có thì kéo vùng rộng ra theo, lặp tới khi không lớn thêm.

    Trả về None nếu trang không có con dấu — khi đó không giữ lại pixel đỏ nào.
    """
    red = _red_ink(img)
    if not red.any():
        return None
    H, W = red.shape
    # Nối nét: dấu in lem thường đứt thành nhiều mảnh rời.
    link = cv2.dilate(red, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(link, 8)
    if n <= 1:
        return None

    x0 = st[1:, cv2.CC_STAT_LEFT].astype(int)
    y0 = st[1:, cv2.CC_STAT_TOP].astype(int)
    ww = st[1:, cv2.CC_STAT_WIDTH].astype(int)
    hh = st[1:, cv2.CC_STAT_HEIGHT].astype(int)
    x1, y1 = x0 + ww, y0 + hh

    # Dòng chữ / đường kẻ: thấp mà dài. Không được để chúng kéo vùng dấu lan ra,
    # nếu không một dòng chữ đỏ cạnh con dấu sẽ nối tiếp sang dòng kế, cứ thế
    # ăn hết cả trang và mọi chữ màu lại sống sót như cũ.
    chu = (hh <= int(row_h * 1.3)) & (ww >= hh * 2.5)

    big = max(80, int(row_h * 2.5))
    pad = max(30, int(row_h))
    moc = (~chu) & (ww >= big) & (hh >= big)
    if not moc.any():
        return None

    # Nới dần theo khung bao: rẻ hơn nở ảnh nhiều lần (nở kernel 69x69 mất 240ms).
    rx0, ry0 = int(x0[moc].min()), int(y0[moc].min())
    rx1, ry1 = int(x1[moc].max()), int(y1[moc].max())
    lay = moc.copy()
    for _ in range(8):
        gx0, gy0, gx1, gy1 = rx0 - pad, ry0 - pad, rx1 + pad, ry1 + pad
        cham = (~chu) & (x1 > gx0) & (x0 < gx1) & (y1 > gy0) & (y0 < gy1)
        if not cham.any():
            break
        nx0, ny0 = int(x0[cham].min()), int(y0[cham].min())
        nx1, ny1 = int(x1[cham].max()), int(y1[cham].max())
        if (nx0, ny0, nx1, ny1) == (rx0, ry0, rx1, ry1):
            lay = cham
            break
        rx0, ry0, rx1, ry1 = nx0, ny0, nx1, ny1
        lay = cham

    # Chữ NẰM TRONG lòng dấu cũng phải giữ, dù nhìn như dòng chữ.
    trong = chu & (x0 >= rx0) & (x1 <= rx1) & (y0 >= ry0) & (y1 <= ry1)
    ids = np.nonzero(lay | trong)[0] + 1
    acc = np.isin(lab, ids).astype(np.uint8)

    # Tô đặc lòng dấu: chữ bên trong vòng tròn là cụm riêng, không tô thì mất.
    zone = np.zeros((H, W), np.uint8)
    cnts = cv2.findContours(acc, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    cv2.drawContours(zone, cnts, -1, 1, cv2.FILLED)
    return zone


def _stamp_ink_cached(img, info):
    """Mực đỏ NẰM TRONG vùng con dấu — tập pixel duy nhất được miễn che.

    Phải giao với mực đỏ chứ không lấy nguyên vùng: vùng dấu được tô đặc để giữ
    chữ trong lòng dấu, nếu lấy cả vùng thì chữ ĐEN nằm dưới con dấu cũng thoát.

    Dò cụm trên cả trang khá tốn thời gian nên tính một lần cho mỗi trang.
    """
    if "_stamp" not in info:
        zone = stamp_zone(img, _median_row_h(info.get("ys") or []))
        # Nén 1 bit/pixel: để nguyên thì mỗi trang giữ thêm 8.6MB trong bộ nhớ,
        # một file 14 trang cõng thêm 120MB chỉ để nhớ vài con dấu.
        info["_stamp"] = (None if zone is None
                          else np.packbits(_red_ink(img) & zone))
    packed = info["_stamp"]
    if packed is None:
        return None
    return np.unpackbits(packed, count=img.shape[0] * img.shape[1]).reshape(
        img.shape[0], img.shape[1])


def apply_mask(img, info, keep_flags, style="white", xinset=3, keep_total=True):
    """Che các dòng không được giữ, CHE RIÊNG TỪNG CỘT.

    Trang scan cong nên cùng một dòng nằm ở độ cao khác nhau giữa các cột (lệch
    tới ~23px). Che theo một lưới ngang chung sẽ để lọt mép trên/dưới chữ của
    dòng bên cạnh — đúng thứ mà app này phải giấu.
    """
    tl, tr = info["tleft"], info["tright"]
    segs = info.get("segs") or [(tl, tr, info["ys"])]
    stamp = _stamp_ink_cached(img, info)
    for k, (xa, xb, ys_seg) in enumerate(segs):
        xa = int(xa + xinset) if k == 0 else int(xa)
        xb = int(xb - xinset) if k == len(segs) - 1 else int(xb)
        if xb <= xa:
            continue
        mask_rows = _mask_rows(img, info, keep_flags, ys_seg, xa, xb, keep_total)
        idx = np.where(mask_rows)[0]
        if len(idx) == 0:
            continue
        y0, y1 = idx[0], idx[-1] + 1
        reg = img[y0:y1, xa:xb]
        sub = mask_rows[y0:y1]
        # Chỉ chừa mực đỏ NẰM TRONG vùng con dấu. Giữ theo màu thôi thì chữ in
        # màu trong ô bị che vẫn đọc được — đúng thứ app này phải giấu.
        if stamp is None:
            keep = ~sub[:, None]
        else:
            keep = (~sub[:, None]) | (stamp[y0:y1, xa:xb] > 0)
        if style == "blur":
            # Làm mờ phải PHÁ HẲN chữ. Bản trước dùng Gaussian với kernel tính
            # theo BỀ RỘNG CỘT, nên cột hẹp (Số lượng) hầu như không mờ và số
            # đọc được nguyên vẹn; cột rộng thì mờ nhưng vẫn đoán ra chữ.
            # Ở đây hạ mẫu theo CHIỀU CAO DÒNG rồi phóng lại bằng nội suy gần
            # nhất: mỗi chữ chỉ còn một hai ô màu, không khôi phục được.
            blk = max(6, _median_row_h(ys_seg) // 2)
            hh, ww = reg.shape[0], reg.shape[1]
            small = cv2.resize(reg, (max(1, ww // blk), max(1, hh // blk)),
                               interpolation=cv2.INTER_AREA)
            rep = cv2.resize(small, (ww, hh), interpolation=cv2.INTER_NEAREST)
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


def analyze_oriented(img, catalog=None):
    """Chọn hướng bằng ĐẾM ĐƯỜNG KẺ (không OCR). Chỉ xoay khi hướng xoay có
       nhiều đường kẻ hơn HẲN hướng gốc (tránh đường kẻ giả gây xoay nhầm)."""
    g0 = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    n0 = len(detect_grid(g0)[0])
    if n0 >= 20:                                  # đã chắc chắn là bảng dọc -> nhanh
        return analyze_page(g0, catalog), 0, img
    n1 = len(detect_grid(cv2.cvtColor(_rotate(img, 1), cv2.COLOR_BGR2GRAY))[0])
    n3 = len(detect_grid(cv2.cvtColor(_rotate(img, 3), cv2.COLOR_BGR2GRAY))[0])
    nr, kr = (n1, 1) if n1 >= n3 else (n3, 3)
    if nr > max(8, int(n0 * 1.5)):                # hướng xoay nhiều hơn HẲN -> xoay
        rimg = _rotate(img, kr)
        return (analyze_page(cv2.cvtColor(rimg, cv2.COLOR_BGR2GRAY), catalog),
                kr, rimg)
    return analyze_page(g0, catalog), 0, img


def analyze_file(path, progress=None, catalog=None, workers=None):
    """Trả về list các trang: {img (đã dựng đứng), info, rot, rw, rh}.

    Chốt MỘT bản danh sách chuẩn cho cả file: nếu đọc biến toàn cục ở từng trang
    thì một lần "Tải danh sách" xen giữa sẽ làm các trang trong cùng file được
    đối chiếu bằng hai danh sách khác nhau.
    """
    cat = catalog or CATALOG
    doc = pymupdf.open(path)
    n = len(doc)
    # Dựng ảnh tuần tự (nhanh, ~0.1s/trang) vì đối tượng Document của pymupdf
    # không an toàn khi nhiều luồng cùng đọc; phần OCR mới đem chạy song song.
    imgs, rects = [], []
    for pno, page in enumerate(doc):
        if progress:
            progress("Dựng ảnh trang %d/%d..." % (pno + 1, n))
        imgs.append(render_page(page))
        rects.append((page.rect.width, page.rect.height))
    doc.close()

    done, lock = [0], threading.Lock()

    def work(i):
        r = analyze_oriented(imgs[i], cat)
        if progress:
            with lock:
                done[0] += 1
                progress("Đọc & OCR trang %d/%d..." % (done[0], n))
        return r

    nw = max(1, min(workers or MAX_WORKERS, n))
    if nw > 1 and n > 1:
        with ThreadPoolExecutor(max_workers=nw) as ex:
            res = list(ex.map(work, range(n)))
    else:
        res = [work(i) for i in range(n)]

    return [dict(img=rimg, info=info, rot=rot, cat_rev=cat.rev,
                 rw=rects[i][0], rh=rects[i][1])
            for i, (info, rot, rimg) in enumerate(res)]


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
    # Ghi ra file tạm rồi mới đổi tên: tắt app giữa chừng thì file đích cũ vẫn
    # nguyên vẹn, không để lại một file PDF ghi dở.
    tmp = out_path + ".tmp"
    out.save(tmp, deflate=True, garbage=3)
    out.close()
    os.replace(tmp, out_path)
    return unparsed


def parse_keywords(s):
    return [x.strip() for x in str(s).split(",") if x.strip()]


# ============================ GIAO DIỆN ======================================
# Dùng ttkbootstrap nếu máy có (giao diện phẳng, hiện đại). Thiếu thì vẫn chạy
# bằng ttk thường — app không được chết chỉ vì thiếu thư viện trang trí.
try:
    import ttkbootstrap as tb
    W = tb
    HAS_TB = True
except Exception:
    W = ttk
    HAS_TB = False

THEME_SANG = "bootstrap-light"
THEME_TOI = "bootstrap-dark"
BASE_SCALING = 96.0 / 72.0        # hệ số Tk dùng ở màn hình thường 96 DPI

# Bộ icon dựng sẵn của Windows 10/11. Máy không có font này thì rơi về chữ,
# giao diện vẫn dùng được — không được để thiếu icon làm hỏng nút bấm.
ICON_FONT = "Segoe Fluent Icons"
ICONS = {
    "them": "\uE8E5",        # mo file
    "bo": "\uE738",          # bot
    "xoa": "\uE74D",         # thung rac
    "tim": "\uE721",         # kinh lup
    "tai": "\uE72C",         # tai lai
    "sang": "\uE706",        # mat troi
    "toi": "\uE708",         # mat trang
    "kiemtra": "\uE713",     # banh rang
    "xem": "\uE890",         # con mat
    "tao": "\uE74E",         # luu
    "loat": "\uE8F1",        # chong tai lieu
    "canhbao": "\uE7BA",     # canh bao
    "sua": "\uE8AC",         # da sua
    "loc": "\uE71C",         # pheu loc
    "file": "\uE8A5",        # tai lieu
    "giu": "\uE73E",         # dau tich
    "che": "\uE711",         # dau nhan
    "trang": "\uE7C3",       # trang giay
    "ok": "\uE930",          # hoan tat
}
_HAS_ICON_FONT = None


def icon(key, fallback=""):
    """Ký tự icon; trả về `fallback` nếu máy không có font icon."""
    return ICONS.get(key, fallback) if _HAS_ICON_FONT else fallback


def bs(style):
    """Trả kwargs bootstyle; rỗng khi chạy bằng ttk thường."""
    return {"bootstyle": style} if HAS_TB else {}


def ui_scale(root):
    """Hệ số phóng giao diện so với màn hình 96 DPI.

    Cỡ chữ trong Tk tính bằng point nên TỰ phóng theo DPI, nhưng `geometry()`
    lại tính bằng pixel. Không nhân theo hệ số này thì trên màn hình DPI cao
    cửa sổ vẫn bé bằng số pixel cũ trong khi chữ to gấp 2-3 lần, tràn bố cục.
    """
    ov = os.environ.get("CHEDONG_UI_SCALE", "").strip()
    if ov:                            # lối thoát khi Windows báo sai DPI
        try:
            k = float(ov)
            root.tk.call("tk", "scaling", BASE_SCALING * k)
            return k
        except Exception:
            pass
    try:
        sc = float(root.tk.call("tk", "scaling"))
    except Exception:
        sc = BASE_SCALING
    if not (0.5 <= sc <= 6.0):        # giá trị vô lý -> coi như màn hình thường
        sc = BASE_SCALING
    return sc / BASE_SCALING


def fit_window(win, w, h, k=1.0, margin=(40, 90)):
    """Đặt kích thước cửa sổ theo DPI nhưng không bao giờ vượt quá màn hình."""
    w, h = int(w * k), int(h * k)
    w = max(360, min(w, win.winfo_screenwidth() - margin[0]))
    h = max(320, min(h, win.winfo_screenheight() - margin[1]))
    win.geometry("%dx%d" % (w, h))
    return w, h


def wrap_to_width(label, pad=8):
    """Cho nhãn tự xuống dòng theo bề rộng THẬT của nó.

    Đặt `wraplength` bằng số pixel cố định sẽ sai ở màn hình DPI cao và sai khi
    người dùng kéo hẹp cửa sổ.
    """
    label.bind("<Configure>",
               lambda e, l=label: l.configure(wraplength=max(140, e.width - pad)))
    return label


def setup_fonts(root):
    """Segoe UI cho toàn app, kèm vài cỡ đặt tên dùng lại nhiều nơi.

    Cỡ chữ để ở đơn vị point để Tk tự phóng theo DPI màn hình.
    Phải GIỮ tham chiếu các đối tượng Font: thả ra là Tk xóa luôn font đã đặt tên.
    """
    global _HAS_ICON_FONT
    import tkinter.font as tkfont
    fams = set(tkfont.families(root))
    fam = "Segoe UI" if "Segoe UI" in fams else "Arial"
    _HAS_ICON_FONT = ICON_FONT in fams

    for name, size, weight in (("TkDefaultFont", 10, "normal"),
                               ("TkTextFont", 10, "normal"),
                               ("TkMenuFont", 10, "normal"),
                               ("TkHeadingFont", 10, "bold"),
                               ("TkTooltipFont", 9, "normal")):
        try:
            tkfont.nametofont(name).configure(family=fam, size=size, weight=weight)
        except Exception:
            pass
    root._fonts = [
        tkfont.Font(root, name="AppTitle", family=fam, size=16, weight="bold"),
        tkfont.Font(root, name="AppSub", family=fam, size=9),
        tkfont.Font(root, name="AppCard", family=fam, size=9, weight="bold"),
        tkfont.Font(root, name="AppSmall", family=fam, size=9),
        tkfont.Font(root, name="AppBig", family=fam, size=11, weight="bold"),
        tkfont.Font(root, name="AppIcon",
                    family=(ICON_FONT if _HAS_ICON_FONT else fam), size=11),
        tkfont.Font(root, name="AppIconBig",
                    family=(ICON_FONT if _HAS_ICON_FONT else fam), size=26),
        tkfont.Font(root, name="AppMark",
                    family=(ICON_FONT if _HAS_ICON_FONT else fam), size=17),
    ]


def _mix(a, b, t):
    """Trộn hai màu hex theo tỉ lệ t (0 = màu a, 1 = màu b)."""
    a, b = a.lstrip("#"), b.lstrip("#")
    if len(a) != 6 or len(b) != 6:
        return "#" + a
    return "#%02x%02x%02x" % tuple(
        int(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t)
        for i in (0, 2, 4))


def palette(win):
    """Màu lấy từ theme đang dùng, có sẵn giá trị thay thế khi chạy ttk thường."""
    if HAS_TB:
        c = win.winfo_toplevel().style.colors
        # KHÔNG dùng c.secondary làm màu chữ mờ: ở nhiều theme nó là màu nhấn
        # (one-light cho ra tím #851e83), chữ gợi ý sẽ chói. Trộn chữ với nền
        # mới ra xám trung tính, đúng ở cả nền sáng lẫn nền tối.
        return dict(bg=c.bg, fg=c.fg, muted=_mix(c.fg, c.bg, 0.45),
                    primary=c.primary, border=c.border, surface=c.light,
                    warn=c.warning, ok=c.success, danger=c.danger)
    return dict(bg="#ffffff", fg="#212529", muted="#7b7f83", primary="#0a58ca",
                border="#d6d6d6", surface="#eff0f2", warn="#c88a00",
                ok="#2e7d32", danger="#b02a37")


def paint(widget, **roles):
    """Ghi nhớ vai trò màu của một widget tk thuần để tô lại khi đổi theme.

    Widget ttk tự đổi màu theo theme, còn `tk.Frame` / `tk.Label` thì màu bị gán
    cứng lúc dựng. Ghi lại vai trò ("bg" -> màu nền của theme) rồi khi đổi theme
    chỉ cần duyệt cây widget và gán lại.
    """
    widget._roles = roles
    return widget


def restyle(root):
    """Tô lại toàn bộ widget tk thuần theo bảng màu của theme hiện tại."""
    p = palette(root)

    def walk(w):
        roles = getattr(w, "_roles", None)
        if roles:
            try:
                w.configure(**{opt: p[role] for opt, role in roles.items()})
            except Exception:
                pass
        for c in w.winfo_children():
            walk(c)

    walk(root)


def card(parent, title, icon_key=None, pad=12):
    """Khối cài đặt: viền mảnh 1px + tiêu đề nhỏ in đậm.

    Không dùng ttk.Labelframe vì viền chạm nổi của nó trông cũ; ở đây vẽ viền
    bằng một Frame nền màu viền, lồng Frame nền màu nội dung vào trong.
    """
    p = palette(parent)
    outer = paint(tk.Frame(parent, bg=p["border"]), bg="border")
    inner = paint(tk.Frame(outer, bg=p["bg"]), bg="bg")
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    head = paint(tk.Frame(inner, bg=p["bg"]), bg="bg")
    head.pack(fill="x", padx=pad, pady=(pad - 2, 0))
    if icon_key and _HAS_ICON_FONT:
        paint(tk.Label(head, text=icon(icon_key), font="AppIcon", bg=p["bg"],
                       fg=p["primary"]), bg="bg", fg="primary"
              ).pack(side="left", padx=(0, 7))
    paint(tk.Label(head, text=title.upper(), font="AppCard", bg=p["bg"],
                   fg=p["muted"]), bg="bg", fg="muted").pack(side="left")
    body = paint(tk.Frame(inner, bg=p["bg"]), bg="bg")
    body.pack(fill="both", expand=True, padx=pad, pady=(8, pad))
    outer.body = body
    return outer


def scroll_column(parent):
    """Cột cuộn dọc — để cửa sổ hẹp/DPI cao vẫn với tới hết phần cài đặt."""
    p = palette(parent)
    holder = paint(tk.Frame(parent, bg=p["bg"]), bg="bg")
    cv = tk.Canvas(holder, bg=p["bg"], highlightthickness=0, bd=0)
    paint(cv, bg="bg")
    sb = W.Scrollbar(holder, orient="vertical", command=cv.yview)
    inner = paint(tk.Frame(cv, bg=p["bg"]), bg="bg")
    wid = cv.create_window((0, 0), window=inner, anchor="nw")
    cv.configure(yscrollcommand=sb.set)
    cv.pack(side="left", fill="both", expand=True)

    def on_inner(_e=None):
        cv.configure(scrollregion=cv.bbox("all"))
        need = inner.winfo_reqheight() > cv.winfo_height()
        if need and not sb.winfo_ismapped():
            sb.pack(side="right", fill="y")
        elif not need and sb.winfo_ismapped():
            sb.pack_forget()

    inner.bind("<Configure>", on_inner)
    cv.bind("<Configure>", lambda e: (cv.itemconfigure(wid, width=e.width),
                                      on_inner()))
    cv.bind_all("<MouseWheel>",
                lambda e: cv.yview_scroll(-e.delta // 120, "units")
                if str(cv) in str(e.widget) or True else None, add="+")
    holder.body = inner
    return holder


_Base = W.Window if HAS_TB else tk.Tk


class App(_Base):
    def __init__(self):
        if HAS_TB:
            super().__init__(themename=THEME_SANG)
        else:
            super().__init__()
        self.title("Che dòng trên PDF đã ký — giữ con dấu & chữ ký")
        self.k = ui_scale(self)
        setup_fonts(self)

        self.files = []            # danh sách đường dẫn PDF
        self.analyzed = {}         # path -> pages (cache sau khi phân tích)
        self.cfg = load_config()
        self.dark = tk.BooleanVar(value=bool(self.cfg.get("dark")))
        self.mask_style = tk.StringVar(value=self.cfg.get("mask_style", "white"))
        self.busy = False
        self.jobs = 0              # số việc nền đang chạy
        self.uiq = queue.Queue()   # việc cần chạy trên luồng giao diện
        self.narrow = None         # đang ở bố cục một cột hay hai cột

        if HAS_TB and self.dark.get():
            self.style.theme_use(THEME_TOI)
        self._tune_style()
        w, h = fit_window(self, 1080, 700, self.k)
        self.minsize(int(560 * self.k), int(460 * self.k))
        self._build()
        self.ent_url.insert(0, self.cfg.get("catalog_url", ""))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._pump()               # vòng rút hàng đợi, tạo trên luồng giao diện
        threading.Thread(target=self._load_catalog_bg, daemon=True).start()

        if not LIBS_OK:
            messagebox.showerror(
                "Thiếu thư viện",
                "Chưa cài đủ thư viện. Mở Command Prompt chạy:\n\n"
                "pip install pymupdf opencv-python numpy pytesseract ttkbootstrap\n\n"
                f"Chi tiết: {LIB_ERR}")
        else:
            setup_tesseract()

    # ------------------------------------------- cầu nối luồng nền -> giao diện
    def _pump(self):
        """Rút hàng đợi và chạy trên luồng giao diện.

        Luồng nền TUYỆT ĐỐI không đụng widget: Tk không an toàn đa luồng, gọi
        thẳng sẽ ném "main thread is not in main loop" hoặc treo. Luồng nền chỉ
        bỏ việc vào hàng đợi, vòng này (chạy trên luồng chính) mới thực thi.
        """
        try:
            while True:
                fn = self.uiq.get_nowait()
                try:
                    fn()
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        try:
            self.after(60, self._pump)
        except Exception:
            pass                    # cửa sổ đã đóng

    def post(self, fn):
        """Nhờ luồng giao diện chạy fn. Gọi được từ bất kỳ luồng nào."""
        self.uiq.put(fn)

    def _on_close(self):
        if self.jobs and not messagebox.askyesno(
                "Đang xử lý",
                "Còn %d việc đang chạy. Thoát bây giờ có thể làm file PDF đang "
                "ghi bị hỏng.\n\nVẫn thoát?" % self.jobs):
            return
        self.destroy()

    def _tune_style(self):
        """Chiều cao dòng bảng theo cỡ chữ; mặc định của theme quá chật."""
        if not HAS_TB:
            return
        import tkinter.font as tkfont
        rh = int(tkfont.nametofont("TkDefaultFont").metrics("linespace") * 1.7)
        for st in ("Treeview", "primary.Treeview"):
            try:
                self.style.configure(st, rowheight=rh, borderwidth=0)
            except Exception:
                pass

    # --------------------------------------------------------------- dựng UI
    def _build(self):
        p = palette(self)
        self.configure(bg=p["bg"])
        self._build_header()
        self.body = paint(tk.Frame(self, bg=p["bg"]), bg="bg")
        self.body.pack(fill="both", expand=True, padx=18, pady=(4, 10))
        self.body.rowconfigure(0, weight=1)
        self._build_files(self.body)
        self._build_settings(self.body)
        self._build_actionbar()
        self.body.bind("<Configure>", self._relayout)
        self._relayout()

    def _relayout(self, _e=None):
        """Cửa sổ hẹp thì xếp một cột, rộng thì hai cột.

        Bố cục hai cột cứng sẽ bị bóp nát khi kéo hẹp hoặc ở màn hình DPI cao.
        """
        narrow = self.body.winfo_width() < int(880 * self.k)
        if narrow == self.narrow:
            return
        self.narrow = narrow
        if narrow:
            self.body.columnconfigure(0, weight=1, minsize=0)
            self.body.columnconfigure(1, weight=0, minsize=0)
            self.body.rowconfigure(1, weight=1)
            self.card_files.grid(row=0, column=0, sticky="nsew", padx=0,
                                 pady=(0, 12))
            self.col_set.grid(row=1, column=0, sticky="nsew")
        else:
            self.body.columnconfigure(0, weight=3, minsize=int(360 * self.k))
            self.body.columnconfigure(1, weight=2, minsize=int(320 * self.k))
            self.body.rowconfigure(1, weight=0)
            self.card_files.grid(row=0, column=0, sticky="nsew", padx=(0, 14),
                                 pady=0)
            self.col_set.grid(row=0, column=1, sticky="nsew")

    def _build_header(self):
        p = palette(self)
        head = paint(tk.Frame(self, bg=p["bg"]), bg="bg")
        head.pack(fill="x", padx=18, pady=(16, 10))

        mark = paint(tk.Label(head, text=icon("file", "PDF"), font="AppMark",
                              bg=p["primary"], fg="#ffffff"), bg="primary")
        mark.pack(side="left", padx=(0, 12), ipadx=8, ipady=5)

        col = paint(tk.Frame(head, bg=p["bg"]), bg="bg")
        col.pack(side="left")
        paint(tk.Label(col, text="Che dòng trên PDF đã ký", font="AppTitle",
                       bg=p["bg"], fg=p["fg"]), bg="bg", fg="fg").pack(anchor="w")
        paint(tk.Label(col, text="Giữ nguyên con dấu, chữ ký và khung bảng",
                       font="AppSub", bg=p["bg"], fg=p["muted"]),
              bg="bg", fg="muted").pack(anchor="w")

        right = paint(tk.Frame(head, bg=p["bg"]), bg="bg")
        right.pack(side="right")
        W.Button(right, text=" " + icon("kiemtra") + "  Kiểm tra cài đặt",
                 command=self.check_env, **bs("secondary-outline")
                 ).pack(side="right")
        self.btn_theme = W.Button(right, width=3, command=self._toggle_theme,
                                  **bs("secondary-outline"))
        self.btn_theme.pack(side="right", padx=(0, 6))
        self._sync_theme_btn()

    def _build_files(self, parent):
        p = palette(self)
        box = card(parent, "Tệp PDF", "file")
        self.card_files = box
        b = box.body
        b.rowconfigure(0, weight=1)
        b.columnconfigure(0, weight=1)

        holder = paint(tk.Frame(b, bg=p["bg"]), bg="bg")
        holder.grid(row=0, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)

        cols = ("pages", "state")
        self.tv_files = W.Treeview(holder, columns=cols, show="tree headings",
                                   selectmode="browse", height=8, **bs("primary"))
        self.tv_files.heading("#0", text="  Tên file", anchor="w")
        self.tv_files.heading("pages", text="Trang", anchor="center")
        self.tv_files.heading("state", text="Trạng thái", anchor="w")
        self.tv_files.column("#0", width=240, minwidth=150, anchor="w")
        self.tv_files.column("pages", width=64, anchor="center", stretch=False)
        self.tv_files.column("state", width=126, anchor="w", stretch=False)
        self.tv_files.grid(row=0, column=0, sticky="nsew")
        sb = W.Scrollbar(holder, orient="vertical", command=self.tv_files.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tv_files.configure(yscrollcommand=sb.set)
        self.tv_files.bind("<Double-1>", lambda e: self.preview())

        # Màn hình trống: hướng người dùng làm bước đầu tiên thay vì bảng rỗng
        self.empty = paint(tk.Frame(holder, bg=p["bg"]), bg="bg")
        paint(tk.Label(self.empty, text=icon("them", "+"), font="AppIconBig",
                       bg=p["bg"], fg=p["border"]), bg="bg", fg="border"
              ).pack(pady=(26, 8))
        paint(tk.Label(self.empty, text="Chưa có file nào", font="AppBig",
                       bg=p["bg"], fg=p["fg"]), bg="bg", fg="fg").pack()
        paint(tk.Label(self.empty, text="Thêm file PDF đã ký để bắt đầu",
                       font="AppSmall", bg=p["bg"], fg=p["muted"]),
              bg="bg", fg="muted").pack(pady=(2, 12))
        W.Button(self.empty, text=" " + icon("them") + "  Thêm file PDF...",
                 command=self.add_files, **bs("primary")).pack()

        bar = paint(tk.Frame(b, bg=p["bg"]), bg="bg")
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        W.Button(bar, text=" " + icon("them") + "  Thêm file",
                 command=self.add_files, **bs("primary-outline")).pack(side="left")
        W.Button(bar, text=" " + icon("bo") + "  Bỏ file",
                 command=self.remove_file, **bs("secondary-outline")
                 ).pack(side="left", padx=6)
        W.Button(bar, text=" " + icon("xoa") + "  Xóa hết",
                 command=self.clear_files, **bs("secondary-link")).pack(side="left")
        self.lbl_files = paint(tk.Label(bar, text="", font="AppSmall",
                                        bg=p["bg"], fg=p["muted"]),
                               bg="bg", fg="muted")
        self.lbl_files.pack(side="right")
        self._refresh_files()

    def _build_settings(self, parent):
        holder = scroll_column(parent)
        self.col_set = holder
        col = holder.body

        kw = card(col, "Từ khóa giữ lại", "giu")
        kw.pack(fill="x")
        self._field(kw.body, "Hãng", "ent_hang",
                    "Nhiều từ khóa cách nhau dấu phẩy — vd: Apple, Samsung")
        self._field(kw.body, "Nhóm hàng", "ent_nhom",
                    "Để trống = không lọc theo nhóm hàng", top=10)

        cat = card(col, "Danh sách chuẩn", "loat")
        cat.pack(fill="x", pady=(10, 0))
        self._field(cat.body, "URL Google Apps Script", "ent_url", None)
        row = paint(tk.Frame(cat.body, bg=palette(self)["bg"]), bg="bg")
        row.pack(fill="x", pady=(8, 0))
        W.Button(row, text=" " + icon("tai") + "  Tải danh sách",
                 command=self.reload_catalog, **bs("primary-outline")
                 ).pack(side="left")
        self.lbl_cat = paint(tk.Label(cat.body, text="Đang tải...", font="AppSmall",
                                      bg=palette(self)["bg"],
                                      fg=palette(self)["muted"],
                                      justify="left", anchor="w"), bg="bg")
        wrap_to_width(self.lbl_cat)
        self.lbl_cat.pack(fill="x", pady=(8, 0))

        st = card(col, "Kiểu che", "che")
        st.pack(fill="x", pady=(10, 0))
        W.Radiobutton(st.body, text="Che kín (trắng) — an toàn nhất",
                      variable=self.mask_style, value="white",
                      command=self._save_style, **bs("primary")).pack(anchor="w")
        W.Radiobutton(st.body, text="Ô vuông mờ (pixel hóa)",
                      variable=self.mask_style, value="blur",
                      command=self._save_style, **bs("primary")
                      ).pack(anchor="w", pady=(6, 0))

    def _field(self, parent, label, attr, hint, top=0):
        """Một ô nhập: nhãn đậm + ô + dòng gợi ý mờ."""
        p = palette(self)
        paint(tk.Label(parent, text=label, font="AppCard", bg=p["bg"], fg=p["fg"]),
              bg="bg", fg="fg").pack(anchor="w", pady=(top, 3))
        ent = W.Entry(parent)
        ent.pack(fill="x", ipady=2)
        setattr(self, attr, ent)
        if hint:
            h = paint(tk.Label(parent, text=hint, font="AppSmall", bg=p["bg"],
                               fg=p["muted"], justify="left", anchor="w"),
                      bg="bg", fg="muted")
            wrap_to_width(h)
            h.pack(fill="x", pady=(4, 0))

    def _build_actionbar(self):
        p = palette(self)
        paint(tk.Frame(self, bg=p["border"], height=1), bg="border").pack(fill="x")
        bar = paint(tk.Frame(self, bg=p["bg"]), bg="bg")
        bar.pack(fill="x", padx=18, pady=12)

        info = paint(tk.Frame(bar, bg=p["bg"]), bg="bg")
        info.pack(side="left", fill="x", expand=True)
        self.status = paint(tk.Label(info, text="Sẵn sàng.", font="AppSmall",
                                     bg=p["bg"], fg=p["muted"], anchor="w"),
                            bg="bg", fg="muted")
        self.status.pack(anchor="w", fill="x")
        self.prog = W.Progressbar(info, mode="indeterminate",
                                  **bs("primary-striped"))

        W.Button(bar, text=" " + icon("tao") + "  Tạo PDF", width=13,
                 command=self.make_current, **bs("primary")).pack(side="right")
        W.Button(bar, text=" " + icon("loat") + "  Tạo hàng loạt",
                 command=self.make_all, **bs("secondary-outline")
                 ).pack(side="right", padx=8)
        W.Button(bar, text=" " + icon("xem") + "  Xem trước & chỉnh",
                 command=self.preview, **bs("primary-outline")).pack(side="right")

    # ------------------------------------------------------------- tiện ích
    def _sync_theme_btn(self):
        toi = self.dark.get()
        self.btn_theme.config(text=icon("sang" if toi else "toi",
                                        "Sáng" if toi else "Tối"))

    def _toggle_theme(self):
        self.dark.set(not self.dark.get())
        if HAS_TB:
            self.style.theme_use(THEME_TOI if self.dark.get() else THEME_SANG)
        self._tune_style()
        restyle(self)
        self._sync_theme_btn()
        self._zebra(self.tv_files)
        self.cfg["dark"] = bool(self.dark.get())
        save_config(self.cfg)

    def _save_style(self):
        self.cfg["mask_style"] = self.mask_style.get()
        save_config(self.cfg)

    def set_status(self, m):
        """Đặt dòng trạng thái. Gọi được từ luồng nền."""
        if threading.current_thread() is threading.main_thread():
            self.status.config(text=m)
        else:
            self.post(lambda: self.status.config(text=m))

    def _set_busy(self, on):
        self.busy = on
        if on:
            self.prog.pack(anchor="w", fill="x", pady=(5, 0))
            self.prog.start(12)
        else:
            self.prog.stop()
            self.prog.pack_forget()

    @staticmethod
    def _zebra(tv):
        """Kẻ sọc xen kẽ cho dễ dò mắt theo hàng ngang."""
        p = palette(tv)
        tv.tag_configure("odd", background=p["surface"])
        tv.tag_configure("even", background=p["bg"])

    def _refresh_files(self):
        self.tv_files.delete(*self.tv_files.get_children())
        for i, path in enumerate(self.files):
            try:
                d = pymupdf.open(path); npage = str(len(d)); d.close()
            except Exception:
                npage = "?"
            done = path in self.analyzed
            self.tv_files.insert(
                "", "end", iid=str(i),
                text="  " + icon("file") + "  " + os.path.basename(path),
                values=(npage, ("Đã phân tích" if done else "Chưa phân tích")),
                tags=("odd" if i % 2 else "even",))
        self._zebra(self.tv_files)
        n = len(self.files)
        self.lbl_files.config(text="" if not n else "%d file" % n)
        if n:
            self.empty.place_forget()
            self.tv_files.selection_set("0")
        else:
            self.empty.place(relx=0.5, rely=0.40, anchor="center")
            self.empty.lift()

    # -------------------------------------------------------------- thao tác
    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="Chọn file PDF", filetypes=[("PDF", "*.pdf")])
        for p in paths:
            if p not in self.files:
                self.files.append(p)
        self._refresh_files()

    def remove_file(self):
        sel = self.tv_files.selection()
        if not sel:
            return
        i = int(sel[0])
        self.analyzed.pop(self.files[i], None)
        del self.files[i]
        self._refresh_files()

    def clear_files(self):
        self.files.clear()
        self.analyzed.clear()
        self._refresh_files()

    def current_path(self):
        sel = self.tv_files.selection()
        if not sel:
            messagebox.showinfo("Chưa chọn file", "Hãy chọn một file trong danh sách.")
            return None
        return self.files[int(sel[0])]

    def check_env(self):
        lines = []
        lines.append(("✔ " if LIBS_OK else "✘ ") +
                     "Thư viện Python (pymupdf, opencv, numpy, pytesseract)")
        if not LIBS_OK:
            lines.append("   -> pip install pymupdf opencv-python numpy pytesseract")
        lines.append(("✔ " if HAS_TB else "○ ") +
                     "ttkbootstrap (giao diện đẹp — không có vẫn chạy được)")
        if not HAS_TB:
            lines.append("   -> pip install ttkbootstrap")
        lines.append(("✔ " if _HAS_ICON_FONT else "○ ") +
                     "Font icon Segoe Fluent Icons (có sẵn trên Windows 10/11)")
        tp = setup_tesseract() if LIBS_OK else None
        if tp:
            lines.append("✔ Tesseract: " + tp)
            try:
                langs = pytesseract.get_languages(config="")
                lines.append(("✔ " if "vie" in langs else "✘ ") + "Gói tiếng Việt 'vie'")
                lines.append(("✔ " if "eng" in langs else "✘ ") + "Gói tiếng Anh 'eng'")
            except Exception:
                pass
        else:
            lines.append("✘ Tesseract (cài UB-Mannheim, nhớ tick Vietnamese)")
        cat = CATALOG
        lines.append(("✔ " if (cat.hang or cat.nhom) else "○ ") +
                     "Danh sách chuẩn: %d hãng, %d nhóm" % (len(cat.hang), len(cat.nhom)))
        messagebox.showinfo("Kiểm tra cài đặt", "\n".join(lines))

    def _load_catalog_bg(self, url=None):
        cat, msg = load_catalog(url if url is not None else
                                self.cfg.get("catalog_url", ""))
        ok = bool(cat.hang or cat.nhom)

        def show():
            p = palette(self)
            self.lbl_cat.config(
                text=(icon("ok", "✔") + "  " if ok else icon("canhbao", "○") + "  ") + msg,
                fg=(p["ok"] if ok else p["warn"]))
        self.post(show)

    def reload_catalog(self):
        """Tải lại danh sách và nhớ URL. Đổi danh sách thì phân tích lại từ đầu."""
        url = self.ent_url.get().strip()
        self.cfg["catalog_url"] = url
        save_config(self.cfg)
        self.analyzed.clear()        # kết quả cũ đối chiếu theo danh sách cũ
        self._refresh_files()
        self.lbl_cat.config(text="Đang tải...", fg=palette(self)["muted"])
        threading.Thread(target=self._load_catalog_bg, args=(url,),
                         daemon=True).start()

    # -------------------------------------------------------------- xử lý
    def ensure_analyzed(self, path):
        pages = self.analyzed.get(path)
        if pages is not None and pages and pages[0].get("cat_rev") == CATALOG.rev:
            return pages             # còn hợp lệ với danh sách chuẩn hiện tại
        pages = analyze_file(path, progress=self.set_status, catalog=CATALOG)
        self.analyzed[path] = pages
        self.post(self._refresh_files)
        return pages

    def _no_filter_ok(self, hk, nk):
        """Không nhập từ khóa nào = GIỮ HẾT. Phải hỏi lại cho chắc.

        Đây là app che dữ liệu: bấm Tạo PDF với ô từ khóa trống sẽ cho ra file
        y hệt bản gốc, mà người dùng lại tưởng là đã che.
        """
        if hk or nk:
            return True
        return messagebox.askyesno(
            "Chưa nhập từ khóa nào",
            "Cả hai ô từ khóa đang TRỐNG.\n\n"
            "File tạo ra sẽ GIỮ NGUYÊN TOÀN BỘ dữ liệu — không che dòng nào.\n\n"
            "Muốn che thì hãy nhập từ khóa, hoặc bấm 'Xem trước & chỉnh' để "
            "chọn tay từng dòng.\n\nVẫn tạo file không che?",
            icon="warning", default="no")

    def _catalog_ok(self, pages):
        """Cảnh báo phần app tự sửa / không nhận ra trước khi xuất thẳng.

        Đường tạo nhanh không đi qua màn Xem trước nên người dùng không thấy các
        dòng ✎ (app tự sửa) và ⚠ (không có trong danh sách chuẩn).
        """
        n_fix = sum(1 for pg in pages if pg["info"]
                    for r in pg["info"]["rows"]
                    if r.get("hang_fixed") or r.get("nhom_fixed"))
        warns = catalog_warnings(pages)
        if not (n_fix or warns):
            return True
        msg = []
        if n_fix:
            msg.append("• App đã tự sửa %d dòng theo danh sách chuẩn." % n_fix)
        if warns:
            top = ", ".join("%s (%d)" % (t, n) for t, c, n in warns[:5])
            msg.append("• %d mục chưa có trong danh sách chuẩn: %s%s"
                       % (len(warns), top,
                          " …" if len(warns) > 5 else ""))
        return messagebox.askyesno(
            "Nên xem lại trước khi tạo",
            "\n".join(msg) +
            "\n\nMục chưa có trong danh sách có thể bị lọc sai. Nên bấm "
            "'Xem trước & chỉnh' để soát các dòng ✎ và ⚠.\n\nVẫn tạo ngay?",
            icon="warning", default="no")

    def preview(self):
        path = self.current_path()
        if not path or self.busy:
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        style = self.mask_style.get()          # chốt trước khi sang luồng nền
        self._run_bg(lambda: self._do_preview(path, hk, nk, style))

    def _do_preview(self, path, hk, nk, style):
        pages = self.ensure_analyzed(path)
        self.post(lambda: PreviewWindow(self, path, pages, hk, nk, style))

    def make_current(self):
        path = self.current_path()
        if not path or self.busy:
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        if not self._no_filter_ok(hk, nk):
            return
        style = self.mask_style.get()
        out = filedialog.asksaveasfilename(
            title="Lưu PDF", defaultextension=".pdf",
            initialfile=os.path.basename(self._out_path(path, hk, nk)),
            filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        self._run_bg(lambda: self._gen_files([path], hk, nk, style, single_out=out))

    def make_all(self):
        if not self.files:
            messagebox.showinfo("Chưa có file", "Hãy thêm ít nhất một file PDF.")
            return
        if self.busy:
            return
        hk = parse_keywords(self.ent_hang.get())
        nk = parse_keywords(self.ent_nhom.get())
        if not self._no_filter_ok(hk, nk):
            return
        if not messagebox.askyesno(
                "Tạo hàng loạt",
                "Xử lý %d file với cùng bộ từ khóa?" % len(self.files)):
            return
        style = self.mask_style.get()
        self._run_bg(lambda: self._gen_files(list(self.files), hk, nk, style))

    def _out_path(self, path, hk, nk):
        base, _ = os.path.splitext(path)
        tag = "_".join(x.replace(" ", "") for x in (hk + nk)) or "loc"
        return "%s_%s.pdf" % (base, tag)

    def _gen_files(self, paths, hk, nk, style, single_out=None):
        done, warns, stop = [], [], []
        for path in paths:
            self.set_status("Đang xử lý %s..." % os.path.basename(path))
            pages = self.ensure_analyzed(path)
            ans = queue.Queue()          # hỏi người dùng trên luồng giao diện
            self.post(lambda pg=pages: ans.put(self._catalog_ok(pg)))
            if not ans.get():
                stop.append(os.path.basename(path))
                continue
            keep_map = {}
            for pno, pg in enumerate(pages):
                if not pg["info"]:
                    continue
                for r, row in enumerate(pg["info"]["rows"]):
                    keep_map[(pno, r)] = match(row["hang"], row["nhom"], hk, nk)
                # Grand Total luôn giữ (cờ TOTAL mặc định True trong generate_pdf)
            out = single_out or self._out_path(path, hk, nk)
            bad = generate_pdf(pages, out, keep_map, style)
            done.append(out)
            if bad:
                warns.append("%s: trang %s" % (os.path.basename(out), bad))
        if not done:
            self.set_status("Đã hủy.")
            return
        msg = "Đã tạo:\n" + "\n".join(os.path.basename(d) for d in done)
        if stop:
            msg += "\n\nĐã bỏ qua: " + ", ".join(stop)
        if warns:
            msg += ("\n\n⚠ Các trang sau KHÔNG đọc được cấu trúc bảng nên đã "
                    "CHE AN TOÀN toàn bộ chữ (vẫn giữ mộc & chữ ký). "
                    "Nếu trang đó có dữ liệu cần GIỮ, hãy xử lý riêng:\n"
                    + "\n".join(warns))
        self.post(lambda: messagebox.showwarning("Xong (có cảnh báo)", msg)
                  if warns else messagebox.showinfo("Xong", msg))
        self.set_status("Đã tạo %d file." % len(done))

    def _run_bg(self, fn):
        def wrap():
            try:
                fn()
            except Exception:
                traceback.print_exc()
                err = traceback.format_exc()
                self.post(lambda: messagebox.showerror("Lỗi", err))
            finally:
                self.jobs -= 1
                self.post(lambda: self._set_busy(False))
        self.jobs += 1
        self._set_busy(True)
        threading.Thread(target=wrap, daemon=True).start()


TICK, UNTICK = "\u2714", "\u2717"          # ✔ giữ / ✗ che


class PreviewWindow(W.Toplevel if HAS_TB else tk.Toplevel):
    """Bảng tích chọn từng dòng trước khi tạo PDF."""

    def __init__(self, master, path, pages, hk, nk, mask_style):
        super().__init__(master)
        self.title("Xem trước & chỉnh — " + os.path.basename(path))
        k = getattr(master, "k", 1.0)
        w, h = fit_window(self, 1020, 700, k)
        self.minsize(int(560 * k), int(420 * k))
        self.app = master
        self.path, self.pages, self.mask_style = path, pages, mask_style
        # Bản danh sách chuẩn lúc phân tích. Người dùng bấm "Tải danh sách" khi
        # cửa sổ này còn mở thì dữ liệu ở đây đã cũ, không được xuất file nữa.
        self.cat_rev = pages[0].get("cat_rev") if pages else None
        self.vars = {}          # (pno, r) hoặc (pno,"TOTAL") -> bool
        self.rows = {}          # iid -> (pno, key)
        self.parent = {}        # iid -> iid của dòng "Trang n"
        self.pages_iid = []     # iid các dòng "Trang n" theo đúng thứ tự
        self.hidden = []        # các dòng đang bị lọc ẩn

        p = palette(self)
        self.configure(bg=p["bg"])
        self._build_head()
        self._build_table()
        self._build_foot()
        self._fill(hk, nk)
        self._update_count()

    # ------------------------------------------------------------ dựng UI
    def _build_head(self):
        p = palette(self)
        head = tk.Frame(self, bg=p["bg"])
        head.pack(fill="x", padx=16, pady=(14, 8))
        left = tk.Frame(head, bg=p["bg"]); left.pack(side="left")
        tk.Label(left, text="Tích cột Giữ để chọn dòng cần GIỮ LẠI",
                 font="AppBig", bg=p["bg"], fg=p["fg"]).pack(anchor="w")
        tk.Label(left, text="%s giữ hiển thị   ·   %s sẽ bị che   ·   "
                            "bấm cột Giữ ở dòng Trang để chọn cả trang"
                            % (TICK, UNTICK),
                 font="AppSmall", bg=p["bg"], fg=p["muted"]).pack(anchor="w")
        self.lbl_count = tk.Label(head, text="", font="AppBig",
                                  bg=p["bg"], fg=p["primary"])
        self.lbl_count.pack(side="right")

        bar = tk.Frame(self, bg=p["bg"])
        bar.pack(fill="x", padx=16, pady=(0, 10))

        # Ô tìm: viền bao cả icon lẫn ô nhập cho liền khối
        sbox = tk.Frame(bar, bg=p["border"])
        sbox.pack(side="left")
        si = tk.Frame(sbox, bg=p["bg"]); si.pack(padx=1, pady=1)
        tk.Label(si, text=icon("tim", "Tìm"), font="AppIcon", bg=p["bg"],
                 fg=p["muted"]).pack(side="left", padx=(8, 4))
        self.q = tk.StringVar()
        tk.Entry(si, textvariable=self.q, width=22, bd=0, relief="flat",
                 bg=p["bg"], fg=p["fg"], insertbackground=p["fg"],
                 font="TkDefaultFont").pack(side="left", ipady=5, padx=(0, 8))
        self.q.trace_add("write", lambda *a: self._filter())

        self.only_warn = tk.BooleanVar(value=False)
        W.Checkbutton(bar, text="  Chỉ hiện dòng cần kiểm tra",
                      variable=self.only_warn, command=self._filter,
                      **bs("warning-round-toggle" if HAS_TB else "")
                      ).pack(side="left", padx=14)

        W.Button(bar, text="Bỏ chọn tất cả", command=lambda: self._set_all(False),
                 **bs("secondary-outline")).pack(side="right")
        W.Button(bar, text="Chọn tất cả", command=lambda: self._set_all(True),
                 **bs("secondary-outline")).pack(side="right", padx=6)

    def _build_table(self):
        p = palette(self)
        outer = tk.Frame(self, bg=p["border"])
        outer.pack(fill="both", expand=True, padx=16)
        wrap = tk.Frame(outer, bg=p["bg"])
        wrap.pack(fill="both", expand=True, padx=1, pady=1)

        cols = ("keep", "hang", "nhom", "note")
        self.tv = W.Treeview(wrap, columns=cols, show="tree headings",
                             selectmode="extended", **bs("primary"))
        self.tv.heading("#0", text="  Trang / dòng", anchor="w")
        self.tv.heading("keep", text="Giữ", anchor="center")
        self.tv.heading("hang", text="Hãng", anchor="w")
        self.tv.heading("nhom", text="Nhóm hàng", anchor="w")
        self.tv.heading("note", text="Ghi chú", anchor="w")
        self.tv.column("#0", width=118, minwidth=90, stretch=False)
        self.tv.column("keep", width=48, anchor="center", stretch=False)
        self.tv.column("hang", width=150, minwidth=100, stretch=False)
        self.tv.column("nhom", width=236, minwidth=140)
        self.tv.column("note", width=290, minwidth=120)
        self.tv.pack(side="left", fill="both", expand=True)
        sb = W.Scrollbar(wrap, orient="vertical", command=self.tv.yview)
        sb.pack(side="right", fill="y")
        self.tv.configure(yscrollcommand=sb.set)

        # Dòng SẼ BỊ CHE thì làm mờ đi. Trạng thái giữ/che là thứ quan trọng nhất
        # trên màn này nên nó chiếm màu chữ; dấu ⚠ nằm ở cột Ghi chú.
        self.tv.tag_configure("off", foreground=p["muted"])
        self.tv.tag_configure("warn", background=p["surface"])
        self.tv.tag_configure("total", font="AppCard")
        self.tv.tag_configure("page", font="AppCard", background=p["surface"])

        self.tv.bind("<Button-1>", self._on_click)
        self.tv.bind("<space>", lambda e: self._toggle_selected())
        self.tv.bind("<Return>", lambda e: self._toggle_selected())

    def _build_foot(self):
        p = palette(self)
        tk.Frame(self, bg=p["border"], height=1).pack(fill="x", pady=(12, 0))
        foot = tk.Frame(self, bg=p["bg"])
        foot.pack(fill="x", padx=16, pady=12)
        self.lbl_note = tk.Label(foot, text="", font="AppSmall", justify="left",
                                 bg=p["bg"], fg=p["muted"], anchor="w")
        wrap_to_width(self.lbl_note, pad=24)
        self.lbl_note.pack(side="left", fill="x", expand=True)
        W.Button(foot, text=" " + icon("tao") + "  Tạo PDF", command=self.make,
                 width=13, **bs("primary")).pack(side="right")

    # -------------------------------------------------------------- dữ liệu
    def _fill(self, hk, nk):
        n_fix = 0
        for pno, pg in enumerate(self.pages):
            info = pg["info"]
            if not info:
                continue
            pid = self.tv.insert("", "end", open=True, tags=("page",),
                                 text="  " + icon("trang") + "  Trang %d" % (pno + 1),
                                 values=(TICK, "", "", ""))
            self.pages_iid.append(pid)
            if page_has_total(info, pg["img"].shape[0]):
                self.vars[(pno, "TOTAL")] = tk.BooleanVar(value=True)
                iid = self.tv.insert(pid, "end", text="", tags=("total",),
                                     values=(TICK, "Grand Total", "",
                                             "Dòng tổng của trang"))
                self.rows[iid] = (pno, "TOTAL")
                self.parent[iid] = pid
            ti = find_total_index(info)
            for r, row in enumerate(info["rows"]):
                if is_header(row["hang"], row["nhom"]) or r == ti:
                    continue
                if not (row["hang"].strip() or row["nhom"].strip()):
                    continue
                keep = match(row["hang"], row["nhom"], hk, nk)
                self.vars[(pno, r)] = tk.BooleanVar(value=keep)
                note = ""
                warn = bool(row.get("hang_unknown") or row.get("nhom_unknown"))
                if warn:
                    note = icon("canhbao", "!") + "  chưa có trong danh sách chuẩn"
                elif row.get("hang_fixed") or row.get("nhom_fixed"):
                    n_fix += 1
                    raw = " / ".join(row.get(c + "_raw", "") for c in ("hang", "nhom")
                                     if row.get(c + "_fixed"))
                    note = icon("sua", "~") + "  OCR đọc: " + raw
                tags = ("warn",) if warn else ()
                if not keep:
                    tags = tags + ("off",)
                iid = self.tv.insert(pid, "end", text=str(r), tags=tags,
                                     values=(TICK if keep else UNTICK,
                                             row["hang"] or "·",
                                             row["nhom"] or "·", note))
                self.rows[iid] = (pno, r)
                self.parent[iid] = pid
            self._sync_page(pid)

        warns = catalog_warnings(self.pages)
        parts = []
        if n_fix:
            parts.append("%s  Đã sửa %d dòng theo danh sách chuẩn."
                         % (icon("sua", "~"), n_fix))
        if warns:
            txt = ", ".join("%s (%d)" % (t, n) for t, c, n in warns[:5])
            if len(warns) > 5:
                txt += " … +%d mục nữa" % (len(warns) - 5)
            parts.append("%s  Chưa có trong danh sách chuẩn: %s — nếu là hãng/nhóm "
                         "mới, thêm vào Google Sheet rồi bấm 'Tải danh sách'."
                         % (icon("canhbao", "!"), txt))
        self.lbl_note.config(text="   ".join(parts) or
                             "Mọi dòng đều khớp danh sách chuẩn.")

    # ----------------------------------------------------------- tương tác
    def _on_click(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid or self.tv.identify_column(ev.x) != "#1":
            return                           # chỉ cột "Giữ" mới bật/tắt
        if iid in self.rows:
            self._toggle(iid)
        else:                                # dòng Trang -> đổi cả trang
            self._set_page(iid, self.tv.set(iid, "keep") != TICK)
        self._update_count()
        return "break"

    def _set_page(self, pid, val):
        for k in self._kids(pid):
            self._set(k, val, sync=False)
        self._sync_page(pid)

    def _kids(self, pid):
        """Mọi dòng con của một trang, kể cả dòng đang bị lọc ẩn."""
        return [i for i in self.rows if self.parent.get(i) == pid]

    def _sync_page(self, pid):
        """Ô Giữ của dòng Trang: tích khi mọi dòng con đều được giữ."""
        kids = self._kids(pid)
        allon = bool(kids) and all(self.vars[self.rows[k]].get() for k in kids)
        self.tv.set(pid, "keep", TICK if allon else UNTICK)

    def _toggle_selected(self):
        for iid in self.tv.selection():
            if iid in self.rows:
                self._toggle(iid)
        self._update_count()

    def _toggle(self, iid):
        self._set(iid, not self.vars[self.rows[iid]].get())

    def _set(self, iid, val, sync=True):
        self.vars[self.rows[iid]].set(val)
        self.tv.set(iid, "keep", TICK if val else UNTICK)
        tags = tuple(t for t in self.tv.item(iid, "tags") if t != "off")
        self.tv.item(iid, tags=tags if val else tags + ("off",))
        if sync and iid in self.parent:
            self._sync_page(self.parent[iid])

    def _set_all(self, val):
        for iid in self.rows:
            self._set(iid, val, sync=False)
        for pid in self.pages_iid:
            self._sync_page(pid)
        self._update_count()

    def _update_count(self):
        keep = sum(1 for k, v in self.vars.items() if k[1] != "TOTAL" and v.get())
        tot = sum(1 for k in self.vars if k[1] != "TOTAL")
        self.lbl_count.config(text="Giữ %d / %d dòng" % (keep, tot))

    def _filter(self):
        """Lọc bảng bằng cách tháo/gắn lại dòng — giữ nguyên trạng thái tích."""
        q = norm(self.q.get())
        warn_only = self.only_warn.get()
        shown_total = 0
        for pid in self.pages_iid:
            shown = 0
            for iid in self._kids(pid):
                vals = self.tv.item(iid, "values")
                tags = self.tv.item(iid, "tags")
                text = norm(str(vals[1]) + " " + str(vals[2]))
                ok = (not q or q in text) and (not warn_only or "warn" in tags)
                if ok:
                    if iid in self.hidden:
                        self.tv.reattach(iid, pid, "end")
                        self.hidden.remove(iid)
                    shown += 1
                elif iid not in self.hidden:
                    self.tv.detach(iid)
                    self.hidden.append(iid)
            shown_total += shown
            self.tv.item(pid, open=bool(shown))
            if shown:                        # trang không còn dòng nào -> ẩn luôn
                if pid in self.hidden:
                    self.tv.reattach(pid, "", self.pages_iid.index(pid))
                    self.hidden.remove(pid)
            elif pid not in self.hidden:
                self.tv.detach(pid)
                self.hidden.append(pid)
        if q or warn_only:
            self.lbl_count.config(text="Hiện %d dòng khớp" % shown_total)
        else:
            self._update_count()

    def make(self):
        if self.cat_rev is not None and self.cat_rev != CATALOG.rev:
            messagebox.showwarning(
                "Danh sách chuẩn đã đổi",
                "Danh sách chuẩn đã được tải lại sau khi mở cửa sổ này, nên các "
                "dòng đang hiển thị được đối chiếu bằng danh sách CŨ.\n\n"
                "Hãy đóng cửa sổ này và bấm 'Xem trước & chỉnh' lại.")
            return
        out = filedialog.asksaveasfilename(
            title="Lưu PDF", defaultextension=".pdf",
            initialfile=os.path.splitext(os.path.basename(self.path))[0] + "_da_che.pdf",
            filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        keep_map = {k: v.get() for k, v in self.vars.items()}
        style, pages, app = self.mask_style, self.pages, self.app
        self.destroy()

        def work():
            # Chạy nền: che + mã hóa JPEG + ghi PDF mất vài giây, làm trên luồng
            # giao diện thì cả app đứng hình.
            app.set_status("Đang tạo PDF...")
            bad = generate_pdf(pages, out, keep_map, style)
            name = os.path.basename(out)
            if bad:
                app.post(lambda: messagebox.showwarning(
                    "Xong (có cảnh báo)",
                    "Đã tạo %s.\n\n⚠ Trang %s không đọc được cấu trúc bảng nên "
                    "đã CHE AN TOÀN toàn bộ chữ (vẫn giữ mộc & chữ ký)."
                    % (name, bad)))
            else:
                app.post(lambda: messagebox.showinfo("Xong", "Đã tạo " + name))
            app.set_status("Đã tạo " + name)

        app._run_bg(work)


if __name__ == "__main__":
    App().mainloop()
