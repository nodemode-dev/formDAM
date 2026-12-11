#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::sync::Mutex;

use tauri::menu::{AboutMetadataBuilder, MenuBuilder, MenuItem, PredefinedMenuItem, SubmenuBuilder};
use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};

use tauri::image::Image;
use tauri::tray::{TrayIcon, TrayIconBuilder};
use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_dialog::FilePath;
use tauri_plugin_dialog::DialogExt;

#[cfg(target_os = "linux")]
mod desktop_entry;
mod engine_start;
#[cfg(target_os = "linux")]
mod system_wayland;
mod ui_scale;
#[cfg(windows)]
mod win_job;

struct Backend(Mutex<Option<Child>>);
struct Tray(Mutex<Option<TrayIcon>>);
static TRAY_ENABLED: AtomicBool = AtomicBool::new(false);
static ENGINE_PORT: AtomicU16 = AtomicU16::new(0);
static SHELL_KEY: std::sync::OnceLock<String> = std::sync::OnceLock::new();

fn shell_key() -> &'static str {
    SHELL_KEY.get_or_init(|| {
        use std::io::Read;
        let mut bytes = [0u8; 32];
        let filled = std::fs::File::open("/dev/urandom")
            .and_then(|mut f| f.read_exact(&mut bytes))
            .is_ok();
        if !filled {
            use std::hash::{BuildHasher, Hasher};
            for chunk in bytes.chunks_mut(8) {
                let mut h = std::collections::hash_map::RandomState::new().build_hasher();
                h.write_u128(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0));
                chunk.copy_from_slice(&h.finish().to_le_bytes()[..chunk.len()]);
            }
        }
        bytes.iter().map(|b| format!("{b:02x}")).collect()
    })
}

const MEDIA_EXTS: &[&str] = &[
    "jpg", "jpeg", "png", "heic", "heif", "gif", "webp", "tif", "tiff", "bmp",
    "dng", "mov", "mp4", "m4v", "webm", "mkv", "3gp", "avi", "avif", "mts",
    "cr2", "cr3", "crw", "nef", "nrw", "arw", "srf", "sr2", "raf", "orf", "rw2", "rwl", "pef",
    "srw", "x3f", "3fr", "iiq", "erf", "kdc", "dcr", "mos", "mrw",
];

fn paths_to_strings(paths: Vec<FilePath>) -> Vec<String> {
    paths
        .into_iter()
        .filter_map(|p| p.into_path().ok())
        .map(|p| p.to_string_lossy().to_string())
        .collect()
}

fn post_import(paths: Vec<String>) {
    let port = ENGINE_PORT.load(Ordering::Relaxed);
    if port == 0 || paths.is_empty() {
        return;
    }
    engine_post(
        port,
        "/api/import",
        serde_json::json!({ "path": paths[0], "paths": paths }),
    );
}

fn set_tray(handle: &tauri::AppHandle, enabled: bool) {
    TRAY_ENABLED.store(enabled, Ordering::Relaxed);
    let slot = handle.state::<Tray>();
    let mut guard = slot.0.lock().unwrap();
    if !enabled {
        if let Some(tray) = guard.take() {
            let _ = tray.set_visible(false);
        }
        return;
    }
    if guard.is_some() {
        return;
    }
    let build = || -> tauri::Result<TrayIcon> {
        let icon = Image::from_bytes(include_bytes!("../icons/menubar/trayTemplate@2x.png"))?;
        let menu = MenuBuilder::new(handle)
            .text("tray-open", "Open formDAM")
            .separator()
            .text("tray-import-files", "Import Photos & Videos...")
            .text("tray-import-folder", "Import Folder...")
            .separator()
            .text("tray-quit", "Quit formDAM")
            .build()?;
        TrayIconBuilder::with_id("dam-tray")
            .icon(icon)
            .icon_as_template(true)
            .menu(&menu)
            .on_menu_event(|app, event| {
                use tauri_plugin_dialog::DialogExt;
                match event.id().as_ref() {
                    "tray-open" => {
                        if let Some(win) = app.get_webview_window("main") {
                            let _ = win.show();
                            let _ = win.unminimize();
                            let _ = win.set_focus();
                        }
                    }
                    "tray-import-files" => {
                        let mut dialog = app.dialog().file();
                        dialog = dialog.add_filter("Photos & Videos", MEDIA_EXTS);
                        dialog.pick_files(|paths| {
                            if let Some(list) = paths {
                                post_import(paths_to_strings(list));
                            }
                        });
                    }
                    "tray-import-folder" => {
                        app.dialog().file().pick_folder(|folder| {
                            if let Some(path) = folder {
                                post_import(paths_to_strings(vec![path]));
                            }
                        });
                    }
                    "tray-quit" => {
                        kill_backend(app);
                        std::process::exit(0);
                    }
                    _ => {}
                }
            })
            .build(handle)
    };
    match build() {
        Ok(tray) => {
            guard.replace(tray);
        }
        Err(_) => {
            TRAY_ENABLED.store(false, Ordering::Relaxed);
        }
    }
}

