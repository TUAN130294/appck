// Logic giao diện. Mọi việc nặng đều đẩy sang lõi Python qua lệnh `engine`.
const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const dialog = window.__TAURI__.dialog;

const $ = (id) => document.getElementById(id);

/** Đặt text an toàn. Nếu HTML và JS lệch phiên bản, `$()` trả null và gán
    thẳng .textContent sẽ ném lỗi làm hỏng cả luồng mở file — chỉ vì một nhãn
    phụ không tồn tại. */
const setText = (id, txt) => { const e = $(id); if (e) e.textContent = txt; };

/** Tên file từ đường dẫn. Viết một chỗ để khỏi lặp regex và sai dấu \ như cũ. */
const baseName = (p) => String(p).split(/[\\/]+/).pop();
const has = (id) => !!$(id);
const call = (req) => invoke("engine", { req });

/** Trạng thái toàn app. */
const S = {
  files: [],          // [{path, name, pages, analyzed}]
  cur: null,          // đường dẫn file đang xem
  data: null,         // kết quả phân tích của file đang xem
  keep: new Map(),    // "p:r" -> bool
  busy: false,
  tab: "rows",        // "rows" = bảng chữ, "page" = ảnh trang
  filter: "all",      // all | keep | hide | warn
  pg: 0,              // trang đang xem ảnh
  pgView: "masked",   // masked | orig
  pgTimer: null,
  tool: "che-dong",   // công cụ đang mở trong CK Hub
  zoom: 1,            // 1 = vừa bề ngang khung xem
  pgVer: 0,           // tăng lên là mọi ảnh trang đã dựng hết hiệu lực
  pgObs: null,        // bộ theo dõi trang nào lọt vào tầm nhìn
  pan: true,          // kéo trang bằng chuột
  kwDaDung: { h: "", n: "" },   // bộ từ khóa đã dùng để dựng bảng đang hiện
  thieuVie: false,    // máy chưa có gói OCR tiếng Việt
};

// Các mức phóng to. 1 = vừa khung; dưới 1 để nhìn toàn trang, trên 1 để soi chữ.
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4];

// ------------------------------------------------------------------ tiện ích
const norm = (s) =>
  (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase().trim();

function status(msg, busy) {
  setText("status", msg);
  S.busy = !!busy;
  $("progress")?.classList.toggle("hidden", !busy);
  if ($("btn-make")) $("btn-make").disabled = !!busy;
}

/** Hộp thoại xác nhận — trả về Promise<boolean>. */
function ask(title, body, { icon = "warning", yes = "Đồng ý", no = "Hủy" } = {}) {
  return new Promise((resolve) => {
    setText("modal-title", title);
    setText("modal-body", body);
    setText("modal-icon", icon);
    setText("modal-yes", yes);
    setText("modal-no", no);
    $("modal-no").classList.toggle("hidden", no === null);
    const m = $("modal");
    m.setAttribute("role", "dialog");
    m.setAttribute("aria-modal", "true");
    m.classList.remove("hidden");
    // Nho o dang bam gi de tra focus ve sau khi dong: khong tra thi tieu diem
    // roi ve dau trang, nguoi dung dung ban phim mat dau vet.
    const truoc = document.activeElement;
    $("modal-yes").focus();
    const done = (v) => {
      document.removeEventListener("keydown", phim, true);
      m.classList.add("hidden");
      if (truoc && truoc.focus) truoc.focus();
      resolve(v);
    };
    const phim = (e) => {
      if (e.key === "Escape") { e.preventDefault(); done(false); }
    };
    document.addEventListener("keydown", phim, true);
    $("modal-yes").onclick = () => done(true);
    $("modal-no").onclick = () => done(false);
  });
}

const tell = (title, body, icon = "info") =>
  ask(title, body, { icon, yes: "Đóng", no: null });

// ------------------------------------------------------------------ nền tối
function applyTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  setText("theme-icon", dark ? "light_mode" : "dark_mode");
  if ($("btn-theme")) $("btn-theme").title = dark ? "Chuyển nền sáng" : "Chuyển nền tối";
  localStorage.setItem("dark", dark ? "1" : "0");
}

// ------------------------------------------------------------ CK Hub: công cụ
/** Danh mục công cụ của phòng Chiết khấu.

    Thêm công cụ mới = thêm một mục vào đây. Thanh biểu tượng bên trái, tên ở
    cột kế bên và tiêu đề cửa sổ đều đọc từ mảng này, không phải sửa HTML.
    `pane` là id của khối giao diện thuộc công cụ đó (hiện chỉ có một). */
const TOOLS = [
  { id: "che-dong", name: "Che dòng PDF", sub: "Biên bản đã ký",
    icon: "shield_lock", pane: "colmain" },
];

function renderRail() {
  const box = $("rail-tools");
  if (!box) return;
  box.innerHTML = "";
  for (const t of TOOLS) {
    const b = document.createElement("button");
    b.className = "rail-btn" + (t.id === S.tool ? " on" : "");
    b.title = t.name;
    b.innerHTML = '<span class="ms text-[21px]">' + t.icon + "</span>";
    b.onclick = () => openTool(t.id);
    box.appendChild(b);
  }
  // Chỗ cho công cụ sau này — để người dùng thấy đây là một bộ, không phải app lẻ.
  const more = document.createElement("button");
  more.className = "rail-btn off";
  more.title = "Sắp có thêm công cụ";
  more.innerHTML = '<span class="ms text-[21px]">add</span>';
  more.onclick = () => tell("Sắp có",
    "Đây là công cụ đầu tiên của CK Hub. Các công cụ khác của phòng Chiết khấu sẽ " +
    "được thêm vào thanh này.", "widgets");
  box.appendChild(more);
}

function openTool(id) {
  const t = TOOLS.find((x) => x.id === id) || TOOLS[0];
  S.tool = t.id;
  setText("tool-name", t.name);
  setText("tool-sub", t.sub);
  document.title = "CK Hub — " + t.name;
  renderRail();
}

