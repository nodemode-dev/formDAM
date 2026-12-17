# Desktop

The desktop app is a Tauri 2 shell in `src-tauri/` around the same window, with the engine frozen by PyInstaller and started beside it.

## Layout

| Path | What lives there |
| --- | --- |
| `src-tauri/src/main.rs` | The window, the frozen engine (`formdam-backend`) started on a free port, the key handed to the window, the menu bar on macOS, the tray menu (Open formDAM, Import Photos & Videos..., Import Folder..., Quit formDAM), files dropped or opened |
| `src-tauri/src/engine_start.rs` | Says why the engine did not start, with its last lines and the log |
| `src-tauri/src/titlebar.rs` | formDAM's own titlebar on Linux and Windows; the desktop's titlebar on Linux when chosen |
| `src-tauri/src/desktop_entry.rs` | The Linux AppImage's entry in the applications menu (Settings > App turns it off) |
| `src-tauri/src/system_wayland.rs` | The AppImage restarts with the system's Wayland libraries when present (`FORMDAM_BUNDLED_WAYLAND=1` keeps its own) |
| `src-tauri/src/ui_scale.rs` | Interface size kept by the app |
| `src-tauri/src/win_job.rs` | On Windows the engine is tied to the app: when formDAM ends, however it ends, its engine ends |
| `src-tauri/tauri.conf.json` | The app's configuration; its version is read from `frontend/package.json` |
| `backend/desktop_entry.py` | The engine entry that is frozen |
| `build_app`, `build_app.bat`, `setup/build_macos_app`, `setup/build_linux_app`, `setup/build_windows_app.bat`, `setup/package_dmg` | The builds ([[Getting-Started]]) |

## How it works

At launch the shell starts the frozen engine with `FORMDAM_PORT=0`, so it takes a free port, reads the port and hands the window its key, as `./formDAM` does with `#dam-key=` in a browser. When no ffmpeg is installed, the desktop engine downloads its own LGPL build the first time, from the formai-binaries release first and the older formcut-binaries address second, and keeps nothing that does not match the recorded SHA-256. On macOS every menu is in the system menu bar; on Linux and Windows formDAM draws its own titlebar with the menus inside it.

## Gotchas

- The Windows installer ends a running engine (`formdam-backend.exe`) before it replaces or removes its files (v1.34.0).
- The Linux build makes the deb and then an AppImage from the same program and engine; the AppImage step checks the engine inside it before it ships (v1.32.3, v1.32.4).

## Related

[[Architecture]] · [[Releasing]] · [[Troubleshooting]]
