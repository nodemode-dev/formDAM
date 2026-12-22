# formDAM

formDAM is the Form family's local-first photo library and asset manager. It keeps a SQLite catalog of photos, video, audio, documents and design files in a library folder you choose; finds them by text, date, place, people and visual search with on-device models; edits photos non-destructively; and keeps hidden, deleted and private items encrypted in a vault. Nothing leaves the machine unless you send it. A Python engine owns the catalog and the files; a vanilla TypeScript window shows and changes it. It runs in a browser against its local engine, as a Tauri desktop app, and as an Android app. Scripts and agents reach it through its loopback REST API once Automation Access is on; it has no MCP server of its own.

**Current version:** v1.36.0 · **Stack:** Python and FastAPI with SQLite (engine), vanilla TypeScript and Vite (window), Rust and Tauri 2 (desktop shell), Kotlin and Chaquopy (Android shell) · **Platforms:** macOS, Windows, Linux, Android, web (local browser)

## Status at a glance

| Area | State |
| --- | --- |
| Library, import, search, albums, keywords, the viewer and editor | Stable, in the released desktop builds; the engine suite passed for v1.35.0 (343 passed, 1 skipped) |
| Vault (Hidden, Recently Deleted, private albums), files added in place | Stable |
| On-device recognition (people and pets, Look Up, Clean Up, CLIP search) | Stable on the desktop; not on Android |
| Places and offline reverse geocoding | Stable; no map tiles are fetched |
| Providers, the Assistant and Window > Agents | **In testing** · new in v1.35.0 |
| Own titlebar on Linux and Windows | **In testing** · new in v1.35.0 |
| Android app | **In testing** · built by formcompiler's experimental Android extra; the APK was not built or run on a device in this repository's notes. Exports to a folder do not go through Android's save sheet (a known gap, [[Android]]) |
| MCP server | **Not built** · agents use the REST API ([[Agents-and-MCP]]) |

## Where to go

- Using the app: [[User-Manual]], then [[Manual-Library]], [[Manual-Viewer-and-Editor]], [[Manual-Organize-and-Search]], [[Manual-Import-Export-and-Sharing]], [[Manual-Vault-and-Privacy]], [[Manual-Settings]], [[Manual-AI-and-Agents]] and [[Manual-Android]]
- New machine or new contributor: [[Getting-Started]]
- How the parts fit together: [[Architecture]]
- Subsystems: [[Engine]] · [[Vault-and-Security]] · [[Interface]] · [[Agents-and-MCP]] · [[Desktop]] · [[Android]]
- Conventions, CI and branches: [[Development-Workflow]] and `.docs/BRANCHING.md`
- Cutting a release: [[Releasing]]
- Something broke: [[Troubleshooting]]

## Editing this wiki

The source of truth is `.docs/wiki/` in this repository. Edit pages there on a `docs/*` branch and merge them through a pull request. The `wiki` workflow (`.github/workflows/wiki.yml`) publishes the folder to the GitHub wiki on every push to main that touches it. Direct edits in the GitHub wiki interface are overwritten by the next publish. The GitHub wiki must have one page created by hand once, in the GitHub interface, before the first publish can push to it.

Formatting rules for every page: no emoji anywhere, no em dash (use an interpunct `·`, a comma, a colon or parentheses), versions written vX.Y.Z with dots, times in US Eastern, real paths rather than abstract descriptions.