// ------------------------------------------------------------ danh sách file
function renderFiles() {
  const ul = $("file-list");
  ul.innerHTML = "";
  $("file-empty").classList.toggle("hidden", S.files.length > 0);
  for (const f of S.files) {
    const li = document.createElement("li");
    const on = f.path === S.cur;
    li.className =
      "group flex items-center gap-2 px-2 h-9 rounded-lg cursor-pointer text-[12px] transition " +
      (on ? "bg-brand/10 text-brand font-semibold" : "hover:bg-hover text-ink");
    // Ten file do nguoi dung dat -> du lieu ngoai, gan bang textContent.
    const ico = document.createElement("span");
    ico.className = "ms text-[17px] " + (on ? "text-brand" : "text-muted");
    ico.textContent = "description";
    const ten = document.createElement("span");
    ten.className = "flex-1 truncate";
    ten.textContent = f.name;
    ten.title = f.path;
    const so = document.createElement("span");
    so.className = "text-[10px] " + (on ? "text-brand" : "text-muted");
    so.textContent = f.pages == null ? "" : String(f.pages);
    const xoa = document.createElement("span");
    xoa.className = "ms text-[16px] text-muted opacity-0 group-hover:opacity-100 hover:text-warn";
    xoa.dataset.x = "1";
    xoa.textContent = "close";
    li.append(ico, ten, so, xoa);
    li.onclick = (e) => {
      if (e.target.dataset.x) { removeFile(f.path); return; }
      openFile(f.path);
    };
    ul.appendChild(li);
  }
}

function removeFile(path) {
  S.files = S.files.filter((f) => f.path !== path);
  call({ cmd: "forget", path }).catch(() => {});
  if (S.cur === path) { S.cur = null; S.data = null; renderRows(); }
  renderFiles();
}

async function addFiles() {
  const sel = await dialog.open({
    multiple: true, filters: [{ name: "PDF", extensions: ["pdf"] }],
  });
  if (!sel) return;
  for (const p of [].concat(sel)) {
    if (S.files.some((f) => f.path === p)) continue;
    S.files.push({ path: p, name: baseName(p), pages: null });
  }
  renderFiles();
  if (!S.cur && S.files.length) openFile(S.files[0].path);
}

// ------------------------------------------------------------------ phân tích
async function openFile(path) {
  if (S.busy) return;
  S.cur = path;
  renderFiles();
  const f = S.files.find((x) => x.path === path);
  if (!f) return;
  setText("doc-title", f.name);
  setText("doc-sub", "Đang đọc...");
  status("Đang phân tích " + f.name + "...", true);
  try {
    const d = await call({
      cmd: "analyze", path,
      hang: $("kw-hang").value, nhom: $("kw-nhom").value,
    });
    S.data = d;
    f.pages = d.pages.length;
    S.keep = new Map();
    for (const pg of d.pages)
      for (const r of pg.rows) S.keep.set(`${r.p}:${r.r}`, r.keep);
    // Có từ khóa thì lọc thẳng về "Sẽ giữ": không thì mấy dòng được giữ nằm
    // rải rác giữa hàng trăm dòng, người dùng phải cuộn đi tìm.
    S.kwDaDung = { h: $("kw-hang").value.trim(), n: $("kw-nhom").value.trim() };
    veNhacApDung();
    const hasKw = !!(S.kwDaDung.h || S.kwDaDung.n);
    S.filter = hasKw ? "keep" : "all";
    S.pg = 0;
    S.pgVer++;
    if (has("pg-stack")) $("pg-stack").innerHTML = "";
    renderRows();
    setTab(S.tab);
    const c = counts();
    setText("doc-sub", `${d.pages.length} trang · ${c.all} dòng · giữ ${c.keep}` +
                       (c.warn ? ` · ${c.warn} cần kiểm tra` : ""));
    status("Xong.", false);
  } catch (e) {
    status("Lỗi.", false);
    tell("Không đọc được file", String(e), "error");
  }
  renderFiles();
}

// -------------------------------------------------------------------- bảng
/** Đếm theo trạng thái để hiện lên chip lọc. */
function counts() {
  let all = 0, keep = 0, warn = 0;
  for (const pg of S.data.pages)
    for (const r of pg.rows) {
      all++;
      if (S.keep.get(r.p + ":" + r.r)) keep++;
      if (r.unknown) warn++;
    }
  return { all: all, keep: keep, hide: all - keep, warn: warn };
}

function matchFilter(r) {
  const on = S.keep.get(r.p + ":" + r.r);
  if (S.filter === "keep") return on;
  if (S.filter === "hide") return !on;
  if (S.filter === "warn") return r.unknown;
  return true;
}

function visibleRows() {
  const q = norm($("search").value);
  const out = [];
  for (const pg of S.data.pages) {
    const rows = pg.rows.filter(
      (r) => (!q || norm(r.hang + " " + r.nhom).includes(q)) && matchFilter(r));
    if (rows.length) out.push({ page: pg.page, rows: rows, total: pg.total });
  }
  return out;
}

/** Chip lọc trạng thái.

    Sau khi áp dụng từ khóa, các dòng được giữ nằm rải rác giữa hàng trăm dòng
    nên phải lọc mới thấy được ngay. */
function renderChips() {
  if (!has("chips")) return;
  const c = counts();
  const defs = [
    ["all", "Tất cả", c.all, "text-ink"],
    ["keep", "Sẽ giữ", c.keep, "text-ok"],
    ["hide", "Sẽ che", c.hide, "text-muted"],
    ["warn", "Cần kiểm tra", c.warn, "text-warn"],
  ];
  const box = $("chips");
  box.innerHTML = "";
  for (const d of defs) {
    if (d[0] === "warn" && !d[2]) continue;
    const on = S.filter === d[0];
    const b = document.createElement("button");
    b.className =
      "h-7 px-2.5 rounded-full text-[12px] font-semibold border transition " +
      (on ? "bg-brand text-white border-brand"
          : "border-line hover:bg-hover " + d[3]);
    b.innerHTML = d[1] + ' <span class="opacity-70">' + d[2] + "</span>";
    b.onclick = function () { S.filter = d[0]; renderRows(); };
    box.appendChild(b);
  }
}