const AIR_FALLBACK: (f64, f64) = (1323.0, 860.0);

fn kill_backend(handle: &tauri::AppHandle) {
    if let Some(mut child) = handle.state::<Backend>().0.lock().unwrap().take() {
        #[cfg(windows)]
        win_job::end();
        let _ = child.kill();
        let _ = child.wait();
    }
}

const KC_SERVICE: &str = "ai.nodemode.dam.vault";
const KC_ACCOUNT: &str = "dam";
#[cfg(target_os = "macos")]
const KC_LEGACY: (&str, &str) = ("ai.nodemode.damp.vault", "damp");
#[cfg(target_os = "linux")]
const POLKIT_ACTION: &str = "ai.nodemode.formdam.unlock";
#[cfg(target_os = "linux")]
const POLKIT_POLICY: &str = "/usr/share/polkit-1/actions/ai.nodemode.formdam.policy";

#[cfg(target_os = "linux")]
const DESKTOP: desktop_entry::Spec = desktop_entry::Spec {
    id: "ai.nodemode.dam",
    name: "FormDAM",
    comment: "A library for every photo, video and asset you keep.",
    categories: "Graphics;Photography;",
};

#[cfg(target_os = "linux")]
fn desktop_entry_status(handle: &tauri::AppHandle) -> serde_json::Value {
    let state = handle.state::<desktop_entry::DesktopEntry>();
    serde_json::to_value(desktop_entry::status(handle, &state, &DESKTOP)).unwrap_or_default()
}

#[cfg(not(target_os = "linux"))]
fn desktop_entry_status(_handle: &tauri::AppHandle) -> serde_json::Value {
    serde_json::json!({ "outcome": "none", "appimage": false, "enabled": false, "path": "" })
}

#[cfg(target_os = "linux")]
fn desktop_entry_set(handle: &tauri::AppHandle, on: bool) {
    let _ = desktop_entry::set_enabled(handle, &DESKTOP, on);
}

#[cfg(not(target_os = "linux"))]
fn desktop_entry_set(_handle: &tauri::AppHandle, _on: bool) {}

#[cfg(target_os = "macos")]
fn bio_available() -> bool {
    use objc2_local_authentication::{LAContext, LAPolicy};
    let ctx = unsafe { LAContext::new() };
    unsafe {
        ctx.canEvaluatePolicy_error(LAPolicy::DeviceOwnerAuthenticationWithBiometrics)
            .is_ok()
    }
}

#[cfg(windows)]
fn bio_available() -> bool {
    use windows::Security::Credentials::UI::{UserConsentVerifier, UserConsentVerifierAvailability};
    UserConsentVerifier::CheckAvailabilityAsync()
        .and_then(|op| op.get())
        .map(|state| state == UserConsentVerifierAvailability::Available)
        .unwrap_or(false)
}

#[cfg(target_os = "linux")]
fn bio_available() -> bool {
    std::path::Path::new(POLKIT_POLICY).is_file()
        && Command::new("pkcheck")
            .arg("--version")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
}

#[cfg(not(any(target_os = "macos", windows, target_os = "linux")))]
fn bio_available() -> bool {
    false
}

