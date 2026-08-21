// Vỏ Tauri cho app che dòng PDF.
//
// Phần xử lý ảnh/OCR vẫn là Python (đã kiểm chứng 97.4% ô đúng, 0 rò rỉ) chạy
// như một tiến trình phụ. Rust ở đây chỉ làm ba việc: bật tiến trình đó, chuyển
// lệnh JSON qua lại, và bắn sự kiện tiến độ lên giao diện.
//
// Viết lại phần OCR bằng Rust sẽ không nhanh hơn: đo được ~88% thời gian nằm
// trong Tesseract (tiến trình riêng) và ~12% trong OpenCV — Rust gọi cùng thư
// viện đó với cùng tốc độ.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};

use serde_json::{json, Value};
use tauri::{Emitter, Manager};

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Cầu nối tới tiến trình Python: một đầu ghi lệnh, một bảng chờ kết quả.
struct Engine {
    stdin: Mutex<ChildStdin>,
    pending: Arc<Mutex<HashMap<u64, Sender<Value>>>>,
    next_id: AtomicU64,
    _child: Mutex<Child>,
}

impl Engine {
    /// Gửi một lệnh rồi chờ đúng kết quả mang cùng id.
    fn call(&self, mut req: Value) -> Result<Value, String> {
        let id = self.next_id.fetch_add(1, Ordering::SeqCst);
        req["id"] = json!(id);
        let (tx, rx) = channel();
        self.pending.lock().unwrap().insert(id, tx);

        {
            let mut w = self.stdin.lock().unwrap();
            writeln!(w, "{}", req).map_err(|e| format!("không gửi được lệnh: {e}"))?;
            w.flush().map_err(|e| format!("không gửi được lệnh: {e}"))?;
        }

        // OCR một file dày có thể mất vài phút; đừng đặt hạn quá ngắn.
        let msg = rx
            .recv_timeout(std::time::Duration::from_secs(1800))
            .map_err(|_| "lõi xử lý không trả lời (quá 30 phút)".to_string())?;

        if msg["type"] == "error" {
            return Err(msg["msg"].as_str().unwrap_or("lỗi không rõ").to_string());
        }
        Ok(msg["data"].clone())
    }
}

/// Tìm tiến trình phụ: ưu tiên bản đóng gói .exe, không có thì chạy bằng Python.
fn sidecar_command(app: &tauri::AppHandle) -> Result<Command, String> {
    let res = app
        .path()
        .resource_dir()
        .map_err(|e| format!("không tìm được thư mục tài nguyên: {e}"))?;

    let packed = res.join("engine").join("che_dong_sidecar.exe");
    if packed.exists() {
        return Ok(Command::new(packed));
    }

    // Bản phát hành BẮT BUỘC dùng lõi đóng gói kèm. Rơi về .py là chạy Python
    // của máy tìm qua PATH và tìm script theo thư mục làm việc — trên máy người
    // dùng thì hoặc không chạy được, hoặc chạy nhầm thứ người khác đặt sẵn.
    #[cfg(not(debug_assertions))]
    {
        return Err(format!(
            "Thiếu lõi xử lý: {}. Hãy cài lại app.",
            packed.display()
        ));
    }

    // Lúc phát triển: chạy thẳng file .py bằng Python của máy.
    let script = ["engine/che_dong_sidecar.py", "../engine/che_dong_sidecar.py"]
        .iter()
        .map(std::path::PathBuf::from)
        .chain(std::iter::once(res.join("engine").join("che_dong_sidecar.py")))
        .find(|p| p.exists())
        .ok_or_else(|| "không tìm thấy che_dong_sidecar.py".to_string())?;

    let py = if cfg!(windows) { "python" } else { "python3" };
    let mut c = Command::new(py);
    c.arg("-u").arg(script);
    Ok(c)
}

fn start_engine(app: &tauri::AppHandle) -> Result<Engine, String> {
    let mut cmd = sidecar_command(app)?;
    cmd.stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env("PYTHONIOENCODING", "utf-8")
        .env("PYTHONUTF8", "1");
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW); // đừng nháy cửa sổ console đen

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("không bật được lõi xử lý: {e}"))?;

    let stdout = child.stdout.take().ok_or("không đọc được đầu ra")?;
    let stderr = child.stderr.take().ok_or("không đọc được lỗi")?;
    let stdin = child.stdin.take().ok_or("không ghi được đầu vào")?;

    let pending: Arc<Mutex<HashMap<u64, Sender<Value>>>> =
        Arc::new(Mutex::new(HashMap::new()));

    // Luồng đọc: tách tiến độ (bắn lên giao diện) khỏi kết quả (trả cho lệnh).
    {
        let pending = pending.clone();
        let app = app.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                let Ok(msg) = serde_json::from_str::<Value>(&line) else {
                    continue;
                };
                match msg["type"].as_str() {
                    Some("progress") => {
                        let _ = app.emit("engine-progress", msg.clone());
                    }
                    Some("ready") => {
                        let _ = app.emit("engine-ready", msg.clone());
                    }
                    _ => {
                        if let Some(id) = msg["id"].as_u64() {
                            if let Some(tx) = pending.lock().unwrap().remove(&id) {
                                let _ = tx.send(msg);
                            }
                        }
                    }
                }
            }

            // Vòng lặp chỉ kết thúc khi tiến trình phụ đã chết (hết bộ nhớ, bị
            // tắt...). Không báo cho các lệnh đang chờ thì giao diện đứng im
            // tới lúc hết hạn 30 phút rồi mới hiện lỗi.
            let mut cho = pending.lock().unwrap();
            for (_id, tx) in cho.drain() {
                let _ = tx.send(json!({
                    "type": "error",
                    "msg": "Lõi xử lý đã dừng giữa chừng — có thể do file quá lớn. Hãy mở lại app và thử từng file một."
                }));
            }
        });
    }

    // Lỗi của Python đi ra stderr — chuyển vào log để còn dò được.
    std::thread::spawn(move || {
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            eprintln!("[engine] {line}");
        }
    });

    Ok(Engine {
        stdin: Mutex::new(stdin),
        pending,
        next_id: AtomicU64::new(1),
        _child: Mutex::new(child),
    })
}

#[tauri::command]
fn engine(state: tauri::State<'_, Engine>, req: Value) -> Result<Value, String> {
    state.call(req)
}

/// Tham số dòng lệnh: các file PDF (kéo thả lên biểu tượng app hoặc "Open with")
/// và từ khóa lọc sẵn, dạng `che-dong-pdf.exe a.pdf --hang="Apple,LG" --nhom="..."`.
#[tauri::command]
fn startup_args() -> Value {
    let mut files: Vec<String> = Vec::new();
    let (mut hang, mut nhom) = (String::new(), String::new());
    for a in std::env::args().skip(1) {
        if let Some(v) = a.strip_prefix("--hang=") {
            hang = v.to_string();
        } else if let Some(v) = a.strip_prefix("--nhom=") {
            nhom = v.to_string();
        } else if a.to_lowercase().ends_with(".pdf")
            && std::path::Path::new(&a).exists()
        {
            files.push(a);
        }
    }
    json!({ "files": files, "hang": hang, "nhom": nhom })
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let handle = app.handle().clone();
            let eng = start_engine(&handle)?;
            app.manage(eng);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![engine, startup_args])
        .run(tauri::generate_context!())
        .expect("không khởi động được cửa sổ");
}