function renderRows() {
  const body = $("rows");
  body.innerHTML = "";
  const has = !!S.data;
  $("welcome").classList.toggle("hidden", has);
  $("thead").classList.toggle("hidden", !has);
  $("table-bar").classList.toggle("hidden", !has);
  $("search-wrap").classList.toggle("hidden", !has);
  if (!has) { $("btn-warn").classList.add("hidden"); return; }

  renderChips();
  const groups = visibleRows();
  if (!groups.length) {
    const tr = document.createElement("tr");
    tr.innerHTML = '<td colspan="5" class="py-10 text-center text-[13px] ' +
                   'text-muted">Không có dòng nào khớp bộ lọc đang chọn.</td>';
    body.appendChild(tr);
  }
  for (const g of groups) {
    const tr = document.createElement("tr");
    tr.className = "bg-canvas border-y border-line";
    tr.innerHTML =
      `<td class="py-1.5 pl-6"><button class="ms text-[17px] text-muted hover:text-brand" data-page="${g.page}">checklist</button></td>
       <td colspan="4" class="py-1.5 text-[11px] font-bold tracking-wide text-muted">
         TRANG ${g.page + 1} — ${g.rows.length} dòng${g.total ? " · có dòng tổng" : ""}
       </td>`;
    tr.querySelector("[data-page]").onclick = () => togglePage(g.page);
    body.appendChild(tr);

    for (const r of g.rows) {
      const key = `${r.p}:${r.r}`;
      const on = S.keep.get(key);
      const el = document.createElement("tr");
      el.className =
        "border-b border-line/60 hover:bg-hover cursor-pointer transition " +
        (on ? "" : "text-muted");
      el.tabIndex = 0;
      el.setAttribute("role", "checkbox");
      el.setAttribute("aria-checked", on ? "true" : "false");
      el.setAttribute("aria-label",
        (on ? "Giữ dòng " : "Che dòng ") + r.r + ": " + (r.hang || "") + " " + (r.nhom || ""));

      // Dựng ô bằng textContent, KHÔNG nội suy vào innerHTML: r.hang/r.nhom/r.raw
      // là chữ OCR đọc từ PDF và tên lấy từ Google Sheet — dữ liệu ngoài, đưa
      // thẳng vào HTML là để nó chèn được thẻ và bóp méo bảng đang hiển thị.
      const o = (cls, txt) => {
        const td = document.createElement("td");
        td.className = cls;
        td.textContent = txt;
        return td;
      };
      const tick = document.createElement("td");
      tick.className = "py-1.5 pl-6";
      const ic = document.createElement("span");
      ic.className = "ms text-[18px] " + (on ? "text-ok" : "text-line");
      ic.textContent = on ? "check_circle" : "cancel";
      tick.appendChild(ic);
      el.appendChild(tick);
      el.appendChild(o("py-1.5 text-[11px] text-muted", r.r));
      el.appendChild(o("py-1.5 pr-3 truncate " + (on ? "font-semibold" : ""), r.hang || "·"));
      el.appendChild(o("py-1.5 pr-3 truncate", r.nhom || "·"));
      el.appendChild(o(
        "py-1.5 pr-6 text-[11px] truncate " + (r.unknown ? "text-warn" : "text-muted"),
        r.unknown ? "⚠ chưa có trong danh sách chuẩn"
                  : r.fixed ? "✎ OCR đọc: " + r.raw : ""));

      const doi = function () {
        S.keep.set(key, !S.keep.get(key));
        renderRows();
        if (S.tab === "page") renderPage(250);
      };
      el.onclick = doi;
      el.onkeydown = function (e) {
        if (e.key === " " || e.key === "Enter") { e.preventDefault(); doi(); }
      };
      body.appendChild(el);
    }
  }
  updateCount();
}

function updateCount() {
  const tot = S.keep.size;
  const on = [...S.keep.values()].filter(Boolean).length;
  setText("count", `Giữ ${on} / ${tot} dòng`);
  const w = S.data?.warnings?.length || 0;
  $("btn-warn").classList.toggle("hidden", !w);
  $("btn-warn").classList.toggle("flex", !!w);
  setText("warn-count", w + " mục lạ");
}

// ------------------------------------------------------------- ảnh trang PDF
function setTab(tab) {
  if (!has("page-view")) return;          // bản dựng cũ chưa có khung ảnh
  S.tab = tab;
  localStorage.setItem("tab", tab);       // mở lần sau vẫn ở đúng tab cũ
  $("scroller").classList.toggle("hidden", tab !== "rows");
  $("page-view").classList.toggle("hidden", tab !== "page");
  document.querySelectorAll(".tab").forEach(function (b) {
    const on = b.dataset.tab === tab;
    // Giữ nguyên whitespace-nowrap/shrink-0: hàm này ghi đè TOÀN BỘ className,
    // thiếu hai lớp đó là chữ trong nút xuống dòng khi thanh chật.
    b.className = "tab h-7 px-3 text-[12px] font-semibold whitespace-nowrap shrink-0 transition " +
      (on ? "bg-brand text-white" : "hover:bg-hover text-muted") +
      (b.dataset.tab === "page" ? " border-l border-line" : "");
  });
  if (tab === "page") {
    if (!$("pg-stack") || !$("pg-stack").children.length) buildStack();
    else loadVisible();
    updatePageLabel();
  }
}

function setView(v) {
  const doi = S.pgView !== v;
  S.pgView = v;
  document.querySelectorAll(".vw").forEach(function (b) {
    const on = b.dataset.view === v;
    b.className = "vw h-7 px-3 text-[12px] font-semibold whitespace-nowrap shrink-0 transition " +
      (on ? "bg-brand text-white" : "hover:bg-hover text-muted") +
      (b.dataset.view === "orig" ? " border-l border-line" : "");
  });
  if (doi) renderPage();
}

/** Bề ngang một trang sẽ hiển thị, theo mức phóng to đang chọn. */
function pageWidth() {
  const box = $("pg-scroll");
  const fit = Math.max(320, (box ? box.clientWidth : 900) - 40);
  return Math.round(fit * S.zoom);
}

function curStyle() {
  const r = document.querySelector('input[name="style"]:checked');
  return r ? r.value : "white";
}

/** Danh sách giữ/che gửi cho lõi xử lý. */
function keepList() {
  const keep = [...S.keep.entries()].map(function (e) {
    const p = e[0].split(":");
    return [Number(p[0]), Number(p[1]), e[1]];
  });
  for (const pg of S.data.pages) if (pg.total) keep.push([pg.page, "TOTAL", true]);
  return keep;
}

