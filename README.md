<p align="center">
  <img src="assets/app-icon/formDAM-256.png" width="128" height="128" alt="FormDAM icon: a play-plate M mark on a dark squircle with a pink to violet glow">
</p>

<h1 align="center">FormDAM</h1>

<p align="center">
  <b>Photo library; a local-first asset manager for the Form family.</b><br>
  A SQLite catalog, RAW and HEIC, search, maps, a non-destructive editor and private albums,<br>
  on your machine with no account. Nothing leaves it unless you send it.
</p>

<p align="center">
  <img alt="version 1.36.3" src="https://img.shields.io/badge/version-1.36.3-eef0f4?style=flat-square">
  <img alt="Python FastAPI" src="https://img.shields.io/badge/python%20%C2%B7%20fastapi-engine-3776ab?style=flat-square&logo=python&logoColor=white">
  <img alt="macOS, Windows, Linux" src="https://img.shields.io/badge/macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-native-2f7bf5?style=flat-square">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-3a3a3a?style=flat-square">
  <img alt="Status: Live - v1.36.3" src="https://img.shields.io/badge/status-Live%20--%20v1.36.3-2ea043?style=flat-square">
</p>

<p align="center">
  <a href="https://formdam.formai.tools/"><b>Download FormDAM on formai.tools</b></a> ·
  <a href="https://github.com/nodemode-dev/formcompiler/releases?q=formDAM-v&expanded=true">Latest release</a> ·
  <a href="#run-it-from-source">Run it from source</a>
</p>

<br>

<p align="center">
  <img src="docs/images/formDAM-hero.jpg" alt="The FormDAM Library in All Photos view: 62 items grouped by date in a square grid, with Pinned, Albums and Utilities in the sidebar" width="100%">
  <br>
  <sub>The Library in All Photos view, 62 items grouped by day.</sub>
</p>

<p align="center">
  <a href="#features">Features</a> · <a href="#everything-in-the-box">In the box</a> · <a href="#under-the-hood">Under the hood</a> · <a href="#download">Download</a> · <a href="#run-it-from-source">Run from source</a>
</p>

<table>
  <tr>
    <td width="25%" valign="top">
      <h3>Local-first</h3>
      The engine answers only loopback connections, and no photo, coordinate or query leaves your machine.
    </td>
    <td width="25%" valign="top">
      <h3>Finds anything</h3>
      One search over text, dates and places, plus CLIP visual search, run on device with permissively licensed models.
    </td>
    <td width="25%" valign="top">
      <h3>Non-destructive</h3>
      Edits, XMP sidecars and a 30-day Recently Deleted vault keep every original safe and every change reversible.
    </td>
    <td width="25%" valign="top">
      <h3>Private by design</h3>
      Passkey-locked albums, encrypted sharing packages and opt-in sync, with private items never leaving.
    </td>
  </tr>
</table>

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formDAM-viewer.webp" alt="The viewer open on a Venice waterfront photo with the info panel showing rating, labels, keywords, location and camera data" width="100%">
      <br><sub>The viewer with its info panel.</sub>
      <h3>Look closely, organize fast</h3>
      Full-size photos, video and audio with ratings, colour labels, keywords, location and exposure beside them. Everything works from the keyboard.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/formDAM-editor.webp" alt="The editor with the Adjust tab: lens corrections, light, colour, black and white and detail sliders beside a Venice photo" width="100%">
      <br><sub>The non-destructive editor, Adjust tab.</sub>
      <h3>Edit without touching the original</h3>
      Light, colour, curves, filters, crop, markup and Clean Up, all revertible. Copy and paste edits across photos.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formDAM-places.webp" alt="The Places view: an offline world map with clustered photo thumbnails above a grid of city collections" width="100%">
      <br><sub>Places: an offline map with clustered thumbnails.</sub>
      <h3>Your library on a map</h3>
      Offline reverse geocoding turns GPS into city and country collections and trips. No map tiles are fetched.
    </td>
  </tr>
