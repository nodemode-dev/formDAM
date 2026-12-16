//! The window's titlebar and menus (contract C4). Linux and Windows: the window is built without the system's
//! decorations and the page draws formDAM's titlebar with the menu bar inside it; on Linux "Use the Desktop's
//! Titlebar" (titlebar.json in the app's config folder) is read here, before the window is built, and turns the
//! system's titlebar back on, with the menu bar in a row of its own under it. macOS keeps its window and its titlebar,
//! and every menu lives in the global menu bar, built from the same command list as the page's menus
//! (frontend/src/engine/commands.json). The page learns which of these it is from a script that runs before any of its
//! own, so it never paints the wrong chrome first.

use std::path::PathBuf;

use tauri::menu::{AboutMetadataBuilder, Menu, MenuBuilder, MenuItem, PredefinedMenuItem, Submenu, SubmenuBuilder};
use tauri::{AppHandle, Manager, Runtime};

const FILE: &str = "titlebar.json";
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
const COMMANDS: &str = include_str!("../../frontend/src/engine/commands.json");

fn file<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|dir| dir.join(FILE))
}

/// Linux only: whether the person chose the desktop's own titlebar.
pub fn desktop<R: Runtime>(app: &AppHandle<R>) -> bool {
    cfg!(target_os = "linux")
        && file(app)
            .and_then(|path| std::fs::read_to_string(path).ok())
            .and_then(|text| serde_json::from_str::<serde_json::Value>(&text).ok())
            .and_then(|value| value.get("desktop").and_then(|on| on.as_bool()))
            .unwrap_or(false)
}

pub fn set_desktop<R: Runtime>(app: &AppHandle<R>, on: bool) -> bool {
    let Some(path) = file(app) else { return false };
    if let Some(dir) = path.parent() {
        if std::fs::create_dir_all(dir).is_err() {
            return false;
        }
    }
    std::fs::write(&path, format!("{{\"desktop\":{on}}}")).is_ok()
}

/// Whether the window is built without the system's decorations.
pub fn own<R: Runtime>(app: &AppHandle<R>) -> bool {
    if cfg!(target_os = "macos") {
        false
    } else {
        !desktop(app)
    }
}

fn os() -> &'static str {
    if cfg!(target_os = "macos") {
        "mac"
    } else if cfg!(windows) {
        "windows"
    } else {
        "linux"
    }
}

/// Runs in the page before its own scripts, on every load.
pub fn init_script<R: Runtime>(app: &AppHandle<R>) -> String {
    let chrome = if cfg!(target_os = "macos") {
        "none"
    } else if own(app) {
        "own"
    } else {
        "row"
    };
    format!(
        "window.__FORMDAM_SHELL__=Object.freeze({{os:\"{}\",chrome:\"{}\"}});",
        os(),
        chrome
    )
}

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn shown(only: Option<&serde_json::Value>) -> bool {
    match only.and_then(|v| v.as_array()) {
        Some(list) => list.iter().any(|v| v.as_str() == Some(os())),
        None => true,
    }
}

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn native<R: Runtime>(app: &AppHandle<R>, kind: &str) -> tauri::Result<Option<PredefinedMenuItem<R>>> {
    let item = match kind {
        "separator" => PredefinedMenuItem::separator(app)?,
        "about" => {
            let about = AboutMetadataBuilder::new()
                .name(Some("FormDAM"))
                .version(Some(env!("CARGO_PKG_VERSION")))
                .comments(Some("Local-first digital asset manager for photos & video"))
                .build();
            PredefinedMenuItem::about(app, None, Some(about))?
        }
        "services" => PredefinedMenuItem::services(app, None)?,
        "hide" => PredefinedMenuItem::hide(app, None)?,
        "hide_others" => PredefinedMenuItem::hide_others(app, None)?,
        "show_all" => PredefinedMenuItem::show_all(app, None)?,
        "quit" => PredefinedMenuItem::quit(app, None)?,
        "undo" => PredefinedMenuItem::undo(app, None)?,
        "redo" => PredefinedMenuItem::redo(app, None)?,
        "cut" => PredefinedMenuItem::cut(app, None)?,
        "copy" => PredefinedMenuItem::copy(app, None)?,
        "paste" => PredefinedMenuItem::paste(app, None)?,
        "select_all" => PredefinedMenuItem::select_all(app, None)?,
        "minimize" => PredefinedMenuItem::minimize(app, None)?,
        "maximize" => PredefinedMenuItem::maximize(app, Some("Zoom"))?,
        "close_window" => PredefinedMenuItem::close_window(app, None)?,
        _ => return Ok(None),
    };
    Ok(Some(item))
}

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn submenu<R: Runtime>(app: &AppHandle<R>, menu: &serde_json::Value) -> tauri::Result<Option<Submenu<R>>> {
    if !shown(menu.get("only")) {
        return Ok(None);
    }
    let label = menu.get("label").and_then(|v| v.as_str()).unwrap_or("");
    let label = if menu.get("id").and_then(|v| v.as_str()) == Some("app") { "FormDAM" } else { label };
    let mut builder = SubmenuBuilder::new(app, label);
    for item in menu.get("items").and_then(|v| v.as_array()).into_iter().flatten() {
        if !shown(item.get("only")) {
            continue;
        }
        if let Some(kind) = item.get("native").and_then(|v| v.as_str()) {
            if let Some(predefined) = native(app, kind)? {
                builder = builder.item(&predefined);
                continue;
            }
        }
        let Some(id) = item.get("id").and_then(|v| v.as_str()) else { continue };
        let text = item.get("label").and_then(|v| v.as_str()).unwrap_or(id);
        let accel = item.get("accel").and_then(|v| v.as_str());
        builder = builder.item(&MenuItem::with_id(app, id, text, true, accel)?);
    }
    let built = builder.build()?;
    #[cfg(target_os = "macos")]
    if menu.get("id").and_then(|v| v.as_str()) == Some("window") {
        built.set_as_windows_menu_for_nsapp()?;
    }
    Ok(Some(built))
}

/// The global menu bar on macOS, from the command list.
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub fn menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Menu<R>> {
    let list: serde_json::Value = serde_json::from_str(COMMANDS).unwrap_or(serde_json::Value::Null);
    let mut subs = Vec::new();
    for menu in list.get("menus").and_then(|v| v.as_array()).into_iter().flatten() {
        if let Some(sub) = submenu(app, menu)? {
            subs.push(sub);
        }
    }
    let refs: Vec<&dyn tauri::menu::IsMenuItem<R>> = subs.iter().map(|s| s as &dyn tauri::menu::IsMenuItem<R>).collect();
    MenuBuilder::new(app).items(&refs).build()
}

/// Window actions the page asks for through the engine (FORMDAM-CTRL lines), since the page has no Tauri IPC. Resizing
/// from the edges of the undecorated window is the runtime's own on Linux and Windows.
pub fn act<R: Runtime>(app: &AppHandle<R>, kind: &str, arg: &str) {
    let Some(win) = app.get_webview_window("main") else { return };
    match kind {
        "WINMIN" => {
            let _ = win.minimize();
        }
        "WINMAX" => {
            if win.is_maximized().unwrap_or(false) {
                let _ = win.unmaximize();
            } else {
                let _ = win.maximize();
            }
        }
        "WINCLOSE" => {
            let _ = win.close();
        }
        "WINDRAG" => {
            let _ = win.start_dragging();
        }
        "TITLEBAR" => {
            let _ = set_desktop(app, arg == "1");
        }
        _ => {}
    }
}
