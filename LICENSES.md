# formDAM license ledger

formDAM itself is Apache-2.0, copyright 2026 NodeAgentc, Inc. (see LICENSE and NOTICE.md; MIT until v1.27.5). Every dependency & binary that enters the tree is classified here before use, per dev-rules licensing policy. The full licence texts of everything shipped are in THIRD-PARTY-NOTICES.txt, written and checked by `setup/notices.py`.

## Adobe DNG patent licence

This product includes DNG technology under license by Adobe Systems Incorporated.

formDAM reads DNG files (RAW decoding through rawpy and LibRaw). Adobe's DNG Specification patent licence is worldwide and royalty-free for reading and writing files that comply with the DNG Specification, on condition that distributed products display the notice above prominently; it is shown in Settings > App > About formDAM, under Licences and notices. Adobe may revoke the licence from anyone who, with their affiliates, brings a patent action against Adobe over reading or writing DNG files. Source: the licence text Adobe ships with the DNG SDK (`PATENTS`).

## Trademarks

Adobe, Bridge, Lightroom and Photoshop are either registered trademarks or trademarks of Adobe in the United States and/or other countries. Apple and Photos are trademarks of Apple Inc. formDAM is not affiliated with or endorsed by Adobe or Apple.

## Shipped inside the app bundle (desktop)