/** Ảnh của một trang chỉ được dựng lại khi có thứ thật sự đổi. */
function pageKey() {
  return [S.pgVer, S.zoom, S.pgView, curStyle()].join("|");
}

/** Dựng khung xếp trang. Mỗi ô chừa sẵn đúng chỗ theo tỉ lệ trang, nên thanh
    cuộn dài đúng ngay từ đầu và không nhảy khi ảnh nạp về. */
function buildStack() {
  const box = $("pg-stack");
  if (!box || !S.data) return;
  ensureObserver();
  box.innerHTML = "";
  const w = pageWidth();
  S.data.pages.forEach(function (pg, i) {
    const d = document.createElement("div");
    d.className = "pg-item dang-cho";
    d.dataset.page = String(i);
    d.style.width = w + "px";
    d.style.height = Math.round(w * (pg.ratio || 1.414)) + "px";
    d.appendChild(document.createElement("img"));
    box.appendChild(d);
    S.pgObs.observe(d);
  });
  loadVisible();
}

/** Chỉ dựng ảnh cho trang sắp lọt vào tầm nhìn. Dựng sẵn cả file thì mở tab là
    phải chờ; đo được 0,17 giây mỗi trang, file 14 trang là hơn hai giây đứng im. */
function ensureObserver() {
  if (S.pgObs) return;
  S.pgObs = new IntersectionObserver(function (ents) {
    for (const e of ents) if (e.isIntersecting) loadPageEl(e.target);
  }, { root: $("pg-scroll"), rootMargin: "700px 0px" });
}

async function loadPageEl(el) {
  if (!S.cur || !S.data) return;
  const key = pageKey();
  if (el.dataset.key === key || el.dataset.busy) return;
  el.dataset.busy = "1";
  const w = pageWidth();
  try {
    const d = await call({
      cmd: "render", path: S.cur, page: Number(el.dataset.page),
      keep: keepList(), style: curStyle(), masked: S.pgView === "masked",
      // Dựng ở độ phân giải cao hơn cỡ hiển thị: phóng to mới không nhoè.
      width: Math.max(700, Math.min(4000, Math.round(w * 1.6))),
    });
    const im = el.querySelector("img");
    im.src = "data:image/jpeg;base64," + d.jpg;
    el.classList.remove("dang-cho");
    el.dataset.key = key;
    el.dataset.unparsed = d.unparsed ? "1" : "";
  } catch (e) {
    setText("pg-note", String(e));
  } finally {
    delete el.dataset.busy;
  }
}

/** Nạp mọi trang đang nằm trong hoặc gần tầm nhìn. Dùng khi đổi mức phóng to
    hay đổi lựa chọn giữ/che — lúc đó IntersectionObserver không tự bắn lại. */
function loadVisible() {
  const box = $("pg-scroll");
  if (!box) return;
  const r = box.getBoundingClientRect();
  for (const el of box.querySelectorAll(".pg-item")) {
    const b = el.getBoundingClientRect();
    if (b.bottom > r.top - 700 && b.top < r.bottom + 700) loadPageEl(el);
  }
}

/** Đổi kích thước ô sẵn có thay vì dựng lại khung: dựng lại là mất chỗ đang cuộn. */
function resizeStack() {
  const box = $("pg-stack");
  if (!box || !S.data) return;
  const w = pageWidth();
  for (const el of box.querySelectorAll(".pg-item")) {
    const pg = S.data.pages[Number(el.dataset.page)];
    el.style.width = w + "px";
    el.style.height = Math.round(w * ((pg && pg.ratio) || 1.414)) + "px";
    el.dataset.key = "";               // buộc dựng lại ở độ phân giải mới
  }
  loadVisible();
}

/** Trang nào đang chiếm phần lớn tầm nhìn thì hiện số trang đó. */
function updatePageLabel() {
  const box = $("pg-scroll");
  if (!box || !S.data) return;
  const r = box.getBoundingClientRect();
  const moc = r.top + r.height * 0.35;
  let best = 0, bestD = Infinity;
  for (const el of box.querySelectorAll(".pg-item")) {
    const b = el.getBoundingClientRect();
    const d = Math.abs(b.top - moc);
    if (d < bestD) { bestD = d; best = Number(el.dataset.page); }
  }
  S.pg = best;
  setText("pg-label", "Trang " + (best + 1) + " / " + S.data.pages.length);
  const el = box.querySelector('.pg-item[data-page="' + best + '"]');
  setText("pg-note", el && el.dataset.unparsed
    ? "Trang này không đọc được bảng — đã che an toàn toàn bộ chữ"
    : (S.pgView === "masked" ? "Đây chính là những gì sẽ nằm trong file PDF"
                            : "Bản gốc, chưa che"));
}

function goPage(i) {
  const box = $("pg-scroll");
  if (!box || !S.data) return;
  const n = S.data.pages.length;
  const p = Math.max(0, Math.min(n - 1, i));
  const el = box.querySelector('.pg-item[data-page="' + p + '"]');
  if (el) box.scrollTo({ top: el.offsetTop - 20, behavior: "smooth" });
}

/** Gọi khi có thứ làm ảnh cũ hết đúng: tick dòng, đổi kiểu che, đổi bản xem. */
function renderPage(delay) {
  if (!S.cur || !S.data || !has("pg-stack")) return;
  clearTimeout(S.pgTimer);
  S.pgTimer = setTimeout(function () {
    S.pgVer++;
    if (!$("pg-stack").children.length) buildStack();
    else { for (const el of $("pg-stack").querySelectorAll(".pg-item")) el.dataset.key = ""; loadVisible(); }
    updatePageLabel();
  }, delay || 0);
}