#[cfg(target_os = "macos")]
fn bio_evaluate(reason: &str) -> bool {
    use block2::RcBlock;
    use objc2_foundation::NSString;
    use objc2_local_authentication::{LAContext, LAPolicy};

    let ctx = unsafe { LAContext::new() };
    if unsafe {
        ctx.canEvaluatePolicy_error(LAPolicy::DeviceOwnerAuthenticationWithBiometrics)
            .is_err()
    } {
        return false;
    }
    let (tx, rx) = mpsc::channel::<bool>();
    let block = RcBlock::new(
        move |success: objc2::runtime::Bool, _err: *mut objc2_foundation::NSError| {
            let _ = tx.send(success.as_bool());
        },
    );
    let ns_reason = NSString::from_str(reason);
    unsafe {
        ctx.evaluatePolicy_localizedReason_reply(
            LAPolicy::DeviceOwnerAuthenticationWithBiometrics,
            &ns_reason,
            &block,
        );
    }
    let outcome = rx
        .recv_timeout(std::time::Duration::from_secs(120))
        .unwrap_or(false);
    drop(ctx);
    outcome
}

#[cfg(windows)]
fn bio_evaluate(reason: &str) -> bool {
    use windows::core::{factory, HSTRING};
    use windows::Security::Credentials::UI::{UserConsentVerificationResult, UserConsentVerifier};
    use windows_future::IAsyncOperation;
    use windows::Win32::System::WinRT::IUserConsentVerifierInterop;

    if !bio_available() {
        return false;
    }
    let Some(hwnd) = HANDLE
        .get()
        .and_then(|h| h.get_webview_window("main"))
        .and_then(|w| w.hwnd().ok())
    else {
        return false;
    };
    let Ok(interop) = factory::<UserConsentVerifier, IUserConsentVerifierInterop>() else {
        return false;
    };
    let op: windows::core::Result<IAsyncOperation<UserConsentVerificationResult>> =
        unsafe { interop.RequestVerificationForWindowAsync(hwnd, &HSTRING::from(reason)) };
    op.and_then(|op| op.get())
        .map(|result| result == UserConsentVerificationResult::Verified)
        .unwrap_or(false)
}

