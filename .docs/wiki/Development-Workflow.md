# Development Workflow

How changes to formDAM are made, checked and merged. The branch model and the pull request flow are in `.docs/BRANCHING.md`; the repository rules for agents are in `CLAUDE.md`.

## Conventions

- **Read the living logs first.** `backend/HASHOUT_LOG.md`, `frontend/HASHOUT_LOG.md`, `src-tauri/HASHOUT_LOG.md` and `android/HASHOUT_LOG.md` record why the code is the way it is; add an entry in the same change. `BUILD_NOTES.md` records each release: what was added, fixed and checked. DEV_PLAN and TEST_PLAN ship in the planning sidecar zip.
- **No comments in code.** The rationale goes to the folder's HASHOUT log, tests included.
- **Surgical edits.** Hand-made, single-region edits; no scripted rewriting of tracked files.
- **Zero flash.** Containers exist in their final layout before the first paint; lists are patched by key.
- **Commits** of nodemode-ai's own work have one author and committer, `nodemode-ai <mackin@nodemode.ai>`, and the owner signs them with `fpush`. A contributor, and any chat or agent working for one, commits under the contributor's own name and GitHub email, and nobody else's commits are re-authored, re-signed, squashed or rebased (`CONTRIBUTING.md`). No commit has a `Co-Authored-By`, `Claude-Session` or other attribution line; `.claude/settings.json` keeps Claude Code's own attribution off.
- **Versions** are written vX.Y.Z with dots.
- **Characters.** No emoji and no em dash in markdown; CI checks it.
- **Names.** "Grok Build", never "Grok CLI". Other vendors' names only to name a file format or compatibility (`CLAUDE.md`, Trademarks).
- **Licences.** Every new dependency, binary, model or data file gets a `LICENSES.md` row before it is used; GPL stays outside the bundle, AGPL nowhere.
- **Tests** live in `backend/tests/` (pytest) and `frontend/tests/` (vitest), hand-written, with fixtures made by the test, no network, a temporary library folder. Write only the tests the family test plan names.

## Skills for agents working on the code

`.claude/skills/formdam-skillset/SKILL.md` maps the code (engine, window, shell, Android, providers, menus); `.claude/skills/formdam-skillset/references/android-providers-menus.md` covers the v1.35.0 additions. `.claude/skills/formdam-automation/SKILL.md` is for driving a running formDAM.

## What CI runs

`.github/workflows/ci.yml` runs on pushes to main and `compile_v*`, on pull requests, and by hand. formcompiler releases a commit only when it passed on that exact commit.

| Job | What it checks |
| --- | --- |
| frontend | `npm ci`, `npm audit --audit-level=low`, `npm test` (vitest), `npm run build` |
| backend | `pip install -r requirements.txt`, `compileall` of the engine, then boots the engine and probes it |
| test | the engine tests (`python -m pytest -q tests` in `backend/`), the frontend tests, and `python setup/notices.py --check` |
| window | builds the window, installs Playwright and Chromium, runs the window smoke tests in `frontend/tests/window` |
| scripts | `bash -n` on every shell script; no em dash or emoji in tracked markdown |

`.github/workflows/wiki.yml` publishes `.docs/wiki/` to the GitHub wiki on pushes to main that touch it.

## Local checks before a pull request

```sh
(cd frontend && npm test && npm run build)
(cd backend && python -m compileall -q app && python -m pytest -q tests)
python setup/notices.py --check
```

## Related

[[Getting-Started]] · [[Releasing]] · [[Troubleshooting]]