// ------------------------------------------------------------------- tạo PDF
async function makePdf() {
  if (!S.cur || !S.data || S.busy) return;

  // Tu khoa go xong ma chua bam "Ap dung" thi bang van dang theo bo cu -- tao
  // file luc nay la che theo tieu chi nguoi dung TUONG da doi ma that ra chua.
  if (kwChuaApDung()) {
    const ok = await ask("Từ khóa chưa được áp dụng",
      "Bạn đã sửa ô từ khóa nhưng chưa bấm Áp dụng từ khóa, nên bảng bên dưới " +
      "vẫn đang theo bộ từ khóa cũ.\n\nÁp dụng ngay bây giờ?",
      { yes: "Áp dụng rồi tạo", no: "Để tôi xem lại" });
    if (ok) applyKeywords();
    return;
  }

  // Dem theo trang thai THAT cua bang, khong dem theo o nhap tu khoa.
  const giu = [...S.keep.values()].filter(Boolean).length;
  const tong = S.keep.size;
  if (tong > 0 && giu === 0) {
    const ok = await ask("Không giữ dòng nào",
      "Chưa có dòng nào được chọn giữ, nên file tạo ra sẽ bị che sạch — chỉ còn "
      + "tiêu đề, dòng tổng, mộc và chữ ký.\n\nVẫn tạo?",
      { yes: "Vẫn tạo", no: "Để tôi chọn dòng" });
    if (!ok) return;
  }
  if (tong > 0 && giu === tong) {
    const ok = await ask("Mọi dòng đang được giữ",
      "Cả " + tong + " dòng đều đang ở trạng thái GIỮ.\n\n" +
      "File tạo ra sẽ giống hệt bản gốc — không che dòng nào.\n\n" +
      "Vẫn tạo file không che?", { yes: "Vẫn tạo", no: "Quay lại" });
    if (!ok) return;
  }

  if (!(await chanNeuThieuVie("Tạo file"))) return;

  const nFix = S.data.fixed, nWarn = S.data.warnings.length;
  if (nFix || nWarn) {
    const lines = [];
    if (nFix) lines.push(`• App đã tự sửa ${nFix} ô theo danh sách chuẩn.`);
    if (nWarn) lines.push(
      `• ${nWarn} mục chưa có trong danh sách chuẩn: ` +
      S.data.warnings.slice(0, 5).map((w) => `${w.text} (${w.n})`).join(", ") +
      (nWarn > 5 ? " …" : ""));
    const ok = await ask("Nên soát lại trước khi tạo",
      lines.join("\n") +
      "\n\nMục chưa có trong danh sách có thể bị lọc sai. Hãy xem lại các dòng ⚠ trong bảng.",
      { yes: "Tôi đã xem, tạo file", no: "Để tôi xem lại" });
    if (!ok) return;
  }

  const name = S.files.find((f) => f.path === S.cur).name.replace(/\.pdf$/i, "");
  const out = await dialog.save({
    defaultPath: name + "_da_che.pdf",
    filters: [{ name: "PDF", extensions: ["pdf"] }],
  });
  if (!out) return;

  status("Đang tạo PDF...", true);
  try {
    const keep = [...S.keep.entries()].map(([k, v]) => {
      const [p, r] = k.split(":");
      return [Number(p), Number(r), v];
    });
    for (const pg of S.data.pages)
      if (pg.total) keep.push([pg.page, "TOTAL", true]);

    const style = document.querySelector('input[name="style"]:checked').value;
    const res = await call({ cmd: "generate", path: S.cur, out, keep, style });
    status("Đã tạo " + baseName(out), false);
    const bad = res.unparsed || [];
    if (bad.length)
      tell("Xong (có cảnh báo)",
        `Đã tạo ${baseName(out)}.\n\n` +
        `⚠ Trang ${bad.join(", ")} không đọc được cấu trúc bảng nên đã CHE AN TOÀN ` +
        `toàn bộ chữ (vẫn giữ mộc & chữ ký).`, "warning");
    else tell("Xong", "Đã tạo " + baseName(out), "check_circle");
  } catch (e) {
    status("Lỗi.", false);
    tell("Không tạo được PDF", String(e), "error");
  }
}


function setAll(v) {
  for (const k of S.keep.keys()) S.keep.set(k, v);
  renderRows();
  if (S.tab === "page") renderPage(250);
}


function togglePage(page) {
  const rows = S.data.pages.find((p) => p.page === page)?.rows || [];
  const allOn = rows.every((r) => S.keep.get(`${r.p}:${r.r}`));
  for (const r of rows) S.keep.set(`${r.p}:${r.r}`, !allOn);
  renderRows();
  if (S.tab === "page") renderPage(250);
}


/** Ghi lại điểm đang nằm dưới con trỏ, theo TỈ LỆ trong trang.

    Neo theo tỉ lệ của đúng trang đó, không neo theo toạ độ chung: các trang cách
    nhau 18px và khung có lề, mấy khoảng đó KHÔNG giãn theo mức phóng — quy đổi
    bằng một phép nhân sẽ lệch dần khi cuộn xuống các trang sau. */
function _neoTruoc(sc, tamX, tamY) {
  const r = sc.getBoundingClientRect();
  const x = tamX == null ? r.left + r.width / 2 : tamX;
  const y = tamY == null ? r.top + r.height / 2 : tamY;
  let o = null, gan = Infinity;
  for (const el of sc.querySelectorAll(".pg-item")) {
    const b = el.getBoundingClientRect();
    const d = (y < b.top ? b.top - y : (y > b.bottom ? y - b.bottom : 0));
    if (d < gan) { gan = d; o = { el: el, b: b }; }
    if (d === 0) break;
  }
  if (!o) return null;
  return {
    el: o.el, x: x, y: y,
    fx: (x - o.b.left) / Math.max(1, o.b.width),
    fy: (y - o.b.top) / Math.max(1, o.b.height),
  };
}

/** Kéo thanh cuộn sao cho điểm đã ghi quay lại đúng chỗ cũ trên màn hình. */
function _neoSau(sc, neo) {
  if (!neo) return;
  const b = neo.el.getBoundingClientRect();
  sc.scrollLeft += (b.left + neo.fx * b.width) - neo.x;
  sc.scrollTop += (b.top + neo.fy * b.height) - neo.y;
}

