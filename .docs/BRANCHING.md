# Branching Model

How formDAM's branches, pull requests, releases and tags work. formDAM is maintained by its owner and co-owner (`.github/CODEOWNERS`), with outside contributors through pull requests. Main is the only long-lived branch and the release branch; everything lands on it through a reviewed pull request.

## The branches

```
main ─────●────────●─────────●────────────●──── always releasable, tagged vX.Y.Z
           \      /  \      /              \
            fix/..     feat/..              compile_vX.Y.Z   made by formai-build
                                                             at a release commit
```

| Branch | Role | Rules |
| --- | --- | --- |
| `main` | The release branch, releasable at every commit | `ci.yml` must pass before anything lands. No force-push. Every change arrives through a pull request. |
| `feat/[area]-[slug]` | New capability | Branch from main, pull request back to main. |
| `fix/[area]-[slug]` | Bug fix | Branch from main, pull request back to main. |
| `docs/[slug]` | README, wiki, BUILD_NOTES only | Branch from main, pull request back to main. |
| `chore/[slug]` | Tooling, scripts, dependencies, CI | Branch from main, pull request back to main. |
| `compile_vX.Y.Z` | What formcompiler builds | Created or fast-forwarded by the owner's `formai-build` at main's release commit. Never pushed by hand, never merged back. Kept as the record of what was built. |

## Area prefixes

Use the part of the code the change mostly lives in: `engine`, `vault`, `import`, `search`, `editor`, `ui`, `desktop`, `android`, `providers`, `release`, `docs`.

## Workflow

1. `git switch main && git pull`, then `git switch -c fix/[area]-[slug]`.
2. Commit in small steps, Conventional Commits with the version in the summary when it belongs to a release, and a body that says why. No emoji and no attribution lines. nodemode-ai's own work is committed as `nodemode-ai <mackin@nodemode.ai>`; a contributor, and any chat or agent working for one, commits under the contributor's own name and GitHub email, and nobody else's commits are re-authored, re-signed, squashed or rebased.
3. Run the checks CI runs (Development-Workflow in the wiki).
4. The owner's `fpush` signs the owner's own commits, pushes and opens the pull request. Contributors fork and open a pull request into main.
5. The pull request merges into main with a **merge commit**, never squashed and never rebased, once CI passes.

## Release and tags

1. The last commit of a release series is `chore(release): X.Y.Z`, bumping every version site and adding the CHANGELOG and BUILD_NOTES entries (Releasing in the wiki).
2. After it merges, the owner runs `formai-build`, which makes `compile_vX.Y.Z` at main's head and starts formcompiler.
3. formcompiler builds and drafts the release `vX.Y.Z` with the tag at that commit; the owner publishes it.

Versions are semver. Tags read `v` then three dot-separated integers, `vX.Y.Z`, always with dots, never underscores or hyphens inside the version. Tags live on main's release commits only.

## GitHub protection settings

One-time, in Settings, Branches (or Rules): on `main`, require a pull request before merging, require the `ci` checks, block force pushes and deletions; require code-owner review from `.github/CODEOWNERS`.

## The wiki

Edit pages in `.docs/wiki/`, never in the GitHub wiki interface. `.github/workflows/wiki.yml` publishes the folder when it changes on main. The wiki needs one page created by hand once before the first publish.
