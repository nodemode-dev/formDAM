# formDAM for Android

formDAM on Android tablets, Samsung DeX, Chromebooks and other large-screen Android devices, and on phones. It is the same window and the same engine as the desktop app: the library, albums, people, places, the viewer, the editor and the vault are the ones a computer runs.

## How it works

| Part | What it is |
| --- | --- |
| Engine | `backend/` unchanged, run inside the app by Chaquopy (Python 3.13). `backend/formdam_android.py` starts it on `127.0.0.1` at a free port, in a thread of the app's own process, with its library in `files/formDAM/library` and its settings in `files/formDAM/config`. |
| FFmpeg | From the formai-binaries release the engine's record names, triple `aarch64-linux-android`, checked against the record's SHA-256 by `setup/android_binaries.py` when the APK is built. `ffmpeg` and `ffprobe` are carried as `lib/arm64-v8a/libffmpeg.so` and `libffprobe.so` with every FFmpeg library beside them under its own name; the engine starts them from the app's native library folder as their own processes (`FORMDAM_FFMPEG`, `FORMDAM_FFPROBE`) and never links them. Nothing is downloaded at run time on Android. |
| Window | `frontend/dist`, served by the engine and shown in an Android WebView. |
| Window key | The engine makes a fresh key for each start; the app opens the window with it, as the desktop shell does, and the window trades it for its session cookie. |
| Keys | Language model provider keys are kept AES-GCM encrypted in `files/formDAM/config/secrets.sealed` by the family's shared store (`backend/app/form_secrets.py`). The data key is made on first start, wrapped by a key in the Android Keystore (the shared `SecretKey.kt`) and handed to the engine in the process, never through an environment variable. If it cannot be unwrapped, the engine does not start and the app says why; nothing is replaced. |
| Shell | `app/src/main/java/ai/nodemode/formdam/`: `MainActivity` (the WebView, files in, downloads out, the Termux bridge), `Engine` (starts Python once per process), `Files`, and the family's shared `SecretKey`, `Termux` and `EngineProvider`. |
| Packages | `backend/requirements_android.txt`. Pillow, numpy, cryptography, cffi, Brotli and pycryptodomex come from Chaquopy's repository, pydantic-core is built by `setup/android_wheels.py`, the rest are pure Python. |

## What Android adds

- Open a photo, video or audio file from Files, Drive, a mail attachment or any app, or share one or several to formDAM. Only `content:` addresses are taken, each copied into `files/formDAM/Inbox` up to 4 GB, then imported into the library (moved, so the copy does not stay twice).
- Download in the viewer and the grid goes through Android's own save sheet, so a picture can go to the device, an SD card or any cloud provider the device has.
- The window knows its form factor: before its first script runs, the app sets `window.__FORM_PLATFORM__ = {os: "android", form, keyboard}`, where form is `desktop` (at least 1024 dp wide with a mouse or touchpad), `tablet` (at least 600 dp) or `phone`, and fires `form-platform` when that changes. The whole menu row (File, Edit, Library, View, Window, Help) shows on every form factor, touch-sized on tablets and phones and scrolling sideways when it does not fit. On a phone the side panel gives way to that row, so the library has the whole width.
- Window > Agents lists the Assistant's provider, Ollama by its address and the agents Termux has.
- Other Form apps signed with the same key find the engine through `EngineProvider` (authority `ai.nodemode.dam.engine`).

## Agents through Termux

Claude Code, Codex, OpenCode and Grok Build run on the device inside [Termux](https://termux.dev). Window > Agents checks that Termux is installed, asks for Termux's Run commands permission, asks Termux which of `claude`, `codex`, `opencode` and `grok` it has and lists only those, and shows the two setup steps when Termux does not answer. Ollama is reached by its address, on another computer or in Termux. Cursor and Antigravity have no Android build and never appear.

## Not available on Android

These need packages that have no Android build for Python 3.13, so the Android app does not carry them, and each says "Not available on Android" where it is used: face and pet recognition, Clean Up, lens corrections and the other editing steps that use OpenCV; visual search, Look Up and the Clean Up models (ONNX Runtime, so the models are not carried either); camera RAW files (rawpy); HEIC and HEIF pictures (pi-heif); PDF page pictures, PDF text in search and Flatten to Images (pypdfium2); SVG pictures (resvg_py); text found in photos (RapidOCR). Settings > App lists them on the device. Open in the app (Form projects), the iPhone and iPad import, Touch ID or Windows Hello unlock, the menu bar icon and agent programs started in a desktop terminal are desktop features. formDAM draws with a 2D canvas only, so there is no GPU path to port.

## Build

```bash
setup/build_android 1.35.0
```

It needs Java 17 or newer, the Android SDK (`ANDROID_SDK_ROOT`), Node 22, Python 3.13 as `python3.13` and Rust with the `aarch64-linux-android` target; it installs NDK 28.2 unless `NDK_HOME` names one. The result is `release-dist/formdam-<version>-android-arm64.apk`, signed with the family's release key when `FORMAI_ANDROID_KEYSTORE` (a path), `FORMAI_ANDROID_KEYSTORE_PASSWORD`, `FORMAI_ANDROID_KEY_ALIAS` and `FORMAI_ANDROID_KEY_PASSWORD` are set (`FORMDAM_ANDROID_*` and `FORMPDF_ANDROID_*` work as fallbacks), and with Android's debug key otherwise. While formai-binaries has no `aarch64-linux-android` FFmpeg the build stops, unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`, which builds without it.

## Requirements

Android 14 (API 34) or newer on 64-bit Arm (`arm64-v8a`), and an Android System WebView recent enough to run start-of-document scripts.
