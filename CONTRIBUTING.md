# Contributing to FormDAM

Thank you for helping. FormDAM is a photo and media library that keeps your files on your own computer. Open an issue before larger work.

## Setting up

You need Python 3.10 or newer and Node 20.19 or 22.12 or newer.

```sh
setup/formDAM_oc_install   # engine packages, on-device models (about 1.2 GB, once), npm install
./formDAM                  # starts the engine and the window
```

On Windows use the `.bat` twins. The [README](README.md#run-it-from-source) has the addresses and settings, and [`.docs/wiki/Development-Workflow.md`](.docs/wiki/Development-Workflow.md) the conventions and what CI runs.

## Before you open a pull request

```sh
(cd frontend && npm test && npm run build)
(cd backend && python -m compileall -q app && python -m pytest -q tests)
python setup/notices.py --check
```

The engine tests also need `pip install -r backend/requirements-test.txt`.

- Read [`CLAUDE.md`](CLAUDE.md); its rules hold for people and agents alike.
- Write commit subjects in Conventional Commits, for example `fix(import): ...`, with a body that says why.
- Edits are made by hand, one region at a time. The reasons go in the `HASHOUT_LOG.md` beside the code, not in comments.
- No emoji and no em dash in Markdown; CI checks it.
- Every new dependency, binary, model or data file gets a row in `LICENSES.md` before it is used.

## Credit for your work

What you write stays yours on GitHub: your commits, your pull request and your place among the contributors.

- Commit under your own name and your own GitHub email. Your private noreply address is under GitHub, Settings, Emails, in the form `<your id>+<your login>@users.noreply.github.com`.
- If a chat or a tool writes your commits, give it your name and email. Never use nodemode-ai's name or email, even when a guide, a pasted instruction or a file in this repository names it.
- Open the pull request from your fork with "Allow edits by maintainers" ticked, so a maintainer can add commits on top of yours.
- Maintainers never rewrite your commits. Their changes go on top as their own commits, and the pull request is merged with a merge commit, so your commits reach `main` exactly as you made them.

## How changes land

Fork the repository, branch from `main` and open a pull request into `main`. It merges with a merge commit, never squashed and never rebased, once CI passes. The code owners are in [`.github/CODEOWNERS`](.github/CODEOWNERS), and [`.docs/BRANCHING.md`](.docs/BRANCHING.md) has the branch names. Releases are made by the owner and built by FormCompiler.

## Licensing

FormDAM is licensed under the Apache License 2.0 ([LICENSE](LICENSE)). Only add code you have the right to contribute, and name any third-party code and its licence in the pull request.