/** Đổi mức phóng, giữ nguyên điểm dưới con trỏ (hoặc giữa khung nếu bấm nút). */
function setZoom(z, tamX, tamY) {
  const moi = Math.max(ZOOMS[0], Math.min(ZOOMS[ZOOMS.length - 1], z));
  const sc = $("pg-scroll");
  const lam = sc && S.tab === "page" && moi !== S.zoom;
  const neo = lam ? _neoTruoc(sc, tamX, tamY) : null;
  S.zoom = moi;
  setText("pg-fit", S.zoom === 1 ? "Vừa khung" : Math.round(S.zoom * 100) + "%");
  if (S.tab === "page") {
    // Chỉ đổi kích thước ô sẵn có rồi dựng lại ảnh cho trang đang nhìn — dựng
    // lại cả khung là mất chỗ người dùng đang cuộn tới.
    resizeStack();
    _neoSau(sc, neo);
    updatePageLabel();
  }
}


function stepZoom(dir, tamX, tamY) {
  const i = ZOOMS.findIndex((z) => z > S.zoom + 0.001);
  const j = dir > 0 ? (i < 0 ? ZOOMS.length - 1 : i)
                    : Math.max(0, (i < 0 ? ZOOMS.length : i) - 2);
  setZoom(ZOOMS[j], tamX, tamY);
}

// ------------------------------------------------- kéo trang bằng chuột
/** Bật/tắt chế độ kéo tay và vẽ lại trạng thái nút. */
function setPan(on) {
  S.pan = !!on;
  localStorage.setItem("pan", S.pan ? "1" : "0");
  const b = $("pg-hand"), sc = $("pg-scroll");
  if (b)
    b.className = "ml-1 h-7 w-7 grid place-items-center rounded-lg border transition shrink-0 "
      + (S.pan ? "bg-brand text-white border-brand" : "border-line hover:bg-hover");
  if (sc) sc.classList.toggle("keo-tay", S.pan);
}

/** Kéo để di chuyển trang đã phóng to.

    Dùng Pointer Events + bắt con trỏ: chuột đi ra ngoài khung giữa chừng thì
    vẫn kéo tiếp, thả ở đâu cũng nhận — với chuột thường không làm vậy là kéo
    một cái ra mép là mất luôn. */
function napKeoTay() {
  const sc = $("pg-scroll");
  if (!sc) return;
  let dang = null;

  sc.addEventListener("pointerdown", (e) => {
    if (!S.pan || e.button !== 0) return;
    // Bấm trúng thanh cuộn thì để trình duyệt tự lo. Phải quy về toạ độ CỦA
    // KHUNG: offsetX/offsetY tính theo phần tử bị bấm, mà bấm là trúng tấm ảnh —
    // ảnh phóng to 200% rộng gấp đôi khung nên bấm nửa phải là offsetX vượt
    // clientWidth, app tưởng trúng thanh cuộn và không cho kéo.
    const r = sc.getBoundingClientRect();
    if (e.clientX - r.left > sc.clientWidth) return;
    if (e.clientY - r.top > sc.clientHeight) return;
    dang = { x: e.clientX, y: e.clientY, l: sc.scrollLeft, t: sc.scrollTop };
    sc.setPointerCapture(e.pointerId);
    sc.classList.add("dang-keo");
    e.preventDefault();
  });

  sc.addEventListener("pointermove", (e) => {
    if (!dang) return;
    sc.scrollLeft = dang.l - (e.clientX - dang.x);
    sc.scrollTop = dang.t - (e.clientY - dang.y);
  });

  const thoi = (e) => {
    if (!dang) return;
    dang = null;
    sc.classList.remove("dang-keo");
    try { sc.releasePointerCapture(e.pointerId); } catch (_) {}
  };
  sc.addEventListener("pointerup", thoi);
  sc.addEventListener("pointercancel", thoi);
}

/** Tu khoa trong o nhap co khac bo da dung de dung bang hien tai khong. */
function kwChuaApDung() {
  if (!S.cur || !S.data) return false;
  return $("kw-hang").value.trim() !== S.kwDaDung.h ||
         $("kw-nhom").value.trim() !== S.kwDaDung.n;
}

function applyKeywords() {
  if (S.cur) openFile(S.cur);
}

/** Nhac ngay tren nut khi tu khoa da sua ma chua ap dung. */
function veNhacApDung() {
  const b = $("btn-apply");
  if (!b) return;
  const can = kwChuaApDung();
  b.textContent = can ? "Áp dụng từ khóa (chưa áp dụng)" : "Áp dụng từ khóa";
  b.classList.toggle("ring-2", can);
  b.classList.toggle("ring-warn", can);
}

/** Kiem tra lõi OCR ngay khi mo app.

    Thieu vie.traineddata thi Tesseract lang le doc bang tieng Anh: chu Viet
    ra sai nhieu hon, ma tu khoa lai QUYET DINH giu hay che -- doc sai la giu
    nham dong dang le phai che. Phai bao truoc, khong de nguoi dung tu do. */
async function kiemTraOCR() {
  try {
    const d = await call({ cmd: "env" });
    S.thieuVie = !d.tesseract || !(d.langs || []).includes("vie");
  } catch (e) { S.thieuVie = false; return; }
  if (!S.thieuVie) return;
  const b = $("btn-ocr-warn");
  if (b) { b.classList.remove("hidden"); b.classList.add("flex"); }
  tell("Thiếu gói OCR tiếng Việt",
    "Máy này chưa có gói ngôn ngữ tiếng Việt cho Tesseract, nên app sẽ đọc " +
    "bằng tiếng Anh và sai dấu rất nhiều.\n\n" +
    "Vì từ khóa quyết định dòng nào được giữ, đọc sai có thể GIỮ NHẦM dòng " +
    "đáng lẽ phải che.\n\n" +
    "Hãy chạy ONE-TIME-CAI-TIENG-VIET.bat rồi mở lại app.", "warning");
}

/** Chan cac buoc tu dong khi thieu goi tieng Viet. */
async function chanNeuThieuVie(viec) {
  if (!S.thieuVie) return true;
  return await ask("Thiếu gói OCR tiếng Việt",
    viec + " dựa trên chữ OCR đọc được, mà máy này đang đọc bằng tiếng Anh " +
    "nên sai dấu rất nhiều.\n\nKết quả có thể giữ nhầm dòng phải che. " +
    "Vẫn tiếp tục?", { yes: "Tôi hiểu, vẫn chạy", no: "Dừng lại" });
}

