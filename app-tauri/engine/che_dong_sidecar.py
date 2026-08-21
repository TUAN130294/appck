# -*- coding: utf-8 -*-
"""
==============================================================================
  TIẾN TRÌNH PHỤ — cầu nối giữa giao diện Tauri và lõi xử lý Python

  Giao thức: mỗi dòng stdin là một lệnh JSON, mỗi dòng stdout là một thông điệp
  JSON. Dùng dòng-một-JSON thay vì HTTP để khỏi mở cổng mạng — dữ liệu trong
  PDF không bao giờ rời khỏi máy.

      -> {"id":1,"cmd":"analyze","path":"C:/...pdf"}
      <- {"id":1,"type":"progress","msg":"Đọc & OCR trang 3/14..."}
      <- {"id":1,"type":"result","pages":[...]}

  Tiến trình này GIỮ kết quả phân tích trong bộ nhớ, nên lệnh `generate` sau đó
  không phải OCR lại từ đầu.
==============================================================================
"""
import base64
import io
import json
import os
import sys
import threading
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import che_dong_engine as E

_OUT_LOCK = threading.Lock()
_STATE = {}          # path -> pages (kết quả phân tích còn trong bộ nhớ)
_STATE_LOCK = threading.Lock()


def send(**msg):
    """Gửi một thông điệp JSON. Có khóa vì nhiều luồng cùng ghi ra stdout."""
    line = json.dumps(msg, ensure_ascii=False)
    with _OUT_LOCK:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


# ----------------------------------------------------------------- các lệnh
def cmd_env(_req):
    """Kiểm tra máy đã cài đủ chưa."""
    tp = E.setup_tesseract() if E.LIBS_OK else None
    langs = []
    if tp:
        try:
            langs = list(E.pytesseract.get_languages(config=""))
        except Exception:
            pass
    return dict(libs=E.LIBS_OK, lib_err=E.LIB_ERR, tesseract=tp or "",
                langs=langs, workers=E.MAX_WORKERS,
                catalog_url=str(E.load_config().get("catalog_url", "")),
                catalog=dict(hang=len(E.CATALOG.hang), nhom=len(E.CATALOG.nhom),
                             source=E.CATALOG.source, rev=E.CATALOG.rev))


def cmd_catalog(req):
    """Tải danh sách chuẩn. Đổi danh sách thì kết quả cũ hết hiệu lực."""
    cat, msg = E.load_catalog(req.get("url", ""))
    with _STATE_LOCK:
        _STATE.clear()
    return dict(msg=msg, hang=len(cat.hang), nhom=len(cat.nhom),
                names_hang=[x for x, _ in cat.hang][:2000],
                names_nhom=[x for x, _ in cat.nhom][:2000],
                rev=cat.rev, ok=bool(cat.hang or cat.nhom))


def _row_payload(pno, r, row, keep):
    return dict(p=pno, r=r, hang=row["hang"], nhom=row["nhom"], keep=bool(keep),
                fixed=bool(row.get("hang_fixed") or row.get("nhom_fixed")),
                unknown=bool(row.get("hang_unknown") or row.get("nhom_unknown")),
                raw=" / ".join(row.get(c + "_raw", "") for c in ("hang", "nhom")
                               if row.get(c + "_fixed")))


def _analyzed(path, rid=None, note=""):
    """Kết quả OCR của một file, dùng lại bản đã có nếu danh sách chuẩn chưa đổi."""
    with _STATE_LOCK:
        pages = _STATE.get(path)
        fresh = pages and pages[0].get("cat_rev") == E.CATALOG.rev
    if fresh:
        return pages
    pages = E.analyze_file(
        path, progress=lambda m: send(id=rid, type="progress", msg=note + m),
        catalog=E.CATALOG)
    with _STATE_LOCK:
        _STATE[path] = pages
    return pages


def _ty_le(pg):
    """Cao / rộng của trang. Giao diện cần con số này để chừa sẵn đúng chỗ cho
    trang chưa dựng ảnh — không có thì lúc cuộn, ảnh nạp tới đâu là nội dung
    nhảy tới đó."""
    h, w = pg["img"].shape[:2]
    return round(float(h) / max(1.0, float(w)), 4)


