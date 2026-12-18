# Android

formDAM for Android is the same window and the same engine as the desktop app, in a Kotlin shell. Chaquopy runs the engine (`backend/`, unchanged) on 127.0.0.1 at a free port in a thread of the app; an Android WebView shows `frontend/dist`. The library lives in the app's own storage. It targets Android 14 (API 34) or later on 64-bit Arm (arm64-v8a): tablets, Samsung DeX, Chromebooks and phones. `android/README.md` is the long reference and `android/HASHOUT_LOG.md` records why.

## Layout

| Path | What lives there |
| --- | --- |
| `android/app/src/main/java/ai/nodemode/formdam/MainActivity.kt` | The WebView, files in, downloads out through the save sheet, the Termux bridge, the form factor |
| `android/app/src/main/java/ai/nodemode/formdam/Engine.kt` | Starts Python once per process and hands it the data key |
| `android/app/src/main/java/ai/nodemode/formdam/Files.kt` | Shared files copied into the inbox; downloads fetched into the cache |
| `android/app/src/main/java/ai/nodemode/formdam/SecretKey.kt`, `Termux.kt`, `EngineProvider.kt` | The family's shared files (authority `ai.nodemode.dam.engine` for the provider) |
| `android/app/src/main/java/ai/nodemode/formdam/FormdamApp.kt` | Holds the one engine for the process |
| `backend/formdam_android.py` | Starts the engine with its library and settings in the app's files folder |
| `backend/requirements_android.txt` | The packages the APK carries |
| `backend/app/android_guard.py` | What Android cannot carry, and the "Not available on Android" answer (`GET /api/system/android`) |
| `frontend/src/engine/android.ts`, `frontend/src/ui/android-window.ts`, `frontend/src/styles/android.css` | The window on Android |
| `setup/build_android`, `setup/android_wheels.py`, `setup/android_binaries.py` | The APK build, pydantic-core for Android, FFmpeg into jniLibs |

## How the APK is built

`setup/build_android [VERSION]` writes `release-dist/formdam-<version>-android-arm64.apk`. It needs Java 17 or newer, the Android SDK (`ANDROID_SDK_ROOT`), Node 22, Python 3.13 as `python3.13` and Rust with the `aarch64-linux-android` target; it installs NDK 28.2 unless `NDK_HOME` names one.

- **Signing:** the release key when `FORMAI_ANDROID_KEYSTORE`, `FORMAI_ANDROID_KEYSTORE_PASSWORD`, `FORMAI_ANDROID_KEY_ALIAS` and `FORMAI_ANDROID_KEY_PASSWORD` are set (`FORMDAM_ANDROID_*` and `FORMPDF_ANDROID_*` as fallbacks), Android's debug key otherwise.
- **FFmpeg:** from the formai-binaries release the engine's record names (`aarch64-linux-android`), checked against its SHA-256, carried as `libffmpeg.so` and `libffprobe.so` with its libraries since v1.35.1; the engine runs them from the app's native library folder.
- **In a release:** formcompiler's experimental Android extra runs `setup/build_android "$FORMCOMPILER_VERSION"` and attaches the APK; a failed extra does not block the desktop release ([[Releasing]]).

## What works on Android

The library, albums, people already found, places, the viewer, the editor (without the OpenCV steps), search by text, the vault, Settings > Providers and the Assistant, and video thumbnails and probing with the FFmpeg the app carries. Photos, videos and audio opened or shared from other apps (`content:` addresses only, up to 4 GB each) are imported into the library.

## What does not

Each says "Not available on Android" where it is used, and Settings > App lists them: face and pet recognition, Clean Up, lens corrections and other editing steps that use OpenCV; visual search and Look Up (ONNX Runtime, so the models are not carried); camera RAW (rawpy); HEIC and HEIF (pi-heif); PDF page pictures, PDF text in search and Flatten to Images (pypdfium2); SVG pictures; text found in photos.

## Saving: ACTION_CREATE_DOCUMENT, and the gap

Download in the viewer and the grid goes through Android's save sheet: the WebView's download listener takes only the engine's own addresses, fetches the file with the window's session cookie into the cache (capped like files in), and offers it with `ACTION_CREATE_DOCUMENT`, so it can go to the device, an SD card or any cloud provider the device has.

Known gap: Export... (to a folder), sharing packages and web galleries write to a folder path. On Android the system folder picker is not available to the engine, so the window asks for a typed path, which can only be inside the app's own storage; these files do not go through ACTION_CREATE_DOCUMENT. Use Download on the items instead.

## Agents through Termux

Window > Agents checks that Termux is installed, asks for its Run commands permission, lists only the agents Termux has (Claude Code, Codex, OpenCode, Grok Build) and shows the two setup steps when Termux does not answer. Ollama is reached by its address.

## Gotchas

- The APK was not built or run on a device in this repository's notes (BUILD_NOTES, v1.35.0): the Android engine was started on Linux with Python 3.13 and the Kotlin compiled.
- If the data key cannot be unwrapped from the Android Keystore, the engine does not start and the app says why; nothing is replaced.

## Related

[[Architecture]] · [[Manual-Android]] · [[Releasing]]
