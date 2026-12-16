# Changelog

## 1.35.1

A small fix release.

### Fixed
- Android: the app now carries FFmpeg, so video thumbnails and probing work on the device. Before, there was no Android FFmpeg to carry and the Android build stopped.

## 1.35.0

formDAM comes to Android, gains language model providers with an Assistant and an agent dock, and draws its own titlebar on Linux and Windows.

### New
- Android: formDAM runs on Android 14 or newer tablets, Samsung DeX, Chromebooks and phones, with the same library, albums, places, viewer and vault as on a computer. Share photos, videos or audio to it from any app to add them to the library; Download saves through Android's own save sheet.
- Android: the whole menu row shows on every screen, touch-sized on tablets and phones. Features that need a package with no Android build (face and pet recognition, Clean Up, visual search and Look Up, camera RAW, HEIC, PDF page pictures, SVG, text in photos) say "Not available on Android", and Settings > App lists them.
- Settings > Providers: OpenCode, OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama, LM Studio or any OpenAI-compatible provider of your own, with its address, model and key. Keys stay in the system keychain, or in an encrypted file only you can read.
- Window > Assistant, off until you turn it on: ask in plain words and it runs formDAM's own menu commands for you, such as opening Albums or Advanced Find.
- Window > Agents: start Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity or Ollama on your library folder, with the install command for any that are missing. On Android it offers the agents installed in Termux and Ollama by its address.
- Linux and Windows: formDAM draws its own titlebar with the File, Edit, Library, View, Window and Help menus inside it.
- Linux: View > Use the Desktop's Titlebar keeps your desktop's titlebar and puts the menus in a row under it.

### Changed
- macOS: every menu is in the system menu bar, now with Library, File and Help menus and shortcuts for Import, Keywords, Agents and the Assistant.
- Advanced Find (Ctrl+F) and Keywords (Ctrl+Shift+K) are menu items with the same shortcuts.

### Fixed
- Open in the app finds FormPortal's catalogue and FormPortal itself where FormPortal now keeps them, including a custom apps folder; before, it looked in FormPortal's old macOS folder and only on PATH.