def cmd_analyze(req):
    """OCR một file rồi trả về từng dòng kèm trạng thái giữ/che ban đầu."""
    path = req["path"]
    hk = E.parse_keywords(req.get("hang", ""))
    nk = E.parse_keywords(req.get("nhom", ""))
    rid = req.get("id")

    pages = _analyzed(path, rid)

    out, n_fix = [], 0
    for pno, pg in enumerate(pages):
        info = pg["info"]
        if not info:
            out.append(dict(page=pno, unparsed=True, rows=[], total=False,
                            ratio=_ty_le(pg)))
            continue
        ti = E.find_total_index(info)
        rows = []
        for r, row in enumerate(info["rows"]):
            if E.is_header(row["hang"], row["nhom"]) or r == ti:
                continue
            if not (row["hang"].strip() or row["nhom"].strip()):
                continue
            keep = E.match(row["hang"], row["nhom"], hk, nk)
            d = _row_payload(pno, r, row, keep)
            n_fix += d["fixed"]
            rows.append(d)
        out.append(dict(page=pno, unparsed=False, rows=rows,
                        ratio=_ty_le(pg),
                        total=bool(E.page_has_total(info, pg["img"].shape[0]))))
    return dict(pages=out, fixed=n_fix, cat_rev=E.CATALOG.rev,
                warnings=[dict(text=t, col=c, n=n)
                          for t, c, n in E.catalog_warnings(pages)])


def _co_giu(val):
    """Chỉ đúng boolean JSON `true` mới là GIỮ.

    `bool(val)` biến chuỗi "false" và "0" thành True — dữ liệu hỏng mà lại hỏng
    theo hướng LỘ dòng. Ở đây mọi thứ không phải `True` đều coi là che.
    """
    return val is True


def _keep_map(items):
    """Đọc danh sách giữ/che từ giao diện, bỏ mọi mục sai định dạng.

    Mục sai kiểu bị BỎ (tức là che), không được lặng lẽ thành giữ.
    """
    out = {}
    for it in items or []:
        if not isinstance(it, (list, tuple)) or len(it) != 3:
            continue
        p, r, val = it
        if not isinstance(p, int) or isinstance(p, bool):
            continue
        if r == "TOTAL":
            out[(p, "TOTAL")] = _co_giu(val)
        elif isinstance(r, int) and not isinstance(r, bool):
            out[(p, r)] = _co_giu(val)
    return out


def cmd_generate(req):
    """Tạo file PDF đã che theo đúng lựa chọn giữ/che của người dùng."""
    path, out_path = req["path"], req["out"]
    style = req.get("style", "white")
    with _STATE_LOCK:
        pages = _STATE.get(path)
    if not pages:
        raise RuntimeError("Chưa phân tích file này")
    if pages[0].get("cat_rev") != E.CATALOG.rev:
        raise RuntimeError("Danh sách chuẩn đã đổi — hãy phân tích lại")

    keep_map = _keep_map(req.get("keep"))
    bad = E.generate_pdf(pages, out_path, keep_map, style)
    return dict(out=out_path, unparsed=bad)


def _free_path(out_dir, stem, suffix):
    """Đường dẫn chưa bị chiếm. Không ghi đè file sẵn có: ở chế độ hàng loạt
    người dùng không nhìn từng file nên ghi đè là mất dữ liệu không ai hay."""
    base = os.path.join(out_dir, stem + suffix)
    p, k = base + ".pdf", 2
    while os.path.exists(p):
        p = "%s (%d).pdf" % (base, k)
        k += 1
    return p


def cmd_batch(req):
    """Che nhiều file bằng CÙNG một bộ từ khóa, mỗi file một PDF ra.

    Không có bước soát từng dòng như khi làm một file, nên phải trả về đủ số
    liệu để người dùng tự phát hiện file nào cần mở ra xem lại: giữ mấy dòng,
    có mục nào chưa có trong danh sách chuẩn, trang nào không đọc được bảng.
    """
    paths = [p for p in req.get("paths", []) if p]
    if not paths:
        raise ValueError("Chưa chọn file nào")
    out_dir = req.get("out_dir") or ""
    if not os.path.isdir(out_dir):
        raise ValueError("Thư mục lưu không tồn tại: %s" % out_dir)
    hk = E.parse_keywords(req.get("hang", ""))
    nk = E.parse_keywords(req.get("nhom", ""))
    style = req.get("style", "white")
    suffix = str(req.get("suffix") or "_da_che")
    rid = req.get("id")

    out = []
    for i, path in enumerate(paths):
        stem = os.path.splitext(os.path.basename(path))[0]
        note = "(%d/%d) %s — " % (i + 1, len(paths), stem)
        try:
            send(id=rid, type="progress", msg=note + "đang đọc...")
            pages = _analyzed(path, rid, note)
            keep_map, n_keep, n_row = {}, 0, 0
            for pno, pg in enumerate(pages):
                info = pg["info"]
                if not info:
                    continue
                if E.page_has_total(info, pg["img"].shape[0]):
                    keep_map[(pno, "TOTAL")] = True
                ti = E.find_total_index(info)
                for r, row in enumerate(info["rows"]):
                    if E.is_header(row["hang"], row["nhom"]) or r == ti:
                        continue
                    if not (row["hang"].strip() or row["nhom"].strip()):
                        continue
                    n_row += 1
                    if E.match(row["hang"], row["nhom"], hk, nk):
                        keep_map[(pno, r)] = True
                        n_keep += 1
            dest = _free_path(out_dir, stem, suffix)
            send(id=rid, type="progress", msg=note + "đang tạo PDF...")
            bad = E.generate_pdf(pages, dest, keep_map, style)
            out.append(dict(path=path, ok=True, out=dest, rows=n_row,
                            keep=n_keep, unparsed=bad,
                            warnings=[t for t, _c, _n in E.catalog_warnings(pages)]))
        except Exception as ex:
            out.append(dict(path=path, ok=False, err=str(ex)))
    return dict(results=out)


