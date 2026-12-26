# Troubleshooting

Real failures recorded in `CHANGELOG.md`, `BUILD_NOTES.md` and the HASHOUT logs, each with its fix.

## Running from source

| Symptom | Cause and fix |
| --- | --- |
| "the engine is not installed" or "the interface is not installed" | Run `setup/formDAM_oc_install` (or just `./formDAM`, which installs what is missing). |
| The window says it is not connected | Open the address the boot printed, ending in `#dam-key=...`; the window trades the key for its session. |
| The Android app opens with "This window is not connected to formDAM" (v1.36.1 and earlier) | The app wrote the window's key into its address in a form the window could not read. Update to v1.36.2. |
| A script gets refused | Automation Access is off. Settings > Privacy turns it on and shows the token; send it as `x-dam-automation`, with `x-dam-local: 1` on every write. |
| No video thumbnails, waveforms or audio tags | ffmpeg is missing. Put it on PATH, or set `FORM_FFMPEG_AUTO=1` so a source run downloads the checked build. |

## Desktop apps

| Symptom | Cause and fix |
| --- | --- |
| The engine did not start | The app says why, with the engine's last lines and where its log is (`src-tauri/src/engine_start.rs`). |
| The engine stopped before it served the window, started with no console | Fixed in v1.30.1: an engine with no input or output streams now sets up its log safely. Update. |
| Windows: the installer stops with a file in use | Fixed in v1.34.0: the installer ends a running engine first. |
| Windows: the engine kept running after formDAM ended | Fixed in v1.32.0: the engine is tied to the app by the system and ends with it (and since v1.31.0 it stops by itself when the app is gone). |
| Linux AppImage crashes at start on Wayland | Fixed in v1.34.0: it uses the system's Wayland libraries when present. `FORMDAM_BUNDLED_WAYLAND=1` keeps the AppImage's own copies; the deb is not affected. |
| Linux: no AppImage in a build | Fixed in v1.32.4: the AppImage step now sees every engine library folder. |
| Linux: formDAM is not in the applications menu | The AppImage adds itself on first start; Settings > App turns that on and off. |
| macOS: no menus inside the window | By design: every menu is in the system menu bar. |

## Vault and files

| Symptom | Cause and fix |
| --- | --- |
| Hidden, Recently Deleted or a private album will not open | It is encrypted; unlock it with the vault passkey. Ten wrong tries in five minutes lock it out for a while. |
| A file added in place is gone from its folder | You hid, deleted or made it private, so formDAM moved it into the vault after checking the encrypted copy. Restore puts it back where it was. |
| Plain copies of protected items are still on disk | They come from an older version. Settings > Vault & Keychain, Show Plain Copies; Move into the Vault or ignore each one; Scan Again repeats the search. |
| Delete forever did not delete a file | A file added in place is given back to its place, never destroyed. |
| A PDF asks to be flattened when shared | It holds something formDAM cannot rebuild safely without its metadata. Agree to flatten (pages become pictures, text no longer selectable) or share it another way. |

## Android

- **"Not available on Android"**: the feature needs a package with no Android build ([[Android]]); Settings > App lists them.
- **An export cannot be found on the device**: Export... writes to a folder path inside the app on Android (a known gap). Use Download in the viewer or grid, which opens Android's save sheet.
- **No agents in Window > Agents**: install Termux, allow its Run commands permission, and install the agents inside Termux.

## Related

[[Getting-Started]] · [[Desktop]] · [[Vault-and-Security]] · [[Android]]