| Component | License | Notes |
| --- | --- | --- |
| tauri, tauri-build | MIT OR Apache-2.0 | shell framework |
| tauri-plugin-dialog | MIT OR Apache-2.0 | startup-failure dialog only |
| regex (crate) | MIT OR Apache-2.0 | port handshake parsing |
| objc2, objc2-foundation, objc2-local-authentication, block2 | MIT (Zlib OR Apache-2.0 OR MIT for the framework crate) | LAContext Touch ID prompt, shell-side (macOS only) |
| security-framework | MIT OR Apache-2.0 | native Keychain read/write of the vault passkey, shell-side (macOS only) |
| windows, windows-future | MIT OR Apache-2.0 | Windows Hello prompt (UserConsentVerifier and its Win32 interop), shell-side (Windows only); already in the tree through Tauri |
| keyring | MIT OR Apache-2.0 | vault passkey in Windows Credential Manager (Windows) or the Secret Service (Linux), shell-side; its Linux backend pulls secret-service, zbus and the RustCrypto aes, cbc, hkdf, sha2 crates, all MIT, Apache-2.0 or BSD-2-Clause, audited 2026-10-20 |
| polkit (pkcheck) | system binary, LGPL-2.0+ | called as a subprocess for the Linux unlock prompt, never linked or bundled; the .deb ships only formDAM's own action file |
| objc2-app-kit | MIT (Zlib OR Apache-2.0 OR MIT) | NSWindow alpha & window number for the full-window controls (macOS only) |
| libloading | ISC | runtime lookup of the compositor blur symbol (macOS only) |
| ureq, serde_json | MIT OR Apache-2.0 | loopback control-channel client (shell -> engine) |
| Python runtime (frozen) | PSF-2.0 | inside the PyInstaller engine, frozen `--onedir` (setup/build_*_app), so every shared library stays a separate, replaceable file |
| fastapi | MIT | engine |
| uvicorn | BSD-3-Clause | engine server |
| Pillow | MIT-CMU | image decode/thumbs |
| numpy | BSD-3-Clause | embeddings math |
| cryptography | Apache-2.0 OR BSD-3-Clause | vault encryption at rest (X25519, HKDF-SHA256, AES-256-GCM); the wheel bundles OpenSSL 3 (Apache-2.0). Dual license, both options permissive (same class as tauri's MIT OR Apache-2.0): flagged for owner review per policy |
| keyring 25.7.0 (Python) | MIT | language model provider keys in the system keychain (macOS Keychain, Windows Credential Manager, the Secret Service on Linux) through the family's shared key store `app/form_secrets.py`; its dependencies jaraco.classes, jaraco.context, jaraco.functools and more-itertools (MIT), SecretStorage and jeepney (BSD-3-Clause and MIT, Linux) and pywin32-ctypes (BSD-3-Clause, Windows) |
| opencv-python-headless | Apache-2.0 | YuNet/SFace inference. On Linux and Windows the wheel also bundles FFmpeg's libraries (LGPL-2.1-or-later, separate shared libraries, source at ffmpeg.org) and OpenSSL (OpenSSL licence); see the wheel's LICENSE-3RD-PARTY.txt. The macOS wheel carries GPL FFmpeg parts (libx264, libx265, rubberband, vidstab, postproc), so macOS builds install OpenCV from source without FFmpeg (formcompiler's `setup.macos`) and `setup/build_macos_app` stops if any of those libraries reach the engine |
| pi-heif 1.4.0 | BSD-3-Clause (bindings); the binary wheel as a whole is LGPL-3.0 because of its libraries | HEIC and HEIF decode only. The wheel bundles libheif and libde265 (both LGPL-3.0) as separate shared libraries in a `--onedir` engine, so they stay dynamically linked and replaceable; source at github.com/strukturag/libheif and github.com/strukturag/libde265. Replaces pillow-heif, whose wheels also bundle the x265 encoder (GPL-2.0), excluded from the freeze with `--exclude-module pillow_heif`. Revisit before any store distribution |
| exifread | BSD-3-Clause | EXIF, GPS & Apple maker-note read (metasvc) |
| rawpy | MIT | RAW decode; the wheel bundles LibRaw (LGPL-2.1 OR CDDL-1.0) as a dynamic lib, same separability reasoning as libheif |
| onnxruntime | MIT | runs the CLIP model for visual search, pets & content labels |
| CLIP ViT-B/32 LAION-2B (onnx-community export of laion/CLIP-ViT-B-32-laion2B-s34B-b79K, int8, revision de693d0) + vocab.json + merges.txt | MIT | fetched by the installers & build script, sha256-pinned, into backend/models; bundled via --add-data like the face models. The BPE tokenizer in services/cliptok.py is written for formDAM against the published vocab & merges |
| GeoNames cities5000, admin1CodesASCII, countryInfo | CC BY 4.0 | backend/app/data/places.json.gz, reduced to name, coordinates, country, admin1 & population; offline reverse geocoding & place search. Attribution: "Place data from GeoNames (geonames.org), CC BY 4.0", shown under the Places page and in README |
| Natural Earth admin-0 countries 1:50m | Public domain | backend/app/data/countries.json.gz, simplified outlines for the Places map & country fallback |
| FormLit (nodemode-dev/formlit) | Apache-2.0 | adapted, with a header line naming the source file in each: the rename token engine (services/renamesvc.py, from formlit rename.py), EXIF reading (services/exifmeta.py read_image, from formlit metadata.py read_exif) and XMP build, parse & JPEG embedding (services/xmpsvc.py, from formlit metadata.py & xmpembed.py; changed to formDAM's record shape, a dam: namespace for favorite & edits, GPS & people fields, and no Camera Raw develop mapping). NOTICE obligations satisfied by this row |
| pyobjc-core, pyobjc-framework-Cocoa, pyobjc-framework-ImageCaptureCore, pyobjc-framework-Quartz | MIT | Python bridge to Apple's ImageCaptureCore (the Photos.app device-import framework) for iPhone/iPad import + ImageIO thumbnail encode for the device browse grid; macOS only |
| YuNet model | MIT | bundled via --add-data |
| SFace model | Apache-2.0 | bundled via --add-data |
| resvg_py 0.5.0 | MIT (binding); resvg and its crates MIT OR Apache-2.0, with Zlib, BSD-2-Clause, BSD-3-Clause, Unlicense OR MIT, Apache-2.0 WITH LLVM-exception and Unicode-3.0 parts, read from the wheel's CycloneDX SBOM 2026-11-29 | SVG and SVGZ thumbnails and renders (services/imagex.py). One compiled library in the wheel, no system dependency; references resolve inside an empty folder |
| fonttools 4.69.1 | MIT | font names, glyph counts, outlines and variable axes for the font resource facts (services/fontres.py), and WOFF and WOFF2 unpacking before a font is checked for location (services/filestrip.py) |
| brotli 1.2.1 | MIT | WOFF2 decompression under fontTools |
| pypdfium2 5.15.2 | Apache-2.0 OR BSD-3-Clause (bindings); the bundled PDFium build BSD-3-Clause with its third-party parts (FreeType, libjpeg-turbo, OpenJPEG, Little CMS, zlib, ICU, Abseil and the like) under permissive licences listed in the wheel's LICENSES folder | PDF page count, text for search, first-page thumbnail and page images (services/docres.py). One shared library in the wheel, used under a process-wide lock because PDFium is not thread-safe |
| pypdf 7.2.0 | BSD-3-Clause | pure Python, no compiled parts. Builds the location-free copy of a PDF that leaves the library without its location (services/pdfstrip.py, services/pdfcopy.py): a new document holding only the pages, their contents and the resources they use, images rebuilt from their pixels, and the written copy read back and checked before it is used |
| pyzipper 0.4.0 | MIT | AES-256 (WinZip AE-2) zip writing and reading for encrypted share packages, services/packagesvc.py |
| pycryptodomex (pyzipper dependency) | BSD-2-Clause and public domain | AES and HMAC under pyzipper |
| LaMa inpainting (opencv/inpainting_lama, inpainting_lama_2025jan.onnx, revision aee6d22) | Apache-2.0 | Clean Up object removal in services/cleanup.py; fetched by the installers & build script, sha256-pinned, into backend/models; bundled via --add-data like the other models. Without it Clean Up falls back to OpenCV Telea |
| EfficientSAM-Ti (opencv/image_segmentation_efficientsam, image_segmentation_efficientsam_ti_2025april.onnx, revision 1e79198) | Apache-2.0 | Clean Up Select Object and distraction outlines in services/cleanmodels.py; sha256-pinned like LaMa |
| BioCLIP image encoder (imageomics/bioclip, MIT; int8 ONNX export Virien/naturdex-bioclip-onnx revision fa3c062, MIT, bioclip_image_int8.onnx) | MIT | Look Up species in services/species.py; sha256-pinned; checked here against the official open_clip weights (cosine 0.91 to 0.99, same top species). Cite: Stevens et al., BioCLIP: A Vision Foundation Model for the Tree of Life, CVPR 2024 |
| BioCLIP species text embeddings (imageomics/bioclip-demo space revision eeb91af, txt_emb_species.npy and .json, 384,490 taxa) | MIT | sha256-pinned download, converted at install to int8 (bioclip_species_int8.npy, about 197 MB) by services/species.py prepare; the fp32 source is deleted |
| Wikidata landmarks, artworks and dishes (backend/app/data/lookup_world.json.gz, built by setup/gen_lookup_data.py via the QLever Wikidata endpoint) | CC0-1.0 | Look Up names, coordinates and artist credits; no attribution required |
| YOLOX-s (opencv/object_detection_yolox, object_detection_yolox_2022nov.onnx, revision 78c368f) | Apache-2.0 | Clean Up distraction suggestions (COCO classes) in services/cleanmodels.py; sha256-pinned like LaMa |
| Form app extensions and identifiers (backend/app/data/form_apps.json) | written for formDAM (Apache-2.0, as the repository) | app ids, names, bundle identifiers and project file extensions, which are facts about the family's apps; no code or text is copied from the FormPortal catalogue it agrees with. App icons are not copied: the engine draws a monogram tile instead |
| lottie-web 5.12.2 (build/player/lottie_light) | MIT | plays Lottie animations in the viewer, loaded only when one is opened; the light build has no expression support, so animation files cannot run script, and the engine replaces every non-embedded image reference before the window sees the data |
| formDAM icon artwork | user-provided | src-tauri/icons/icon.png, used verbatim |
| rapidocr-onnxruntime 1.2.3 (macOS) | Apache-2.0 | text-in-image search (services/ocrsvc.py); the wheel carries its PP-OCR detection, classification and recognition ONNX models (PaddleOCR, Apache-2.0). Installed only by requirements_macos.txt, so the Linux and Windows engines search text with tesseract on PATH |
| Other Python packages frozen into the engine | MIT: annotated-doc, annotated-types, anyio, fastapi, h11, pydantic, pydantic-core, typing-inspection; MIT-0: cffi; BSD-3-Clause: click, idna, pycparser, protobuf, starlette; BSD: uvicorn; Apache-2.0: flatbuffers; Apache-2.0 OR BSD-2-Clause: packaging; PSF-2.0: typing-extensions; exifread: its own permissive notice (Copyright 2002-2007 Gene Cash) | read from the installed metadata of backend/requirements.txt, 2026-10-23 |

## Desktop shell: crates under other licences

Tauri links these crates unedited (no `[patch]` and no vendored copy):

| Crate | Licence | Why it is there |
| --- | --- | --- |
| cssparser, selectors, dtoa-short, option-ext | MPL-2.0 | Tauri's HTML handling (tauri-utils); used unmodified, source at crates.io |
| ring | Apache-2.0 AND ISC | TLS (rustls) |
| webpki-roots | CDLA-Permissive-2.0 | root certificates for TLS |
| r-efi | MIT OR Apache-2.0 OR LGPL-2.1-or-later | used under MIT |

The Linux bundles also carry the build machine's WebKitGTK, GTK and GLib (LGPL-2.1-or-later) as separate shared libraries. This ledger, LICENSE and THIRD-PARTY-NOTICES.txt ship inside every installer (`bundle.resources`); THIRD-PARTY-NOTICES.txt is also frozen into the engine, which shows it under Settings > App > About formDAM, Licences and notices.

## Shipped inside the Android app

The APK carries the engine's Python, the window and the shell; `setup/notices_android.py` writes its own THIRD-PARTY-NOTICES.txt from what it carries (kept texts in `setup/licence_texts/android/`), and LICENSE, NOTICE.md and this ledger go in beside it.

| Component | License | Notes |
| --- | --- | --- |
| Chaquopy 17.2.0 | MIT | embeds the Python 3.13 runtime and runs the engine inside the app |
| Python runtime (Chaquopy's Android build) with OpenSSL 3, SQLite, bzip2 and xz | PSF-2.0; Apache-2.0; public domain; bzip2-1.0.6; 0BSD and public domain | linked by the runtime, as on the desktop |
| AndroidX AppCompat, Activity, Core and WebKit | Apache-2.0 | the shell's window and its start-of-document scripts |
| Kotlin standard library 2.2.21 | Apache-2.0 | the shell is written in Kotlin |
| Pillow 11.0.0, numpy 1.26.2, cryptography 42.0.8 with cffi 1.17.1, Brotli 1.1.0, pycryptodomex 3.21.0 | as on the desktop (MIT-CMU, BSD-3-Clause, Apache-2.0 OR BSD-3-Clause, MIT-0, MIT, BSD-2-Clause and public domain) | Chaquopy's Android builds of the engine's packages; pydantic-core 2.50.5 (MIT) is built from its source by `setup/android_wheels.py`; the pure Python packages are the desktop's |
| FFmpeg and ffprobe 7.1.5 for aarch64-linux-android | LGPL-2.1-or-later (`--disable-gpl --disable-nonfree`; libopus and libvpx BSD-3-Clause) | from the formai-binaries release the engine's record names, checked against its SHA-256, carried as `lib/arm64-v8a/libffmpeg.so`, `libffprobe.so` and the FFmpeg libraries under their own names; separate programs the engine starts as their own processes, never linked into the app and replaceable. The release carries the source; the LGPL text is in the APK's notices |

Not carried on Android, because they have no Android build for Python 3.13: opencv-python-headless, onnxruntime and the ONNX models, rawpy, pi-heif, pypdfium2, resvg_py, rapidocr-onnxruntime and keyring (the Android Keystore wraps the data key instead).

## Build-time only (never distributed)

| Component | License | Notes |
| --- | --- | --- |
| PyInstaller | GPL-2.0 w/ Bootloader Exception | the exception expressly permits distributing frozen proprietary/MIT apps; PyInstaller itself is not shipped |
| vite, vitest, jsdom | MIT | frontend toolchain |
| typescript | Apache-2.0 | frontend toolchain |
| tauri-cli, Rust toolchain | MIT OR Apache-2.0 | compile only |

## External tier-1 binaries (user-supplied PATH, never bundled)

| Component | License | Decision |
| --- | --- | --- |
| ffmpeg / ffprobe 7.1.5 | LGPL-2.1-or-later for the downloaded build; an installed one keeps its own licence | called as subprocess on PATH (video and audio probing, posters, waveforms, cover art, trims and loudness normalising; EXR, HDR, DPX, PSB and, when the build has libjxl, JPEG XL stills; frames of image sequences; VP8 and Opus playable copies of videos the window cannot play); never copied into the bundle, keeping the .app proprietary-safe & the binary user-replaceable. When none is installed, the engine downloads the LGPL build (`--disable-gpl --disable-nonfree`; libopus and libvpx BSD-3-Clause) from the nodemode-dev/formai-binaries release on first run (builds made before the repository was renamed use the older name, nodemode-dev/formcut-binaries, which keeps working), checks every file's SHA-256 against `backend/app/ffmpeg_record.py`, and puts it first on PATH; its source is attached to that release |
| tesseract | Apache-2.0 | OCR for text search; same tier & reasoning as ffmpeg. brew install tesseract |
| pymobiledevice3 (<8) | GPL-3.0-or-later | REMOVED from the bundle at zip v1.15.0: it had been collected into the frozen engine since v0.11.0 w/o a ledger row, & GPL is banned in anything we distribute. The AFC code path remains as an optional dev fallback that only activates if the user pip-installs the package themselves (never bundled); the native ImageCaptureCore path replaces it |

## Capability ledger (src-tauri/capabilities/default.json)

| Permission | Feature that needs it |
| --- | --- |
| core:default | window + event baseline |
| dialog:default | engine startup-failure dialog |

The engine is spawned Rust-side from bundle resources (std Command), so no shell permission exists. The page receives ZERO Tauri APIs: remote-origin (loopback) content gets no IPC in Tauri by design, & this build does not grant any. Touch ID & Keychain run in the shell, triggered by FORMDAM-CTRL lines the engine prints & answered over loopback HTTP w/ the local header; the passkey never enters the page.


Private-API note: the Window blur control uses CGSSetWindowBackgroundBlurRadius (SkyLight), a private macOS symbol resolved at runtime & a decades-old community staple for adjustable window blur. It is a graceful no-op if the symbol vanishes, & the app must not ship to the Mac App Store w/ it.