</table>

## Everything in the box

<table>
  <tr>
    <td width="33%" valign="top">
      <h4>Library and organize</h4>
      Years, Months, All Photos · quick filters · stacks · 0 to 5 stars · colour labels · hierarchical keywords · smart albums · album folders · batch rename · Advanced Find
    </td>
    <td width="33%" valign="top">
      <h4>Recognition, on device</h4>
      People and pets · Look Up (species, breeds, landmarks, artworks, foods) · Clean Up with LaMa · documents, receipts, QR codes · CLIP search
    </td>
    <td width="33%" valign="top">
      <h4>Formats</h4>
      Opens: JPEG, PNG, WebP, TIFF, HEIC and HEIF, PSD, TGA, ICO, JPEG 2000, SVG, 23 camera RAW extensions, EXR, HDR, DPX, PSB (embedded preview without ffmpeg) and JPEG XL (when ffmpeg has it) via ffmpeg, video via ffmpeg including MXF, MPEG, WMV, FLV and Ogg (played through a converted copy when the window cannot play them), R3D and BRAW as catalogue entries only, numbered EXR and DPX frames, and PNG and TIFF frames with four-digit numbers and one size, as one image sequence, audio (MP3, M4A, AAC, WAV, AIFF, FLAC, Ogg, Opus, CAF, WMA) via ffmpeg, WAV also without it, Form app project files (preview, manifest and Open in the app), fonts (OTF, TTF, WOFF, WOFF2) with a specimen, colour LUTs (.cube, .3dl) as a before and after, captions (SRT, VTT), ASE palettes and Lottie animations (JSON and .lottie), documents (PDF with page images, DOCX, PPTX, XLSX, CSV, Markdown, TXT, RTF, IDML) with full-text search, 3D models (GLB and glTF, OBJ, STL, PLY, text USD and USDZ drawn and turnable; STEP and IGES as point clouds; FBX, binary USD and Alembic catalogued) · Saves: JPEG, HEIC, PNG, TIFF, WebP · Sidecars: XMP
    </td>
  </tr>
</table>

## Vault, sharing and files added in place

- **Hidden, Recently Deleted and private albums** are encrypted at rest in the library's vault folder.
- **Files added in place** (Add in place on import) stay in their own folders until you hide, delete or make one private. formDAM then asks first, encrypts the original into the vault, checks the encrypted copy against it and only then removes the plain file from its folder. A sidecar formDAM wrote goes with it.
- **Restoring** puts the file back where it was, or beside that place under a new name when the place is taken.
- **Delete forever** of a file added in place gives the file back to its original place rather than destroying it, because formDAM never deletes a file it was only pointed at. While the vault is locked such an item stays in Recently Deleted until it can be given back.
- **Plain copies from older versions:** before this change, protecting a file added in place copied it into the library and left the original where it was. After the upgrade, formDAM scans the folders it has imported from or browsed (not the whole disk) for files that match protected items by their SHA-256. Settings > Vault & Keychain lists what it found, and each file moves into the vault (the same check, then removal) or is ignored only when you choose. Scan Again repeats the search.
- **Sharing without location:** exports, packages and web galleries rebuild a PDF without its metadata. When a PDF holds something formDAM cannot rebuild safely, it asks whether to flatten it instead: every page becomes a 150 dpi picture in a new PDF with no metadata, so its text can no longer be selected or searched. Nothing is flattened unless you agree; the API and automation flatten only when a request sets `flatten_pdfs`.

## Under the hood