def _keep_flags(info, keep_map, pno):
    """Cờ giữ/che cho từng dòng của một trang, khớp đúng chỉ số hàng."""
    return [bool(keep_map.get((pno, r), False))
            for r in range(len(info["rows"]))]


def cmd_render(req):
    """Ảnh một trang SAU KHI CHE, để người dùng nhìn tận mắt trước khi lưu.

    Che trên bản sao trong bộ nhớ — không đụng vào dữ liệu gốc. Thu nhỏ trước
    khi mã hóa: ảnh gốc 2550x3300 gửi nguyên qua stdio thì vừa chậm vừa vô ích
    trên màn hình.
    """
    import cv2
    path = req["path"]
    pno = int(req.get("page", 0))
    style = req.get("style", "white")
    # Trần 4000: người dùng phóng to tới 400% để soi chữ, dựng ở 2200 rồi
    # kéo giãn thì chữ nhoè.
    width = max(300, min(4000, int(req.get("width", 1100))))
    masked = bool(req.get("masked", True))

    with _STATE_LOCK:
        pages = _STATE.get(path)
    if not pages:
        raise RuntimeError("Chưa phân tích file này")
    if not (0 <= pno < len(pages)):
        raise RuntimeError("Trang %d không tồn tại" % (pno + 1))

    pg = pages[pno]
    img = pg["img"]
    info = pg["info"]
    if masked:
        img = img.copy()
        if info:
            keep_map = _keep_map(req.get("keep"))
            E.apply_mask(img, info, _keep_flags(info, keep_map, pno), style,
                         keep_total=bool(keep_map.get((pno, "TOTAL"), True)))
        else:
            img = E.blank_neutral(img)   # trang không đọc được: che an toàn

    h, w = img.shape[:2]
    if w > width:
        img = cv2.resize(img, (width, max(1, int(h * width / w))),
                         interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if not ok:
        raise RuntimeError("Không mã hóa được ảnh")
    return dict(page=pno, pages=len(pages), w=img.shape[1], h=img.shape[0],
                unparsed=info is None,
                jpg=base64.b64encode(buf.tobytes()).decode("ascii"))


def cmd_forget(req):
    with _STATE_LOCK:
        _STATE.pop(req.get("path", ""), None)
    return dict(ok=True)


HANDLERS = {"env": cmd_env, "catalog": cmd_catalog, "analyze": cmd_analyze,
            "generate": cmd_generate, "render": cmd_render, "forget": cmd_forget,
            "batch": cmd_batch}


def handle(req):
    rid = req.get("id")
    try:
        fn = HANDLERS.get(req.get("cmd", ""))
        if fn is None:
            raise ValueError("Lệnh lạ: %r" % req.get("cmd"))
        send(id=rid, type="result", data=fn(req))
    except Exception as ex:
        send(id=rid, type="error", msg=str(ex), trace=traceback.format_exc())


def main():
    # stdout phải là UTF-8: tên hãng/nhóm có dấu tiếng Việt
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")
    if E.LIBS_OK:
        E.setup_tesseract()
    send(type="ready", pid=os.getpid())
    for line in io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as ex:
            send(type="error", msg="JSON hỏng: %s" % ex)
            continue
        # Mỗi lệnh một luồng: OCR chạy lâu, không được chặn các lệnh khác
        threading.Thread(target=handle, args=(req,), daemon=True).start()


if __name__ == "__main__":
    main()
