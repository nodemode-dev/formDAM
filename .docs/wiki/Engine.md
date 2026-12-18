# Engine

The engine is Python and FastAPI in `backend/app/`, listening on 127.0.0.1 only: port 8000 from source, a free port in the desktop app and on Android. It owns the catalog, the library folder, the vault and every background job; the window, scripts and agents are its clients.

## Layout

| Path | What lives there |
| --- | --- |
| `backend/app/main.py` | The app: startup work (thumbnail upgrades, housekeeping, sync, the family server), the local-only guard, the routers under `/api`, and the built window served at the root address when frontend/dist exists (after a build) |
| `backend/app/config.py` | Paths from the environment: the library root (`FORMDAM_LIBRARY`), `dam.db`, originals, cache, models |
| `backend/app/db.py` | The SQLite schema and helpers; `media` rows carry the SHA-256, the path relative to the library, the kind and the metadata |
| `backend/app/libraries.py` | The libraries this computer knows (File > Open Library...) |
| `backend/app/jobs.py` | Background jobs: `start(kind, target)`, `get(job_id)`, and `running(kind)` to see whether one of a kind is still going |
| `backend/app/routers/` | The HTTP surface, one module per area |
| `backend/app/services/` | Decoding (`decode.py`, `rawdev.py`, `mediainfo.py`), thumbnails (`thumbs.py`, `fsthumbs.py`), metadata and XMP (`exifmeta.py`, `metasvc.py`, `xmpsvc.py`), search (`query.py`, `clipsvc.py`, `ocrsvc.py`), faces and Look Up (`facesvc.py`, `lookup.py`, `species.py`), editing (`editsvc.py`, `cleanup.py`), places (`geosvc.py`), output and sharing (`outputsvc.py`, `packagesvc.py`, `gallerysvc.py`, `gpsscrub.py`, `pdfstrip.py`, `pdfflatten.py`), sync (`syncsvc.py`), providers and agents |
| `backend/app/dedup/` | Visual duplicate finding (vendored deduplakit core) |
| `backend/app/familyserver.py`, `backend/app/services/familynet.py` | The family sharing server between computers, opt-in |
| `backend/app/ffmpeg_fetch.py`, `backend/app/ffmpeg_record.py` | The desktop app's ffmpeg download, checked against the recorded SHA-256 |
| `backend/app/android_guard.py` | What the Android engine cannot carry, and the "Not available on Android" answer |
| `backend/desktop_entry.py` | The entry the desktop app freezes with PyInstaller |
| `backend/formdam_android.py` | The entry Chaquopy calls on Android |

## How it works

Importing fingerprints each file with SHA-256 and either copies it into the library's originals, moves it, or adds it in place (pointing at the file where it is). Thumbnails and previews are made in the background and cached. Search runs over names, text found in photos, people, albums, tags, dates and places, plus CLIP visual search when the model is installed; reverse geocoding uses bundled place data, so no map service is called. Edits are stored as settings and rendered on demand; originals are never changed. Hidden, Recently Deleted and private items are encrypted in the vault ([[Vault-and-Security]]).

## The contract

1. A new feature is a router plus a service; the router stays thin and every write goes through the local-only guard.
2. Long work is a job (`jobs.start`), reported with its phase (`running`, `done`, `error`) and counts.
3. Never delete a file added in place: give it back to its place instead.
4. A new dependency, model or data file gets a `LICENSES.md` row first; `python setup/notices.py --check` fails CI otherwise.
5. A package with no Android build is listed in `backend/app/android_guard.py`.

## Checks

```sh
cd backend && python -m compileall -q app && python -m pytest -q tests
```

## Related

[[Architecture]] · [[Vault-and-Security]] · [[Agents-and-MCP]] · [[Android]]
