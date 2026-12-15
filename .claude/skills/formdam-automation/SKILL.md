---
name: formdam-automation
description: Uses a running formDAM, the Form family's local photo library, from a script or an agent through its engine's loopback REST API. Use when the person wants their formDAM library counted, searched, browsed, imported into, organised into albums or keywords, or its import and scan jobs followed, from outside the window; or asks how to reach formDAM from Claude Code, Codex, OpenCode, Grok Build or another agent on the same computer or in Termux on Android. Needs Automation Access turned on in formDAM's Privacy settings and its token. Not for changing formDAM's own code (use formdam-skillset).
metadata:
  version: "1.35.0"
---

# formdam-automation

formDAM's engine answers only on 127.0.0.1. The window and the desktop app reach it with their own session; every other program is refused until the person turns on Automation Access in Settings > Privacy, which shows a token once. formDAM has no MCP server of its own: agents call the REST API below.

## Connecting

- Address: the desktop app picks a free port at each start; a source run (`./formDAM`) serves on `http://127.0.0.1:8000`. On Android the engine runs inside the app on its own loopback port.
- Every request: header `x-dam-automation: [token]`. Every POST, PUT, PATCH or DELETE also needs `x-dam-local: 1`.
- Turning Automation Access off revokes the token at once; rotating it makes a new one.
- Hidden, Recently Deleted and private items stay encrypted and need the vault, which only the window unlocks.

## Useful routes

| Route | What it does |
| --- | --- |
| `GET /api/health` | version, library folder, whether FFmpeg is there |
| `GET /api/summary` | counts by kind, favourites, albums, people, duplicate sets |
| `GET /api/media/search?q=[text]` | search by name, text found in photos, people, albums and tags |
| `GET /api/media/{id}` and `/api/media/{id}/details` | one item and its metadata |
| `POST /api/import` with `{"path": "[folder or file]", "move": false}` | starts an import job; returns `job_id` |
| `GET /api/jobs/{job_id}` | a job's phase (`running`, `done`, `error`) and counts |
| `GET /api/albums`, `POST /api/albums`, `POST /api/albums/{id}/items` | list, create and fill albums |
| `GET /api/keywords`, `POST /api/keywords` | the keyword list |
| `GET /api/system/android` | on Android, the features the device cannot run |

## Rules

1. Never ask the person for their vault passkey; protected items are the window's.
2. Imports copy by default; pass `"move": true` only when the person asked for the originals to move.
3. Read the job until its phase is `done` or `error` before saying an import finished.
4. The Assistant inside formDAM (Window > Assistant) is a different thing: it runs formDAM's own menu commands through the provider chosen in Settings > Providers.
