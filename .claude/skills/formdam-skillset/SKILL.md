---
name: formdam-skillset
description: Use for any change to formDAM's own code, the Form family's local photo library and asset manager. Covers the FastAPI engine in backend/app (routers, services, the SQLite catalog, the vault, the window session and automation guard, providers and the Assistant, the agent dock, the shared key store, the Android guard), the vanilla TypeScript and Vite window in frontend (the command list, titlebar and menu row, settings panes, the grid, viewer and editor, tokens and the zero-flash rules), the Tauri 2 shell in src-tauri (the engine control channel, the macOS menu bar, the titlebar setting), the Android app in android with setup/build_android, and the notices. Trigger on formDAM source files, a new route, a menu command, the titlebar, providers or keys, the agent dock, the Android build, FFmpeg on Android, ports 8000 or 5173, or a HASHOUT_LOG. Not for using a running formDAM from a script or an agent (use formdam-automation).
metadata:
  version: "1.35.0"
---

# formdam-skillset

Route every change to formDAM's code through this file. It maps where the code lives and states the rules that hold everywhere. `CLAUDE.md` at the repository root holds the licence, trademark, commit and test rules; read it first.

## Where things live

| Part | Path | Notes |
| --- | --- | --- |
| Engine | `backend/app/main.py`, `routers/`, `services/` | FastAPI on 127.0.0.1; every `/api` route passes `security.local_only_guard` |
| Settings store | `db.setting_get`, `setting_set` (the library's `dam.db`) | `providers` and `assistant` live here as JSON |
| Keys | `backend/app/form_secrets.py` (shared, never edited), `services/keys.py` | keychain first, else `secrets.sealed` beside `libraries.config_dir()` with its key in the user config folder |
| Providers and Assistant | `services/providers.py`, `routers/assistant.py` | nine presets plus your own; the window runs the tool calls |
| Agent dock | `services/agents.py`, `routers/agents.py`, `frontend/src/ui/components/agents.ts` | finds programs, starts them in a terminal on the library folder |
| Command list | `frontend/src/engine/commands.json`, `commands.ts` | menus, shortcuts, the Assistant and the macOS menu bar all read it |
| Titlebar | `frontend/src/ui/chrome.ts`, `styles/chrome.css`, `src-tauri/src/titlebar.rs` | Linux and Windows draw their own; macOS uses the global menu bar only |
| Android | `android/`, `backend/formdam_android.py`, `backend/app/android_guard.py`, `setup/build_android` | see `references/android-providers-menus.md` |
| FormPortal | `services/formportal_paths.py` (the family's copy), `services/formapps.py` | Open in the app and FormPortal's catalogue |

## Rules

1. Hand-made edits only; no comments in code (reasons go to the nearest `HASHOUT_LOG.md`); no emoji; no em dash in markdown.
2. The window has no Tauri IPC. Anything the shell must do goes through an engine route that prints a `FORMDAM-CTRL [KIND] [arg]` line, read by `handle_ctrl_line` in `src-tauri/src/main.rs`.
3. A new menu item is one entry in `commands.json` (id, label, accel, `only` platforms) plus one `register(id, handler)` in `frontend/src/main.ts`. Never draw a menu inside a window on macOS; the boot script in `index.html` decides `data-chrome` before the first paint.
4. Keys go through `services/keys.py` only, never into a settings row, a log, a response or a child's environment. A key that cannot be read is reported, never treated as absent.
5. Every new dependency gets a row in `LICENSES.md` and a notice through `setup/notices.py`; keep the notices' runtime line as it is on main when regenerating.
6. On Android, a package with no Android build is named in `android_guard.FEATURES` and its feature says "Not available on Android" in plain words.
7. DOM changes write only the node that changes; lists update rows in place; z-index values come from `--z-*` tokens.
8. Existing tests run in CI (`backend/tests`, `frontend/tests`); do not add new tests.

## Checks

`cd frontend && npm run build`; `cd src-tauri && cargo check --locked` (with a placeholder `binaries/formdam-backend/formdam-backend`); `python -m pytest backend/tests`; `python setup/notices.py --check`; `cd android && ./gradlew --no-daemon -q help`.