#[cfg(target_os = "linux")]
fn bio_evaluate(_reason: &str) -> bool {
    if !bio_available() {
        return false;
    }
    let pid = std::process::id();
    let start = std::fs::read_to_string("/proc/self/stat")
        .ok()
        .and_then(|stat| {
            stat.rsplit_once(')')
                .and_then(|(_, rest)| rest.split_whitespace().nth(19).map(str::to_string))
        });
    let uid = std::fs::read_to_string("/proc/self/status").ok().and_then(|status| {
        status
            .lines()
            .find(|line| line.starts_with("Uid:"))
            .and_then(|line| line.split_whitespace().nth(1).map(str::to_string))
    });
    let subject = match (start, uid) {
        (Some(start), Some(uid)) => format!("{pid},{start},{uid}"),
        _ => pid.to_string(),
    };
    Command::new("pkcheck")
        .args(["--action-id", POLKIT_ACTION, "--process", &subject, "--allow-user-interaction"])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

#[cfg(not(any(target_os = "macos", windows, target_os = "linux")))]
fn bio_evaluate(_reason: &str) -> bool {
    false
}

#[cfg(target_os = "macos")]
fn kc_present() -> bool {
    use security_framework::item::{ItemClass, ItemSearchOptions};
    [(KC_SERVICE, KC_ACCOUNT), KC_LEGACY].iter().any(|(service, account)| {
        ItemSearchOptions::new()
            .class(ItemClass::generic_password())
            .service(service)
            .account(account)
            .load_attributes(true)
            .limit(1)
            .search()
            .map(|found| !found.is_empty())
            .unwrap_or(false)
    })
}

#[cfg(any(windows, target_os = "linux"))]
fn kc_entry() -> Option<keyring::Entry> {
    keyring::Entry::new(KC_SERVICE, KC_ACCOUNT).ok()
}

#[cfg(any(windows, target_os = "linux"))]
fn kc_present() -> bool {
    kc_read().is_some()
}

#[cfg(not(any(target_os = "macos", windows, target_os = "linux")))]
fn kc_present() -> bool {
    false
}

#[cfg(target_os = "macos")]
fn kc_read() -> Option<String> {
    let read = |service: &str, account: &str| {
        security_framework::passwords::get_generic_password(service, account)
            .ok()
            .and_then(|bytes| String::from_utf8(bytes).ok())
    };
    if let Some(found) = read(KC_SERVICE, KC_ACCOUNT) {
        return Some(found);
    }
    let legacy = read(KC_LEGACY.0, KC_LEGACY.1)?;
    if kc_write(&legacy) {
        let _ = security_framework::passwords::delete_generic_password(KC_LEGACY.0, KC_LEGACY.1);
    }
    Some(legacy)
}

#[cfg(any(windows, target_os = "linux"))]
fn kc_read() -> Option<String> {
    kc_entry()?.get_password().ok()
}

#[cfg(not(any(target_os = "macos", windows, target_os = "linux")))]
fn kc_read() -> Option<String> {
    None
}

#[cfg(target_os = "macos")]
fn kc_write(passkey: &str) -> bool {
    security_framework::passwords::set_generic_password(KC_SERVICE, KC_ACCOUNT, passkey.as_bytes())
        .is_ok()
}

#[cfg(any(windows, target_os = "linux"))]
fn kc_write(passkey: &str) -> bool {
    kc_entry()
        .map(|entry| entry.set_password(passkey).is_ok())
        .unwrap_or(false)
}

#[cfg(not(any(target_os = "macos", windows, target_os = "linux")))]
fn kc_write(_passkey: &str) -> bool {
    false
}

fn engine_post(port: u16, path: &str, body: serde_json::Value) {
    let _ = ureq::post(&format!("http://127.0.0.1:{port}{path}"))
        .set("x-dam-local", "1")
        .set("x-dam-shell", shell_key())
        .timeout(std::time::Duration::from_secs(10))
        .send_json(body);
}

fn engine_get(port: u16, path: &str) -> Option<serde_json::Value> {
    ureq::get(&format!("http://127.0.0.1:{port}{path}"))
        .set("x-dam-local", "1")
        .set("x-dam-shell", shell_key())
        .timeout(std::time::Duration::from_secs(10))
        .call()
        .ok()
        .and_then(|res| res.into_json::<serde_json::Value>().ok())
}

static SHOWN: AtomicBool = AtomicBool::new(false);
static DIAG_OPAQUE: AtomicBool = AtomicBool::new(true);
static DIAG_WV: AtomicBool = AtomicBool::new(false);
static DIAG_KVC: AtomicBool = AtomicBool::new(false);
static DIAG_UNDER: AtomicBool = AtomicBool::new(false);

#[cfg(target_os = "macos")]
fn clear_webview_backdrop(handle: &tauri::AppHandle) {
    use objc2::msg_send;
    use objc2::runtime::AnyObject;
    let Some(win) = handle.get_webview_window("main") else { return };
    if let Ok(ptr) = win.ns_window() {
        let ns = unsafe { &*(ptr as *const objc2_app_kit::NSWindow) };
        let clear = objc2_app_kit::NSColor::clearColor();
        ns.setOpaque(false);
        ns.setBackgroundColor(Some(&clear));
        DIAG_OPAQUE.store(ns.isOpaque(), Ordering::Relaxed);
        ns.setAlphaValue(1.0);
        ns.setHasShadow(false);
    }
    let _ = win.with_webview(|webview| {
        let wk: *mut AnyObject = webview.inner().cast();
        if wk.is_null() {
            return;
        }
        DIAG_WV.store(true, Ordering::Relaxed);
        let wk = unsafe { &*wk };
        unsafe {
            let no = objc2_foundation::NSNumber::new_bool(false);
            let key = objc2_foundation::NSString::from_str("drawsBackground");
            let _: () = msg_send![wk, setValue: &*no, forKey: &*key];
            let read: *mut AnyObject = msg_send![wk, valueForKey: &*key];
            let draws: bool = if read.is_null() { false } else { msg_send![&*read, boolValue] };
            DIAG_KVC.store(!draws, Ordering::Relaxed);
            let sel = objc2::sel!(setUnderPageBackgroundColor:);
            let responds: bool = msg_send![wk, respondsToSelector: sel];
            if responds {
                let clear = objc2_app_kit::NSColor::clearColor();
                let _: () = msg_send![wk, setUnderPageBackgroundColor: &*clear];
            }
            DIAG_UNDER.store(responds, Ordering::Relaxed);
        }
    });
}

#[cfg(not(target_os = "macos"))]
fn clear_webview_backdrop(_handle: &tauri::AppHandle) {}

fn glass_diag() -> String {
    format!(
        "win_opaque={} webviews={} kvc_bg={} underpage={}",
        u8::from(DIAG_OPAQUE.load(Ordering::Relaxed)),
        u8::from(DIAG_WV.load(Ordering::Relaxed)),
        u8::from(DIAG_KVC.load(Ordering::Relaxed)),
        u8::from(DIAG_UNDER.load(Ordering::Relaxed)),
    )
}

#[cfg(target_os = "macos")]
fn set_window_blur(handle: &tauri::AppHandle, radius: i32) {
    // Shaped desktop blur: the system effect view is the ONE blur macOS can
    // clip to rounded corners (CGS blur is bound to the square window bounds
    // & showed as a ghost square corner). UnderWindowBackground blurs the
    // desktop behind the window; radius matches --win-radius; state Active
    // keeps it while unfocused. Backdrop re-cleared after, per the round-32
    // ordering lesson.
    let Some(win) = handle.get_webview_window("main") else { return };
    if radius > 0 {
        let effects = tauri::window::EffectsBuilder::new()
            .effect(tauri::window::Effect::UnderWindowBackground)
            .state(tauri::window::EffectState::Active)
            .radius(12.0)
            .build();
        let _ = win.set_effects(effects);
    } else {
        let _ = win.set_effects(None);
    }
    clear_webview_backdrop(handle);
}

#[cfg(not(target_os = "macos"))]
fn set_window_blur(_handle: &tauri::AppHandle, _radius: i32) {}

fn handle_ctrl_line(port: u16, line: &str) {
    let mut parts = line.split_whitespace();
    let _tag = parts.next();
    let kind = parts.next().unwrap_or("");
    let nonce = parts.next().unwrap_or("").to_string();
    if nonce.is_empty() {
        return;
    }
    match kind {
        "BIOUNLOCK" => {
            let ok = bio_evaluate("unlock formDAM private items");
            let passkey = if ok { kc_read() } else { None };
            engine_post(
                port,
                "/api/internal/bio/result",
                serde_json::json!({
                    "nonce": nonce,
                    "ok": ok && passkey.is_some(),
                    "passkey": passkey,
                    "stored": kc_present(),
                }),
            );
        }
        "WINSHOW" => {
            let _ = HANDLE.get().map(|h| {
                let h2 = h.clone();
                h.run_on_main_thread(move || {
                    clear_webview_backdrop(&h2);
                    if let Some(win) = h2.get_webview_window("main") {
                        let _ = win.show();
                        let _ = win.set_focus();
                    }
                    SHOWN.store(true, Ordering::Relaxed);
                })
            });
        }
        "WINCLEAR" => {
            let _ = HANDLE.get().map(|h| {
                let h2 = h.clone();
                h.run_on_main_thread(move || clear_webview_backdrop(&h2))
            });
        }
        "WINBLUR" => {
            if let Ok(radius) = nonce.parse::<i32>() {
                let _ = HANDLE.get().map(|h| {
                    let h2 = h.clone();
                    h.run_on_main_thread(move || set_window_blur(&h2, radius))
                });
            }
        }
        "UISCALE" => {
            if let Ok(scale) = nonce.parse::<f64>() {
                let _ = HANDLE.get().map(|h| {
                    let h2 = h.clone();
                    h.run_on_main_thread(move || {
                        let _ = ui_scale::ui_scale_set(h2, scale);
                    })
                });
            }
        }
        "TRAYSET" => {
            let enabled = nonce == "1";
            let _ = HANDLE.get().map(|h| {
                let h2 = h.clone();
                h.run_on_main_thread(move || set_tray(&h2, enabled))
            });
        }
        "KCSTORE" => {
            let passkey = engine_get(port, &format!("/api/internal/bio/pending/{nonce}"))
                .and_then(|v| v.get("passkey").and_then(|p| p.as_str().map(str::to_string)));
            let ok = passkey.as_deref().map(kc_write).unwrap_or(false);
            engine_post(
                port,
                "/api/internal/bio/result",
                serde_json::json!({ "nonce": nonce, "ok": ok, "stored": kc_present() }),
            );
        }
        "DESKTOPON" | "DESKTOPOFF" => {
            if let Some(h) = HANDLE.get() {
                desktop_entry_set(h, kind == "DESKTOPON");
                engine_post(
                    port,
                    "/api/internal/shell/display",
                    serde_json::json!({ "nonce": nonce, "desktop_entry": desktop_entry_status(h) }),
                );
            }
        }
        _ => {}
    }
}

fn backend_command(handle: &tauri::AppHandle) -> Result<Command, engine_start::Failure> {
    let resources = handle
        .path()
        .resource_dir()
        .map_err(|e| engine_start::Failure::NotStarted(format!("no resource dir: {e}")))?;
    let dir = resources.join("formdam-backend");
    let bin = dir.join(format!("formdam-backend{}", std::env::consts::EXE_SUFFIX));
    if !bin.is_file() {
        return Err(engine_start::Failure::Missing);
    }
    let mut cmd = Command::new(&bin);
    cmd.current_dir(&dir)
        .env("FORMDAM_PORT", "0")
        .env("FORMDAM_SHELL_KEY", shell_key())
        .env(engine_start::SHELL_ENV, std::process::id().to_string())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    Ok(cmd)
}

fn forward_lines<R: std::io::Read + Send + 'static>(stream: R, tx: mpsc::Sender<String>) {
    std::thread::spawn(move || {
        for line in BufReader::new(stream).split(b'\n') {
            let Ok(bytes) = line else { break };
            if tx.send(String::from_utf8_lossy(&bytes).trim_end_matches('\r').to_string()).is_err() {
                break;
            }
        }
    });
}

