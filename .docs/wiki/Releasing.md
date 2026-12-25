# Releasing

formDAM builds nothing for release in its own repository. formcompiler (nodemode-dev/formcompiler) builds, signs and drafts every release from its registry entry for formDAM (apps/formDAM.json there). This repository's job is to land a version bump on main with CI green.

## The release flow

1. **The work** lands on main through pull requests, each merged with a merge commit, never squashed ([[Development-Workflow]]).
2. **The release commit** is the last of a series: `chore(release): X.Y.Z`. It changes every version site (below), adds the release's section to `CHANGELOG.md` and its entry to `BUILD_NOTES.md`.
3. **The pull request.** The owner's `fpush` signs nodemode-ai's own commits, opens the pull request and merges it with a merge commit once `ci.yml` passes. A contributor's commits, a chat's or agent's made for one included, carry the contributor's own name and GitHub email and are never re-authored, re-signed, squashed or rebased.
4. **The build.** The owner runs `formai-build`, which creates (or fast-forwards) `compile_vX.Y.Z` at main's head and starts formcompiler. Nobody pushes a compile branch by hand. `ci.yml` also runs on `compile_v*`.
5. **The gate.** formcompiler reads the version from `frontend/package.json` and checks that `ci.yml` passed on that commit.
6. **The desktop builds.** In `commands` mode: `./build_app --no-install` on macOS (arm64 and x64), `./build_app` on Linux x64 and `call build_app.bat` on Windows x64. Artifacts: the dmg, the deb, the AppImage, the NSIS installer and the MSI. formcompiler signs, notarizes and staples the dmg itself.
7. **The Android extra** (experimental) runs `setup/build_android "$FORMCOMPILER_VERSION"` on Ubuntu 24.04 with Python 3.13, Java 17 and the `aarch64-linux-android` Rust target, and attaches `release-dist/formdam-<version>-android-arm64.apk`. Its failure does not block the desktop release ([[Android]]).
8. **Publish.** The owner reviews the draft and publishes it.

## Version sites

The v1.35.1 release commit (`git show --stat 439e2e1`) changed these, and every release changes the same set by hand:

| File | What changes |
| --- | --- |
| `frontend/package.json` | `version` (formcompiler, `src-tauri/tauri.conf.json` and the Android build read it here) |
| `frontend/package-lock.json` | both version fields |
| `src-tauri/Cargo.toml`, `src-tauri/Cargo.lock` | the shell crate's version |
| `README.md` | the version badge and the `Live - vX.Y.Z` status badge |
| `CHANGELOG.md` | the release's section |

`BUILD_NOTES.md` gets the release's entry in the same series.

## The CHANGELOG

Newest first. Each section is headed with the version, opens with one sentence, then New, Changed and Fixed, written for the person using formDAM to the family's release notes guide.

## Related

[[Development-Workflow]] · [[Desktop]] · [[Android]]
