# android HASHOUT_LOG

Living log for formDAM's Android shell, v1.35.0. The Kotlin carries no comments beyond one line on each bridge method; the reasons live here, anchored by file and symbol. Times are US Eastern.

## Org navi map

```
settings.gradle.kts, build.gradle.kts      one app module; AGP 8.13.2, Kotlin 2.2.21, Chaquopy 17.2.0, Gradle 8.14.3
app/build.gradle.kts                       version from frontend/package.json or -PformdamVersion, arm64-v8a, minSdk 34, signing, chaquopy, staged jniLibs
app/src/main/AndroidManifest.xml           one activity, content-only VIEW, SEND and SEND_MULTIPLE for image, video and audio, EngineProvider, loopback-only cleartext
app/src/main/java/ai/nodemode/formdam/     FormdamApp, Engine, MainActivity, Files, SecretKey (shared), Termux (shared), EngineProvider (shared)
staged/                                    written by setup/build_android, never committed
```

## 1. FormPDF's shell, formDAM's names · v1.35.0, logged 2026-12-15

kind: feat · contracts C5, C9

The layout, versions and signing are FormPDF's, as FormPublisher carries them. What differs: the application id is formcompiler's `catalog.identifier`, `ai.nodemode.dam`, while the Kotlin package and the namespace are `ai.nodemode.formdam` (C5's path `java/ai/nodemode/<app>/`); the version comes from `frontend/package.json`, which is where formDAM's `tauri.conf.json` points; the Python entry is `formdam_android.start(filesDir, nativeLibraryDir, secretKey)`; the file types are image, video and audio; and `jniLibs` carries FFmpeg. `extractPackages("app", "formdam_res")` unpacks the engine and its resources to real files, since the engine reads its data files (`app/data/*.json.gz`) and the window's files from disk.

## 2. The secrets key (Engine.whenReady)

`SecretKey.kt` is the family's shared file, unchanged but for the package line. Before Python starts, `Engine` calls `FormSecretKey.load(context, "formdam-secrets")`, passes the bytes to `formdam_android.start` in the process and zeroes them in Kotlin right after; the engine hands them to `keys.start(android_key=...)`, which configures `form_secrets` in Android mode, so provider keys are sealed in `files/formDAM/config/secrets.sealed` with no key file anywhere. A `SecretKeyError` stops the start and the app shows its message as it is; nothing is made anew over an existing key, and the engine refuses to start without the key.

## 3. Files in (MainActivity.take, Files.bringIn)

VIEW, SEND and SEND_MULTIPLE take only `content:` URIs; any other scheme is refused with the open-failed message and never read. Each item is copied into `files/formDAM/Inbox` under a safe name, stopping at 4 GB (a phone video can be large; the partial copy is removed and the too-large message shown). Items whose MIME type is not image, video or audio are refused. The window is handed the full paths through `window.__formdamOpen` once it has loaded, and imports them with the engine's own `/api/import` and `move`, so the inbox copies end up in the library and are not kept twice.

## 4. Files out (MainActivity.download, Files.fetch)

The window's Download links are ordinary same-origin links with `download`. The WebView's download listener takes only addresses of the engine's own origin, fetches the file with the window's session cookie (the engine answers no request without it) into the app's cache, capped like files in, and hands it to Android's save sheet (`ACTION_CREATE_DOCUMENT`); the cache copy is removed afterwards either way. Exports that write to a folder keep writing inside the app's storage.

## 5. FFmpeg in jniLibs (setup/android_binaries.py)

Android runs no program an app downloaded (API 29 and newer), so FFmpeg ships inside the APK. formai-binaries' Android FFmpeg is built `--enable-shared`: `ffmpeg-aarch64-linux-android` becomes `libffmpeg.so`, `ffprobe-aarch64-linux-android` becomes `libffprobe.so`, and every library in `lib-aarch64-linux-android/` is copied under its own name, since the programs ask for them by name and find them flat in `nativeLibraryDir`. Every file is checked against the engine's SHA-256 record first. With `extractNativeLibs="true"` and `useLegacyPackaging = true` they are plain executable files in `nativeLibraryDir`. From 1.35.1 the record names release 7.1.5-3, which has the Android build, and pins its nine files. A record without one stops the build unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`; the notices then say FFmpeg is not in that build.

## 6. Form factor and the menu row (MainActivity.formFactor, reform)

`window.__FORM_PLATFORM__ = {os: "android", form, keyboard}` is set by a document-start script limited to the engine's origin, before any of the window's scripts. `desktop` is a window at least 1024 dp wide with a real mouse or touchpad, `tablet` at least 600 dp, else `phone`. A configuration change or an input device coming or going updates the script and fires `form-platform`. The window's boot script reads it before the first paint and sets `data-chrome="row"` and `data-form`, so the full menu row's height is reserved from the start.

## 7. Engine discovery and Termux (EngineProvider, Termux)

Both are the family's shared files with only the package line changed, per `shared/CHANGES.md`: the manifest declares no custom permission, the provider is exported with authority `${applicationId}.engine`, and `EngineProvider.clear()` runs when the engine fails to start and when its thread ends (`formdam_android.wait`). formDAM's engine has no MCP endpoint, so the provider's `mcp` column is empty. The bridge's three Termux calls answer only pages from the engine's own origin.

## 8. The window's key in the address (MainActivity.open) · v1.36.2, logged 2026-12-26

kind: fix · issue 29

The window is opened at `/#dam-key=<key>` and `frontend/src/engine/session.ts` looks for exactly that text. `Uri.Builder.fragment()` encodes what it is given, so the address was `#dam-key%3D<key>`, the window found no key and showed "This window is not connected to formDAM" at every start since 1.35.0. `encodedFragment()` puts the text in as it is; the key is 64 hex digits, so nothing in it needs encoding.

Checked: both calls run on an emulated Android 14 give the two addresses above. The built window on the engine with only the Android packages, in Chrome at 1280x800 and 412x915, shows the lock screen with the old address and the library with the new one, also after a reload. The APK builds. The app's own window was not seen on Android, and nothing ran on a device.