fn start_engine(handle: &tauri::AppHandle) -> Result<mpsc::Receiver<String>, engine_start::Failure> {
    let mut child = backend_command(handle)?
        .spawn()
        .map_err(|e| engine_start::Failure::NotStarted(e.to_string()))?;
    #[cfg(windows)]
    win_job::hold(&child);
    let (tx, rx) = mpsc::channel::<String>();
    if let Some(stdout) = child.stdout.take() {
        forward_lines(stdout, tx.clone());
    }
    if let Some(stderr) = child.stderr.take() {
        forward_lines(stderr, tx);
    }
    handle.state::<Backend>().0.lock().unwrap().replace(child);
    Ok(rx)
}

fn read_port(rx: &mpsc::Receiver<String>, tail: &mut engine_start::Tail, secret: &str) -> Result<u16, engine_start::Failure> {
    let pattern = regex::Regex::new(r"http://127\.0\.0\.1:(\d+)").unwrap();
    let until = std::time::Instant::now() + engine_start::Wait::Address.limit();
    loop {
        let left = until.saturating_duration_since(std::time::Instant::now());
        if left.is_zero() {
            return Err(engine_start::Failure::TimedOut(engine_start::Wait::Address));
        }
        let line = match rx.recv_timeout(left) {
            Ok(line) => line,
            Err(mpsc::RecvTimeoutError::Timeout) => return Err(engine_start::Failure::TimedOut(engine_start::Wait::Address)),
            Err(mpsc::RecvTimeoutError::Disconnected) => return Err(engine_start::Failure::Stopped(None)),
        };
        tail.push(&line, secret);
        if let Some(found) = pattern.captures(&line).and_then(|captures| captures[1].parse::<u16>().ok()) {
            return Ok(found);
        }
    }
}

