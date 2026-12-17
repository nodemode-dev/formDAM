# Manual: formDAM on Android

formDAM for Android runs on Android 14 or newer on 64-bit Arm: tablets, Samsung DeX, Chromebooks and phones. It is the same window and the same engine as on a computer, with the library kept in the app's own storage. It is new in v1.35.0 and has not been run on a real device in the project's notes, so expect rough edges and report what you find.

## Installing

Download `formdam-<version>-android-arm64.apk` from the formDAM release, open it on the device and allow installs from that source when Android asks.

## The screen

The whole menu row (File, Edit, Library, View, Window, Help) shows on every screen, touch-sized on tablets and phones, and scrolls sideways when it does not fit. On a phone the side panel gives way to it.

## Adding photos

Share photos, videos or audio to formDAM from any app (Files, Drive, a mail attachment, the gallery), or open them with formDAM. They are imported into the library, up to 4 GB each.

## Saving to the device

**Download** in the viewer and the grid opens Android's save sheet (ACTION_CREATE_DOCUMENT): choose the device, an SD card or a cloud provider, and the name, then save.

Known gap: **Export...**, web galleries, contact sheets and encrypted packages ask for a folder. On Android that folder can only be inside the app, and these do not open the save sheet yet. To get a file onto the device, use Download.

## What is not available

Each says "Not available on Android" where you would use it, and Settings > App lists them: face and pet recognition, Clean Up, lens corrections and other editing steps that use OpenCV, visual search and Look Up, camera RAW, HEIC and HEIF, PDF page pictures (and PDF text in search, Flatten to Images), SVG pictures, and text found in photos. Video thumbnails and probing work, with the FFmpeg the app carries since v1.35.1.

## Agents through Termux

Window > Agents lists the Assistant's provider, Ollama by its address, and Claude Code, Codex, OpenCode and Grok Build when they are installed in Termux. It asks for Termux's Run commands permission and shows the two setup steps when Termux does not answer. Cursor and Antigravity have no Android version.

## Related

[[User-Manual]] · [[Android]] · [[Manual-Import-Export-and-Sharing]]
