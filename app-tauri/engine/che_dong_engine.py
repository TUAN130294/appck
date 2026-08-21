# -*- coding: utf-8 -*-
"""
==============================================================================
  LÕI XỬ LÝ — che dòng trên PDF đã ký (không có giao diện)

  Tách khỏi phần giao diện để chạy được ở chế độ không màn hình: Tauri gọi
  file này như một tiến trình phụ, và bộ kiểm thử cũng nạp thẳng nó.

  Cài thư viện:
      pip install pymupdf opencv-python numpy pytesseract
  Cần Tesseract (có gói 'vie'). KHÔNG cần Poppler.
==============================================================================
"""
import os, io, re, json, unicodedata, difflib, threading, traceback
import queue
import urllib.request
from concurrent.futures import ThreadPoolExecutor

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
_APPDIR = os.path.join(os.path.expanduser("~"), ".ck_hub")


def _don_nha_cu():
    """Chuyển cấu hình từ thư mục của bản trước sang thư mục CK Hub.

    Đổi tên app mà không chuyển thì người dùng mất URL Google Sheet đã dán và
    bản danh sách chuẩn đã tải — phải đi cấu hình lại từ đầu mà không hiểu vì sao.
    """
    cu = os.path.join(os.path.expanduser("~"), ".che_dong_pdf")
    if not os.path.isdir(cu) or os.path.isdir(_APPDIR):
        return
    try:
        os.makedirs(_APPDIR, exist_ok=True)
        for ten in os.listdir(cu):
            nguon, dich = os.path.join(cu, ten), os.path.join(_APPDIR, ten)
            if os.path.isfile(nguon) and not os.path.exists(dich):
                _shutil.copy2(nguon, dich)
    except Exception:
        pass                       # không chuyển được thì app vẫn chạy, chỉ là trống


_don_nha_cu()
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


