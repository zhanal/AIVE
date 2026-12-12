# GitHub repository and hash-format compatibility

The project is published at [zhanal/AIVE](https://github.com/zhanal/AIVE).
The first pushed branch is `codex/full-editor`, which GitHub selected as the
default branch. The local branch tracks `origin/codex/full-editor`.
The earlier destination remains configured locally as `previous-origin`.

## Why the commit IDs changed on 12 December 2026

The original checkout used SHA-1 object IDs. The newly selected GitHub repository
advertised `object-format=sha256`, so its first push rejected the SHA-1 history.
The compatible history was prepared in a separate repository using Git fast-export
and fast-import. This creates different commit IDs while retaining the source.

Before switching the active checkout, verification confirmed:

- All **15 commits** retained author, committer, timestamps, messages and parent order.
- All **95 current files** retained their paths, file modes and exact content.
- The converted history pushed successfully to the selected GitHub repository.
- Git's object-integrity check passed after the local metadata switch.
- A fresh source-only GitHub clone used SHA-256, matched the pushed commit and file
  tree, and had a clean working tree.

The original Git metadata is preserved locally at
`.logs/git-hash-compatibility-20261212/sha1-backup.git`. Detailed verification and
full commit-ID mapping are in the adjacent `verification.json`. Both are ignored
local recovery data; do not remove the backup while earlier commit references are
still needed. The source files, Python environment, credentials, SQLite database,
media and running-service locations stayed in place.

## Using the repository

Continue working in the same project folder. Use the usual commands:

```powershell
git status
git log --oneline -5
git push
```

A successful push is verified by matching local `HEAD` with the remote branch.
Check `git rev-parse --show-object-format` when diagnosing future compatibility
issues. This checkout and its GitHub origin now both use `sha256`.

Older documentation records the commit IDs that existed when those checks were
performed. Use this table to locate the corresponding commits in GitHub history.

| Earlier SHA-1 prefix | Current SHA-256 prefix | Commit |
| --- | --- | --- |
| `3a23d6d` | `901cfc0bfeb5` | Create the verified local video editor foundation and learning guide |
| `c9f048c` | `76262276c0b6` | Build the local video editor with durable jobs and verified media exports |
| `c8adfd6` | `4f48d670df49` | Validate picture and narration durations independently |
| `00ce1a9` | `f443d0aaf640` | Document first-time setup for AI and YouTube services |
| `b7d9d43` | `1e3b19f034a6` | Document function-level time and space complexity |
| `0980a90` | `8820b716cbd2` | Add stable clip nodes and direct sequence rearrangement |
| `762bc50` | `ec8c2696e175` | Document implementation architecture and reviewer walkthrough |
| `29fc2c3` | `725dccdfab0b` | Add incremental scene rendering and four-slide preview demo |
| `4ffe701` | `efc392aebd6b` | Add narration-led editing and reliable scene photo reuse |
| `bccc5f1` | `7e3415a8908a` | Clarify applied edit plans and record browser acceptance |
| `47eeff0` | `c1b5f81130ee` | Record imported-media workflow and Windows test verification |
| `bbad577` | `8f14294b5f85` | Verify private YouTube upload and clarify provider failures |
| `f8644a3` | `a659564e0a28` | Verify standard voice and explain thumbnail recovery |
| `5602206` | `86a5c0fdf67a` | Verify complete film with live ElevenLabs narration |
| `0a808ce` | `f30c6412ab23` | Use zhanal AIVE as the project repository |

GitHub's [hash mismatch guidance](https://docs.github.com/en/get-started/using-git/pushing-commits-to-a-remote-repository#dealing-with-hash-algorithm-mismatch-errors)
explains the requirement to use matching repository algorithms. The compatibility
work establishes source publication; the remaining live application requirements
are tracked separately in [REQUIREMENTS.md](REQUIREMENTS.md).