- **Engine:** FastAPI and a SQLite catalog (`dam.db`) in a library folder you choose; originals are copied, moved or referenced in place, SHA-256 fingerprinted.
- **Interface:** vanilla TypeScript and Vite with inline `currentColor` icons; the engine can serve the built UI itself. Settings > Appearance offers the 26 looks every form app has, FORM-DARK and AMOLED Black in true black for OLED screens among them, beside formDAM's own glass, which stays the default. Interface size, in the same pane, scales the whole window from 50 to 200%, also from View > Zoom In, Zoom Out and Actual Size.
- **Desktop:** a Tauri shell over the engine frozen with PyInstaller; the bundle is built by `./build_app` or by FormCompiler, and built and released for macOS, Windows and Linux (a dmg, an NSIS and MSI installer, a deb and an AppImage). The Linux AppImage adds itself to the applications menu on first start; Settings > App turns that off.
- **Local only:** a per-launch key is traded for an HttpOnly session cookie, and automation access for scripts is off until Settings > Privacy turns it on.

## Menus and titlebar

One command list (`frontend/src/engine/commands.json`) feeds the menus, their shortcuts, the Assistant and the macOS menu bar: File, Edit, Library, View, Window and Help.

- **Linux and Windows:** formDAM draws its own titlebar with the menus inside it, the title in the middle and minimise, maximise or restore and close at the right. Drag it by its empty space, double-click to maximise, and resize from any edge.
- **Linux:** View > Use the Desktop's Titlebar (also in Settings > App) keeps your desktop's titlebar and puts the menus in a row of their own under it, from the next start.
- **macOS:** every menu is in the system menu bar at the top of the screen; no menu is drawn inside the window.

## Providers and the Assistant

Settings > Providers holds the language model providers: OpenCode (`https://opencode.ai/inference/openai/v1`), OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama and LM Studio, plus any OpenAI-compatible provider of your own with its address, key and model (List Models fills the model list when the provider answers). Keys stay in the system keychain, or where there is none in an encrypted file only you can read, and go only to that provider's address.

Window > Assistant is off until you turn it on there. It sends your question to the chosen provider and can run formDAM's own menu commands for you, such as opening Albums or Advanced Find; it sees no photos or file names unless you type them.

## Agents

Window > Agents lists the agent programs this computer has: Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity and Ollama. Start opens one in a terminal on the library folder (Cursor and Antigravity open as editors); programs that are not installed are listed under Not found with their install command. Ollama also counts when a server answers at the Ollama provider's address. To let an agent read or change the library, turn on Automation Access in Settings > Privacy and give it the token (`.claude/skills/formdam-automation` explains the routes).

## Android

formDAM for Android runs on Android 14 or newer (64-bit Arm): tablets, Samsung DeX, Chromebooks and phones. It is the same window and the same engine, run inside the app, with the library in the app's own storage.

- Share photos, videos or audio to formDAM from any app, or open them with it; they are added to the library. Download saves through Android's own save sheet.
- The whole menu row shows on every screen, touch-sized on tablets and phones; on a phone the side panel gives way to it.
- Window > Agents offers the Assistant's provider, Ollama by its address, and Claude Code, Codex, OpenCode and Grok Build when they are installed in Termux (it shows Termux's two setup steps otherwise).
- Video thumbnails and probing use FFmpeg carried in the app. Face and pet recognition, Clean Up, visual search and Look Up, camera RAW, HEIC, PDF page pictures, SVG and text found in photos need packages that have no Android build; each says "Not available on Android", and Settings > App lists them.

Build it with `setup/build_android` (details in [`android/README.md`](android/README.md)); FormCompiler builds the released APK.

<!-- formbench:start -->
## FormBench

<p>
  <a href="https://formai.tools/benchmarks/formdam/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://formai.tools/benchmarks/formdam/score-dark.svg">
      <img src="https://formai.tools/benchmarks/formdam/score.svg" alt="FormDAM's current FormBench scores: Parity and Beyond" width="720">
    </picture>
  </a>
</p>

