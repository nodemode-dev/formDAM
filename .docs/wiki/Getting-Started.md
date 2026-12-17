# Getting Started

## Download the app

Most people do not need the source. The README's Download table links the desktop app for macOS, Windows and Linux on formai.tools and formcompiler's release list; formcompiler builds every release ([[Releasing]]): a dmg on macOS, an NSIS and an MSI installer on Windows, a deb and an AppImage on Linux.

The Android app is `formdam-<version>-android-arm64.apk` on the release when formcompiler's experimental Android extra built it. It needs Android 14 or later on 64-bit Arm (arm64). Open the APK on the device and allow installs from that source. It has not been run on a device in this repository's notes ([[Android]], [[Manual-Android]]).

## Requirements for running from source

Python 3.10 or newer and Node 20.19 or 22.12 or newer. `ffmpeg` on PATH is optional: it adds video thumbnails, video scanning, audio tags, cover art, waveforms for formats other than WAV, and playback of audio the window cannot play itself. A source run does not download ffmpeg unless `FORM_FFMPEG_AUTO=1` is set; the desktop app downloads its own checked LGPL build when none is installed.

## Install and run

| System | Install | Run |
| --- | --- | --- |
| macOS, Linux | `setup/formDAM_oc_install` | `./formDAM` |
| Windows | `setup/formDAM_oc_install.bat` | `formDAM.bat` |

`setup/formDAM_oc_install` makes the engine's venv, installs the Python packages, downloads the on-device models once (about 1.2 GB, each pinned by SHA-256, by `backend/oc_install`) and runs `npm install`. `./formDAM` prints a banner, installs anything missing, then `setup/formDAM_boot` starts the engine and the window and opens the browser.

| Service | Address | Notes |
| --- | --- | --- |
| Window | http://localhost:5173 | Vite dev server. Open it with the launch key the boot prints (an address ending in `#dam-key=...`); the window trades the key for its session cookie |
| Engine | http://127.0.0.1:8000 | FastAPI; serves the built window too after `cd frontend && npm run build` |

Settings reach the engine through the environment: copy `backend/.env.example` to a file named .env beside it (git ignores it). `FORMDAM_LIBRARY` chooses the library folder (by default a library folder in the repository), `FORMDAM_MODELS` the models folder, `FORMDAM_TRASH_DAYS` how long Recently Deleted keeps items (30).

## Build the desktop app

| System | Command | Result |
| --- | --- | --- |
| macOS | `./build_app` (`--no-install` leaves the app where it is) | the app (copied to Applications) and a dmg from `setup/package_dmg` |
| Linux | `./build_app` (`--install` installs the deb with apt) | a deb and an AppImage |
| Windows | `build_app.bat`, or `setup/build_windows_app.bat` (NSIS and MSI; `BUNDLES=nsis` or `BUNDLES=msi` builds one) | the installers |

`./formDAM desktop build` runs `./build_app`; `--open` opens the app when done and `--clean` rebuilds from nothing. Every step's output goes to build_app.log. The platform scripts are `setup/build_macos_app`, `setup/build_linux_app` and `setup/build_windows_app.bat`; `setup/package_dmg` packs the dmg. The Android APK comes from `setup/build_android` ([[Android]]).

## Related

[[Architecture]] · [[Development-Workflow]] · [[Troubleshooting]]