// ------------------------------------------------------------ tạo hàng loạt
/** Che mọi file trong danh sách bằng cùng một bộ từ khóa.

    Ở chế độ này người dùng KHÔNG soát từng dòng, nên phải chặn trước hai tình
    huống dễ mất công vô ích: chưa nhập từ khóa (che sạch mọi thứ) và có mục
    chưa nằm trong danh sách chuẩn (lọc có thể sai). */
async function batchMake() {
  if (S.busy) return;
  if (!S.files.length) {
    tell("Chưa có file", "Hãy thêm ít nhất một file PDF vào danh sách bên trái.");
    return;
  }
  const hang = $("kw-hang").value.trim();
  const nhom = $("kw-nhom").value.trim();
  const kw = [hang && "Hãng: " + hang, nhom && "Nhóm: " + nhom]
    .filter(Boolean).join("   |   ") || "(chưa nhập)";

  if (!hang && !nhom) {
    const ok = await ask("Chưa nhập từ khóa",
      "Không có từ khóa nào nên MỌI dòng trong mọi file sẽ bị che, " +
      "chỉ còn lại tiêu đề, dòng tổng, mộc và chữ ký.\n\nVẫn tiếp tục?",
      { yes: "Vẫn tạo", no: "Để tôi nhập từ khóa" });
    if (!ok) return;
  }

  if (!(await chanNeuThieuVie("Chạy hàng loạt"))) return;
  const style = document.querySelector('input[name="style"]:checked').value;
  const ok = await ask("Tạo hàng loạt",
    `${S.files.length} file sẽ được che bằng cùng một bộ từ khóa:\n${kw}\n\n` +
    `Kiểu che: ${style === "blur" ? "Làm nhoè" : "Tô trắng"}\n` +
    "Mỗi file ra một PDF mới, tên thêm đuôi _da_che. File cũ không bị đụng tới.",
    { icon: "library_books", yes: "Chọn thư mục lưu", no: "Hủy" });
  if (!ok) return;

  const dir = await dialog.open({ directory: true, title: "Lưu các file đã che vào" });
  if (!dir) return;

  status("Đang xử lý hàng loạt...", true);
  try {
    const res = await call({
      cmd: "batch", paths: S.files.map((f) => f.path),
      out_dir: dir, hang, nhom, style,
    });
    const r = res.results || [];
    const done = r.filter((x) => x.ok);
    const fail = r.filter((x) => !x.ok);
    const lines = done.map((x) =>
      `• ${baseName(x.out)} — giữ ${x.keep}/${x.rows} dòng` +
      (x.unparsed && x.unparsed.length
        ? `  ⚠ trang ${x.unparsed.join(", ")} che an toàn toàn bộ` : "") +
      (x.warnings && x.warnings.length
        ? `  ⚠ ${x.warnings.length} mục lạ: ${x.warnings.slice(0, 3).join(", ")}` : ""));
    for (const x of fail) lines.push(`• ${baseName(x.path)} — LỖI: ${x.err}`);

    const suspect = done.filter((x) => !x.keep || (x.warnings || []).length);
    if (suspect.length)
      lines.push("", `Nên mở lại ${suspect.length} file có dấu ⚠ hoặc giữ 0 dòng ` +
                     "để soát bằng mắt trước khi gửi đi.");

    status(`Xong ${done.length}/${r.length} file.`, false);
    tell(fail.length ? "Xong (có lỗi)" : "Xong",
         `Đã lưu vào:\n${dir}\n\n` + lines.join("\n"),
         fail.length ? "warning" : "check_circle");
  } catch (e) {
    status("Lỗi.", false);
    tell("Không tạo được", String(e), "error");
  }
}

// --------------------------------------------------------- danh sách chuẩn
async function loadCatalog() {
  const url = $("cat-url").value.trim();
  localStorage.setItem("catUrl", url);
  $("cat-status").textContent = "Đang tải...";
  $("cat-status").className = "mt-2 text-[11px] text-muted leading-snug";
  try {
    const d = await call({ cmd: "catalog", url });
    $("cat-status").textContent = d.msg;
    $("cat-status").className =
      "mt-2 text-[11px] leading-snug " + (d.ok ? "text-ok" : "text-warn");
    // Danh sách đổi thì kết quả cũ hết hiệu lực — đọc lại file đang mở.
    S.data = null; renderRows();
    if (S.cur) openFile(S.cur);
  } catch (e) {
    $("cat-status").textContent = String(e);
    $("cat-status").className = "mt-2 text-[11px] text-warn leading-snug";
  }
}

async function checkEnv() {
  const d = await call({ cmd: "env" });
  const yes = (b) => (b ? "✔" : "✘");
  tell("Kiểm tra cài đặt", [
    `${yes(d.libs)} Thư viện Python${d.libs ? "" : " — " + d.lib_err}`,
    `${yes(!!d.tesseract)} Tesseract${d.tesseract ? ": " + d.tesseract : ""}`,
    `${yes(d.langs.includes("vie"))} Gói tiếng Việt 'vie'`,
    `${yes(d.langs.includes("eng"))} Gói tiếng Anh 'eng'`,
    `• Số luồng xử lý song song: ${d.workers}`,
    `• Danh sách chuẩn: ${d.catalog.hang} hãng, ${d.catalog.nhom} nhóm`,
  ].join("\n"), d.tesseract && d.langs.includes("vie") ? "check_circle" : "warning");
}

// ------------------------------------------------------------------- gắn nút
$("btn-add").onclick = addFiles;
$("btn-add2").onclick = addFiles;
$("btn-make").onclick = makePdf;
$("btn-env").onclick = checkEnv;
$("btn-cat").onclick = loadCatalog;
$("btn-all").onclick = () => setAll(true);
$("btn-none").onclick = () => setAll(false);
$("btn-apply").onclick = applyKeywords;
$("search").oninput = renderRows;
for (const id of ["kw-hang", "kw-nhom"])
  if (has(id)) $(id).oninput = veNhacApDung;
$("btn-warn").onclick = () => { S.filter = "warn"; renderRows(); };
if (has("pg-prev")) $("pg-prev").onclick = () => goPage(S.pg - 1);
if (has("pg-next")) $("pg-next").onclick = () => goPage(S.pg + 1);
if (has("pg-scroll"))
  $("pg-scroll").addEventListener("scroll", () => {
    clearTimeout(S.pgScrollTimer);
    S.pgScrollTimer = setTimeout(updatePageLabel, 80);
  }, { passive: true });
