# Manual: Settings

File > **Settings...** (Ctrl or Cmd+, ; on macOS in the formDAM menu), or the gear at the foot of the side panel. The panes are listed on the left; formDAM reopens the one you used last.

| Pane | What you set |
| --- | --- |
| Appearance | **Interface size**: pick a size or type one from 50 to 200% (View > Zoom In, Zoom Out and Actual Size, or Ctrl or Cmd with +, - and 0, do the same). **Accent color** (or a Custom accent). **AMOLED Black (true black for OLED screens)**, off by default. **Glass**: presets (Standard, Subtle, Max glass) and sliders for the translucent panels, the tile corner radius. **Window fade** (Fade amount, Fade tint, Fade frost, Fade blur). **Saved presets**: Save preset, Delete preset; Reset theme |
| Side panel | **Panel glass** and **Top bar glass**: Opacity and Blur for each |
| Background | **Interactive hexagon background**, with Effect radius, Glow (hex lines), Bloom (light wash) and Gradient |
| App | **Show the menu bar icon** (import photos, videos and folders while the window is closed; closing the window then hides formDAM instead of quitting). On a Linux AppImage, **Add to the applications menu (AppImage)**. On Linux, **Use the Desktop's Titlebar**. On Android, the features not available there. Show preload diagnostics. **About formDAM** (version) and **Licences and notices** |
| Library | Where the library is and what it holds: the Database, Models and Store |
| Vault & Keychain | **Vault passkey** (Current vault passkey, Update the saved passkey) and the **Plain copies of protected items** list (Show Plain Copies, Move into the Vault, Scan Again) |
| Privacy | **Automation Access (scripts, AI agents & MCP tools)**: off, or on with a token (Copy Token, New Token) ([[Manual-Vault-and-Privacy]]) |
| Providers | The language model providers for the Assistant ([[Manual-AI-and-Agents]]) |

Help > Providers... and Help > Licences and Notices open those panes directly.

## Settings from the environment (running from source)

A .env file in the backend folder (copy `backend/.env.example`): `FORMDAM_LIBRARY` (the library folder), `FORMDAM_MODELS` (the models folder), `FORMDAM_TRASH_DAYS` (how long Recently Deleted keeps items, 30), `FORMDAM_FACE_THRESHOLD`.

## Related

[[User-Manual]] · [[Manual-Vault-and-Privacy]] · [[Manual-AI-and-Agents]]