How FormDAM compares with what it replaces and with its open rivals, check by check: [formai.tools/benchmarks/formdam](https://formai.tools/benchmarks/formdam/). The picture always shows the newest scores.
<!-- formbench:end -->

## Download

| Platform | Download | Release |
|---|---|---|
| macOS | [Download FormDAM for macOS](https://formai.tools/get/formdam/macos) | [FormDAM releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formDAM-v&expanded=true) |
| Windows | [Download FormDAM for Windows](https://formai.tools/get/formdam/windows) | [FormDAM releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formDAM-v&expanded=true) |
| Linux | [Download FormDAM for Linux](https://formai.tools/get/formdam/linux) | [FormDAM releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formDAM-v&expanded=true) |

All FormDAM builds are compiled and released from [FormCompiler](https://github.com/nodemode-dev/formcompiler); this repo holds the source.

## Run it from source

Prefer it in your browser, or want to contribute? Run the web UI straight from this repo.

**Requires:** Python 3.10+, Node 20.19 or 22.12+. `ffmpeg` on PATH is optional and adds video thumbnails, video scanning, audio tags, cover art, waveforms for formats other than WAV, and playback of audio formats the window cannot play itself. The desktop app, when no ffmpeg is installed, downloads its own LGPL build on first run, from the `formai-binaries` release first and the older `formcut-binaries` address second, and installs nothing that does not match the recorded SHA-256; a source run does not download it unless `FORM_FFMPEG_AUTO=1` is set.

```sh
git clone git@github.com:nodemode-dev/formDAM.git
cd formDAM
setup/formDAM_oc_install   # backend venv, pip deps, models (about 1.2 GB downloaded once, sha256-pinned), npm install
./formDAM                  # installs what is missing, boots, opens http://localhost:5173
```

`./build_app` builds the desktop app instead. On Windows use `formDAM.bat`. Set `FORMDAM_LIBRARY` to choose the library folder (default `<repo>/library`).

| Service | URL | Notes |
|---|---|---|
| Interface | http://localhost:5173 | Vite dev server; open it with the launch key the boot script prints |
| Engine | http://127.0.0.1:8000 | FastAPI; serves the built UI too after `cd frontend && npm run build` |

**Contributing:** branch from `main`, keep changes to source here, and leave packaging and releases to FormCompiler. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for how a change lands and how your work stays credited to you, and [`CLAUDE.md`](CLAUDE.md) for the repo rules.

## Repository

| Path | What it is |
|---|---|
| `backend/` | FastAPI engine and SQLite catalog; `app/dedup` is the vendored deduplakit core |
| `frontend/` | Vanilla TypeScript and Vite interface |
| `src-tauri/` | Tauri desktop shell |
| `android/` | Android app (Kotlin shell, Chaquopy engine), built by `setup/build_android` |
| `setup/` | Install, boot and build scripts for macOS, Linux, Windows and Android |
| `.claude/skills/` | `formdam-skillset` for changing the code, `formdam-automation` for driving a running formDAM |

---

## Maintainers

| Maintainer | Role |
|---|---|
| [@nodemode-ai](https://github.com/nodemode-ai) | Owner |
| [@gbarnai](https://github.com/gbarnai) | Co-owner |

Code owners are set in [`.github/CODEOWNERS`](.github/CODEOWNERS).

## License

FormDAM is licensed under the Apache License 2.0 ([`LICENSE`](LICENSE), SPDX `Apache-2.0`). Copyright 2026 NodeAgentc, Inc. Third-party notices: [`NOTICE.md`](NOTICE.md), [`LICENSES.md`](LICENSES.md) (what each component is and why) and [`THIRD-PARTY-NOTICES.txt`](THIRD-PARTY-NOTICES.txt) (their full licence texts). FormDAM was MIT licensed up to v1.27.5.

This product includes DNG technology under license by Adobe Systems Incorporated.
<sub>Adobe, Bridge, Lightroom and Photoshop are trademarks of Adobe, and Apple and Photos are trademarks of Apple Inc. FormDAM is an independent project and is not affiliated with or endorsed by them; the names describe file formats and compatibility only.</sub>

<sub>Screenshot content: CC0 photos from Poly Haven.</sub>