document.querySelectorAll(".tab").forEach(
  (b) => (b.onclick = () => setTab(b.dataset.tab)));
document.querySelectorAll(".vw").forEach(
  (b) => (b.onclick = () => setView(b.dataset.view)));
if (has("pg-hand")) $("pg-hand").onclick = () => setPan(!S.pan);
if (has("pg-in")) $("pg-in").onclick = () => stepZoom(1);
if (has("pg-out")) $("pg-out").onclick = () => stepZoom(-1);
if (has("pg-fit")) $("pg-fit").onclick = () => setZoom(1);
setPan(localStorage.getItem("pan") !== "0");
napKeoTay();
// Ctrl + lăn chuột: thói quen sẵn có từ trình duyệt và trình đọc PDF.
if (has("pg-scroll"))
  $("pg-scroll").addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    // Truyền vị trí con trỏ: phóng to phải bám chỗ người dùng đang nhìn, không
    // phải bám giữa khung.
    stepZoom(e.deltaY < 0 ? 1 : -1, e.clientX, e.clientY);
  }, { passive: false });

document.querySelectorAll('input[name="style"]').forEach(
  (r) => (r.onchange = () => { if (S.tab === "page") renderPage(); }));
$("btn-theme").onclick = () =>
  applyTheme(!document.documentElement.classList.contains("dark"));
$("btn-batch").onclick = batchMake;

listen("engine-progress", (e) => { if (S.busy) $("status").textContent = e.payload.msg; });

// Kéo thả file vào cửa sổ
window.__TAURI__.event.listen("tauri://drag-drop", (e) => {
  const paths = (e.payload?.paths || []).filter((p) => /\.pdf$/i.test(p));
  if (!paths.length) return;
  for (const p of paths)
    if (!S.files.some((f) => f.path === p))
      S.files.push({ path: p, name: baseName(p), pages: null });
  renderFiles();
  if (!S.cur && S.files.length) openFile(S.files[0].path);
});

// ------------------------------------------------------------------ khởi động
/** Mở sẵn các PDF truyền qua dòng lệnh (kéo thả lên exe, hoặc "Open with"). */
async function openStartupFiles() {
  try {
    const a = await invoke("startup_args");
    if (a.hang) $("kw-hang").value = a.hang;
    if (a.nhom) $("kw-nhom").value = a.nhom;
    if (!a.files || !a.files.length) return;
    for (const p of a.files)
      if (!S.files.some((f) => f.path === p))
        S.files.push({ path: p, name: baseName(p), pages: null });
    renderFiles();
    openFile(S.files[0].path);
  } catch (e) { /* bản dựng cũ chưa có lệnh này */ }
}

openTool(S.tool);
// ------------------------------------------------- hướng dẫn dựng Google Sheet
/** Chép mã Apps Script vào bộ nhớ tạm.

    Có hai đường: API bộ nhớ tạm của trình duyệt, và cách cũ qua một ô nhập ẩn.
    WebView2 trong app đóng gói không phải lúc nào cũng cho dùng đường thứ nhất,
    mà bước này mà hỏng thì người dùng kẹt hẳn — không có mã để dán. */
async function chepMaScript() {
  const ma = window.APPS_SCRIPT || "";
  let ok = false;
  try {
    await navigator.clipboard.writeText(ma);
    ok = true;
  } catch (e) {
    try {
      const ta = document.createElement("textarea");
      ta.value = ma;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand("copy");
      document.body.removeChild(ta);
    } catch (e2) { ok = false; }
  }
  setText("guide-copy-txt", ok ? "Đã chép — dán vào Apps Script" : "Không chép được");
  setTimeout(() => setText("guide-copy-txt", "Chép mã script"), 2600);
}

let _guideTruoc = null;

function showGuide(on) {
  const g = $("guide");
  if (!g) return;
  g.setAttribute("role", "dialog");
  g.setAttribute("aria-modal", "true");
  g.classList.toggle("hidden", !on);
  if (on) {
    _guideTruoc = document.activeElement;
    if ($("guide-ok")) $("guide-ok").focus();
  } else if (_guideTruoc && _guideTruoc.focus) {
    _guideTruoc.focus();
    _guideTruoc = null;
  }
}

// Esc dong hop dang mo. Bat o giai doan bat de khong bi o nhap nuot mat.
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const g = $("guide");
  if (g && !g.classList.contains("hidden")) { e.preventDefault(); showGuide(false); }
}, true);

if (has("btn-guide")) $("btn-guide").onclick = () => showGuide(true);
if (has("guide-x")) $("guide-x").onclick = () => showGuide(false);
if (has("guide-ok")) $("guide-ok").onclick = () => showGuide(false);
if (has("guide-copy")) $("guide-copy").onclick = chepMaScript;
if (has("guide"))
  $("guide").addEventListener("click", (e) => {
    if (e.target === $("guide")) showGuide(false);   // bấm ra ngoài để đóng
  });

applyTheme(localStorage.getItem("dark") === "1");
/** Lấy lại URL Google Sheet đã dán lần trước.

    Ưu tiên bản lưu của trình duyệt nhúng (nhanh, không phải chờ lõi xử lý), không
    có thì hỏi lõi — nó giữ URL trong `~/.ck_hub/cau-hinh.json`, còn nguyên kể cả
    khi dữ liệu trình duyệt nhúng bị xoá. Người dùng chỉ phải dán MỘT LẦN. */
async function nhoUrlDanhSach() {
  let url = localStorage.getItem("catUrl") || "";
  if (!url) {
    try {
      const d = await call({ cmd: "env" });
      url = (d && d.catalog_url) || "";
      if (url) localStorage.setItem("catUrl", url);
    } catch (e) { /* lõi chưa sẵn sàng thì thôi */ }
  }
  if (!url) return;
  $("cat-url").value = url;
  loadCatalog();
}
renderFiles();
renderRows();
setTab(localStorage.getItem("tab") || "rows");
setView("masked");
setZoom(1);
nhoUrlDanhSach();
kiemTraOCR();
openStartupFiles();
