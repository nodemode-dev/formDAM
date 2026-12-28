# Changelog

## 1.36.3

A fix release of 25 December 2026, for Edit With, renaming, search, exports and shared libraries.

### Changed
- Duplicates no longer offers Resolve all exact, Auto-resolve exact sets during scan or the Exact filter. Import skips a file the library already holds, so they never had anything to act on. The page now says that the copies in a set look alike but are not the same file.
- Shared Library: an original over 1 GB is no longer attempted over the network. It stays on the computer that has it, and the Sharing page counts what could not be received. Before, it was tried without a word and could use up a computer's memory.
- The rendered copies formDAM keeps of photos you have viewed are held to about 2 GB; the oldest are removed and made again when needed. Before, they were kept for as long as the photo was in the library.

### Fixed
- Edit With: a program that saves by replacing the file no longer ends the round trip. Its edit now comes back to the photo.
- Opening another library now ends an open Edit With hand-over and says so. Before, a later save in the other program could land on a photo in the library you had just opened.
- Renaming photos in a sequence no longer adds "-1" when a name is only held by another photo of the same rename, or is already right.
- The Rename window shows how the new names will look before you rename. Before, that list stayed empty.
- Searching with only "Looks like" turned on shows the pictures that match, or none. Before, it showed the whole library.
- An export that leaves items out now lists the reasons. Before, it gave only their number.
- A background job that fails now shows its reason. Before, many were announced as finished.
- When formDAM loses touch with a running job, for example a repair or an encrypted package, it says so and its button comes back. Before, the button could stay disabled until the window was reloaded.
- Repair Library no longer counts the same thumbnails as rebuilt on every run.

## 1.36.2

formDAM opens on Android.

### Fixed
- Android: the app opened with "This window is not connected to formDAM" and nothing else. It now opens your library.

## 1.36.1

A small fix release.

### Fixed
- Right-clicking the window no longer opens the browser's menu (Back, Refresh, Save as, Print). It still opened on sliders, checkboxes and colour swatches, and on the opening screen. Text fields keep Cut, Copy and Paste, and formDAM's own right-click menus work as before.

## 1.36.0

formDAM gets the family's looks and menus, a Settings window you can move, and a safer start on Windows.

### New
- 26 looks, the same ones every form app has, in Settings > Appearance. Six are light. formDAM's own glass stays the default and is listed under More looks, with a true black version for those who had AMOLED Black on.
- Settings has its sections in a rail beside the window, joined by a line. Move the window by its head, fold the rail to icons, and go through it with the arrow keys. formDAM remembers all three.
- The side panel can be made wider or narrower and hidden with the tab on its edge.
- Menus work from the keyboard on Windows and Linux: Alt or F10 to reach them, Alt and a letter to open one, then the arrow keys, or type the start of a name. The right-click menus take the same keys.

### Changed
- The opening screen shows a progress bar, as in the other form apps, and Settings has the family's gear.
- Settings > Providers says which keys are saved without opening your computer's password store, so opening it never asks for a password.

### Fixed
- Windows: two ways a start could hang are closed. The engine no longer asks a Windows service (WMI) that may never answer, and nothing it loads or starts can wait on the pipe to its window, which stopped FormWav on one PC. Neither was reported for formDAM. A start that takes too long now says where in the engine's log.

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