fn engine_exit_code(handle: &tauri::AppHandle) -> Option<i32> {
    let state = handle.state::<Backend>();
    let mut waited = std::time::Duration::ZERO;
    while waited < engine_start::EXIT_WAIT {
        if let Ok(mut slot) = state.0.lock() {
            let seen = slot.as_mut().map(|child| child.try_wait());
            match seen {
                Some(Ok(Some(status))) => return status.code(),
                Some(Ok(None)) => {}
                _ => return None,
            };
        }
        std::thread::sleep(engine_start::EXIT_STEP);
        waited += engine_start::EXIT_STEP;
    }
    None
}

fn engine_failed(handle: &tauri::AppHandle, failure: engine_start::Failure, tail: &engine_start::Tail) {
    let failure = match failure {
        engine_start::Failure::Stopped(None) => engine_start::Failure::Stopped(engine_exit_code(handle)),
        other => other,
    };
    let text = engine_start::message(&failure, &tail.lines(), engine_start::engine_log().as_deref());
    let _ = handle
        .dialog()
        .message(text)
        .title(engine_start::APP)
        .kind(tauri_plugin_dialog::MessageDialogKind::Error)
        .blocking_show();
    kill_backend(handle);
    std::process::exit(1);
}

static HANDLE: std::sync::OnceLock<tauri::AppHandle> = std::sync::OnceLock::new();

