# Android, providers and menus in formDAM

## Android (contract C5, group B)

- The app is FormPDF's Kotlin and Chaquopy shell: `android/app/src/main/java/ai/nodemode/formdam/` (MainActivity, Engine, Files, FormdamApp, and the shared SecretKey, Termux and EngineProvider, which change only in their package line). Application id `ai.nodemode.dam`, minSdk 34, arm64-v8a.
- `Engine.whenReady` unwraps the data key with `FormSecretKey.load(context, "formdam-secrets")`, then calls `formdam_android.start(filesDir, nativeLibraryDir, key)`. Without the key the engine does not start and the message is shown as it is.
- `formdam_android.py` sets `FORMDAM_PLATFORM=android`, the library and config folders under `files/formDAM`, `FORMDAM_FFMPEG` and `FORMDAM_FFPROBE` (libffmpeg.so and libffprobe.so in `nativeLibraryDir`), and returns `http://127.0.0.1:[port]` and the window key.
- Packages without an Android build (OpenCV, ONNX Runtime, rawpy, pi-heif, pypdfium2, resvg_py, RapidOCR) are listed in `backend/app/android_guard.py`; `GET /api/system/android` names them and Settings > App shows them on the device.
- FFmpeg comes from formai-binaries at build time (`setup/android_binaries.py`, triple `aarch64-linux-android`), every library copied into `jniLibs` under its own name. The record names release 7.1.5-3, which has it; with a record that has no Android build, `setup/build_android` stops unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`.
- Files come in from VIEW, SEND and SEND_MULTIPLE with `content:` addresses only, up to 4 GB each, into `files/formDAM/Inbox`, then the window imports them with `move`.
- The window reads `window.__FORM_PLATFORM__` (`desktop`, `tablet`, `phone`) in its boot script; the full menu row shows on every form factor and scrolls sideways when narrow.

## Providers and the Assistant (contract C2)

- Presets: OpenCode (`https://opencode.ai/inference/openai/v1`, `gpt-` models on `/responses`, models the list marks Anthropic on `/inference/anthropic/v1/messages`, a stored `/zen/v1` still works), OpenCode Go, Anthropic (Messages), OpenAI, xAI, Google, OpenRouter, Ollama, LM Studio, and any number of your own.
- `PUT /api/providers/{id}/key` stores a key (window only); responses carry only the last four characters.
- The Assistant is off by default. `POST /api/assistant` with the question and the window's `run_command` tool starts a conversation; the window runs each call through `commands.run(id)` and posts the results to `/api/assistant/{id}`.

## Agent dock (contract C3)

- Desktop: Claude Code (`claude`), Codex (`codex`), OpenCode (`opencode`), Grok Build (`grok`), Cursor (`cursor-agent` or `cursor`), Antigravity (`antigravity` or `agy`), Ollama (program, or a server at the Ollama provider's address), and Providers. Missing ones are listed under Not found with their install line.
- Android: Providers, Ollama by address, and the agents Termux reports (or Termux's two setup steps). Cursor and Antigravity never appear.

## Menus and titlebar (contract C4)

- `commands.json` lists every menu: File, Edit, Library, View, Window, Help, and on macOS the app menu. `only` limits an item to `mac`, `linux`, `windows`, `android` or `browser`.
- Linux and Windows: the window is undecorated and draws its titlebar (icon, menus, title, minimise, maximise or restore, close). Linux has Use the Desktop's Titlebar (View, and Settings > App), stored in `titlebar.json` in the shell's config folder and read before the window is built.
- macOS: the global menu bar only, built by `src-tauri/src/titlebar.rs` from `commands.json`.
