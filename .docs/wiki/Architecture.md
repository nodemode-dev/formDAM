# Architecture

formDAM is one engine and its window. The Python engine in `backend/` owns the catalog (`dam.db` in the library folder), the files, the vault and every job; the window in `frontend/` renders what the engine answers and asks it to change things. The desktop shell in `src-tauri/` starts the frozen engine and shows the window; the Android shell in `android/` runs the same engine inside the app with Chaquopy. Scripts and agents use the same REST API once Automation Access is on.

## Top-level folders

| Path | What lives there |
| --- | --- |
| `backend/app/` | The FastAPI engine: `main.py` (the app, the routers, the built window), `db.py` (the SQLite schema), `config.py` (paths from the environment), `security.py` (the local-only guard), `vault.py` and `vaultcrypt.py` (the vault), `jobs.py` (background jobs), `libraries.py` (known libraries) |
| `backend/app/routers/` | One router per area under `/api`: import, browse, render, edit, organize, files, geo, discover, output, curate, library, packages, sync, media, audio, assets, albums, people, trash, automation, agents, assistant and more |
| `backend/app/services/` | The work behind the routers: decoding and thumbnails, metadata and XMP, search, faces, CLIP, Clean Up, OCR, places, packages, galleries, sync, providers and agents |
| `backend/app/dedup/` | The vendored deduplakit core for visual duplicates |
| `backend/app/data/` | Offline place and lookup data (gzipped JSON) and the Form apps list |
| `frontend/src/engine/` | The window's engine side: the API client, the store, the command list (`commands.json`, `commands.ts`), the session, preferences, the Android bridge |
| `frontend/src/ui/` | The chrome and titlebar (`chrome.ts`), and `frontend/src/ui/components/`: the library grid, viewer, editor, sidebar, albums, people, places, search, settings and the other panes |
| `frontend/src/theme/`, `frontend/src/styles/` | Tokens, the Glass look, AMOLED Black, the inline icon set |
| `src-tauri/` | The Tauri 2 desktop shell ([[Desktop]]) |
| `android/` | The Kotlin and Chaquopy shell ([[Android]]) |
| `setup/` | Install, boot, desktop and Android build scripts, notices |
| `.claude/skills/` | `formdam-skillset` (changing the code) and `formdam-automation` (driving a running formDAM) |

## How a request flows

1. The window starts with a per-launch key (the desktop shell hands it over; a source boot prints an address ending in `#dam-key=...`). It trades the key at `POST /api/session` for an HttpOnly session cookie.
2. A menu item, shortcut or button runs a command from `frontend/src/engine/commands.json`, or a component calls the API directly.
3. `security.py`'s guard (`local_only_guard`) refuses anything not from a loopback host and origin; every POST, PUT, PATCH or DELETE also needs the `x-dam-local: 1` header, and vault routes the vault header. A script presents the Automation Access token instead of the cookie.
4. The router calls its service, which reads or writes `dam.db` and the library folder. Long work (imports, scans, exports) runs through `jobs.py` and is followed with `GET /api/jobs/{job_id}`.
5. The window updates the rows that changed; thumbnails load lazily into reserved space.

## Where the engine runs

| Surface | How it starts | Window |
| --- | --- | --- |
| Development | `./formDAM` (engine on 127.0.0.1:8000, window on localhost:5173) | Browser |
| Desktop | `src-tauri/src/main.rs` starts the frozen engine on a free port (`src-tauri/src/engine_start.rs` explains a failed start) | Tauri web view |
| Android | `backend/formdam_android.py` serves the same app on a free loopback port in a thread of the app | Android WebView |

## The contract for new capabilities

1. New behaviour is an engine route and service first; the window calls it. The window does not hold a second copy of catalog state.
2. Every route that changes something stays behind the local-only guard and the local header; nothing listens beyond loopback.
3. Originals are never changed: edits, sidecars and the vault keep every change reversible, and a file added in place is never deleted by formDAM ([[Vault-and-Security]]).
4. A feature that needs a package with no Android build is listed in `backend/app/android_guard.py` and says "Not available on Android".
5. A menu entry is added to `frontend/src/engine/commands.json` so the menus, the macOS menu bar, the Assistant and Android's menu row all get it.

## Related

[[Engine]] · [[Vault-and-Security]] · [[Interface]] · [[Desktop]] · [[Android]]