fn main() {
    #[cfg(target_os = "linux")]
    system_wayland::use_system_wayland();
    let builder = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Backend(Mutex::new(None)))
        .manage(Tray(Mutex::new(None)));
    #[cfg(target_os = "linux")]
    let builder = builder.manage(desktop_entry::DesktopEntry::default());
    let app = builder
        .setup(|app| {
            let handle = app.handle().clone();
            let _ = HANDLE.set(handle.clone());
            #[cfg(target_os = "linux")]
            desktop_entry::sync(&handle, &DESKTOP);

            let about = AboutMetadataBuilder::new()
                .name(Some("FormDAM"))
                .version(Some(env!("CARGO_PKG_VERSION")))
                .comments(Some("Local-first digital asset manager for photos & video"))
                .build();
            let app_menu = SubmenuBuilder::new(app, "FormDAM")
                .about(Some(about))
                .separator()
                .text("open-settings", "Settings...")
                .separator()
                .services()
                .separator()
                .hide()
                .hide_others()
                .show_all()
                .separator()
                .quit()
                .build()?;
            let edit_menu = SubmenuBuilder::new(app, "Edit")
                .undo()
                .redo()
                .separator()
                .cut()
                .copy()
                .paste()
                .select_all()
                .build()?;
            let zoom_keys: [Option<&str>; 3] = if cfg!(target_os = "macos") {
                [Some("CmdOrCtrl+="), Some("CmdOrCtrl+-"), Some("CmdOrCtrl+0")]
            } else {
                [None; 3]
            };
            let view_menu = SubmenuBuilder::new(app, "View")
                .item(&MenuItem::with_id(app, "view-zoom-in", "Zoom In", true, zoom_keys[0])?)
                .item(&MenuItem::with_id(app, "view-zoom-out", "Zoom Out", true, zoom_keys[1])?)
                .item(&MenuItem::with_id(app, "view-zoom-reset", "Actual Size", true, zoom_keys[2])?)
                .build()?;
            let window_menu = SubmenuBuilder::new(app, "Window")
                .minimize()
                .item(&PredefinedMenuItem::maximize(app, Some("Zoom"))?)
                .separator()
                .close_window()
                .build()?;
            #[cfg(target_os = "macos")]
            window_menu.set_as_windows_menu_for_nsapp()?;
            let menu = MenuBuilder::new(app)
                .items(&[&app_menu, &edit_menu, &view_menu, &window_menu])
                .build()?;
            app.set_menu(menu)?;
            app.on_menu_event(|handle, event| {
                let detail = match event.id().as_ref() {
                    "open-settings" => "settings",
                    "view-zoom-in" => "zoom-in",
                    "view-zoom-out" => "zoom-out",
                    "view-zoom-reset" => "zoom-reset",
                    _ => return,
                };
                if let Some(win) = handle.get_webview_window("main") {
                    let _ = win.eval(format!(
                        "window.dispatchEvent(new CustomEvent('dam-menu',{{detail:'{detail}'}}))"
                    ));
                }
            });

            let (width, height) = handle
                .primary_monitor()
                .ok()
                .flatten()
                .map(|monitor| {
                    let size = monitor.size();
                    let scale = monitor.scale_factor();
                    (
                        (size.width as f64 / scale) * 0.9,
                        (size.height as f64 / scale) * 0.9,
                    )
                })
                .unwrap_or(AIR_FALLBACK);
            let builder = WebviewWindowBuilder::new(
                &handle,
                "main",
                WebviewUrl::App("splash.html".into()),
            )
            .title("FormDAM")
            .disable_drag_drop_handler()
            .transparent(true)
            .visible(false)
            .on_page_load(|window, payload| {
                if matches!(payload.event(), tauri::webview::PageLoadEvent::Started)
                    && payload.url().host_str() == Some("127.0.0.1")
                {
                    ui_scale::apply(window.as_ref());
                }
                // Reveal at the SPLASH's painted load: instant perceived launch
                // w/ the splash animation visible while the engine boots; the
                // splash paints its own opaque background so this stays
                // flash-free. Later navigations no-op via SHOWN.
                if matches!(payload.event(), tauri::webview::PageLoadEvent::Finished)
                    && !SHOWN.load(Ordering::Relaxed)
                {
                    SHOWN.store(true, Ordering::Relaxed);
                    let _ = window.show();
                    let _ = window.set_focus();
                }
            })
            .inner_size(width, height)
            .min_inner_size(980.0, 640.0)
            .center();
            let window = match builder.build() {
                Ok(window) => window,
                Err(_) => {
                    std::thread::spawn(move || engine_failed(&handle, engine_start::Failure::Window, &engine_start::Tail::default()));
                    return Ok(());
                }
            };
            clear_webview_backdrop(&handle);

            let spawned = start_engine(&handle);

            let handle2 = handle.clone();
            std::thread::spawn(move || {
                let mut tail = engine_start::Tail::default();
                let started = spawned.and_then(|rx| read_port(&rx, &mut tail, shell_key()).map(|found| (found, rx)));
                match started {
                    Ok((found, rx)) => {
                        engine_post(
                            found,
                            "/api/internal/shell/display",
                            serde_json::json!({
                                "desktop_entry": desktop_entry_status(&handle2),
                                "scale": ui_scale::ui_scale_get(handle2.clone()),
                            }),
                        );
                        let url: tauri::Url = format!("http://127.0.0.1:{found}/#dam-key={}", shell_key())
                            .parse()
                            .expect("loopback url");
                        let _ = window.navigate(url);
                        let hshow = handle2.clone();
                        std::thread::spawn(move || {
                            std::thread::sleep(std::time::Duration::from_secs(2));
                            if !SHOWN.load(Ordering::Relaxed) {
                                let h6 = hshow.clone();
                                let _ = hshow.run_on_main_thread(move || {
                                    clear_webview_backdrop(&h6);
                                    if let Some(win) = h6.get_webview_window("main") {
                                        let _ = win.show();
                                    }
                                    SHOWN.store(true, Ordering::Relaxed);
                                });
                            }
                        });
                        let h4 = handle2.clone();
                        std::thread::spawn(move || {
                            for ms in [50u64, 250, 700, 1500, 3000] {
                                std::thread::sleep(std::time::Duration::from_millis(ms));
                                let h5 = h4.clone();
                                let _ = h4.run_on_main_thread(move || clear_webview_backdrop(&h5));
                            }
                            engine_post(
                                found,
                                "/api/internal/shell/glass",
                                serde_json::json!({ "diag": glass_diag() }),
                            );
                        });
                        engine_post(
                            found,
                            "/api/internal/shell/hello",
                            serde_json::json!({ "bio": bio_available(), "stored": kc_present() }),
                        );
                        ENGINE_PORT.store(found, Ordering::Relaxed);
                        if let Some(pref) = engine_get(found, "/api/system/menubar") {
                            if pref.get("enabled").and_then(|v| v.as_bool()).unwrap_or(false) {
                                let h3 = handle2.clone();
                                let _ = handle2.run_on_main_thread(move || set_tray(&h3, true));
                            }
                        }
                        for line in rx.iter() {
                            if line.starts_with("FORMDAM-CTRL ") {
                                handle_ctrl_line(found, &line);
                            }
                        }
                    }
                    Err(failure) => engine_failed(&handle2, failure, &tail),
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("tauri app should build");

    app.run(|handle, event| match event {
        RunEvent::Exit => kill_backend(handle),
        RunEvent::WindowEvent {
            event: WindowEvent::CloseRequested { api, .. },
            label,
            ..
        } => {
            if TRAY_ENABLED.load(Ordering::Relaxed) {
                api.prevent_close();
                if let Some(win) = handle.get_webview_window(&label) {
                    let _ = win.hide();
                }
            }
        }
        _ => {}
    });
}
