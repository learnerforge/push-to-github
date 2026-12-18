# Implementation Status — 18 December 2026

**Current tested commit:** c342ea079daef2b117f851c190825c9c0cbc458c  
**Branch:** main  
**Release status:** development / not production-ready

This page records what the current code does, what has test evidence, and what remains intentionally disabled. It supersedes older claims in legacy specifications where they conflict with the current implementation.

## Verified CI evidence

For commit c342ea079daef2b117f851c190825c9c0cbc458c:

| Check | Result |
|---|---|
| Python 3.11 — Ubuntu | Passed |
| Python 3.12 — Ubuntu | Passed |
| Python 3.11 — Windows | Passed |
| Python 3.12 — Windows | Passed |
| Python 3.11 — macOS | Passed |
| Python 3.12 — macOS | Passed |
| Secret Scan (Gitleaks) | Passed |
| CodeQL Advanced | Passed |

The six Python jobs run compilation and unittest discovery. Integration tests create temporary local Git repositories and bare remotes; they do not publish to a real GitHub repository.

This verifies the tested core paths on those CI runners. It does not verify an interactive GUI session, a packaged installer, a user's actual repositories, every scheduler configuration, or long-duration performance.

## Implemented safeguards

### Run lifecycle and locking
- POSIX uses flock; Windows uses msvcrt.locking.
- The lock is held by an open OS file handle. The kernel releases it when the process exits.
- Lock-file age is not used to steal a lock.
- A run opened in the journal is closed in the runner's cleanup path, including preflight failure.
- Lock files remain on disk as diagnostic metadata; they are not deleted on release.

### Shutdown
- SyncEngine.quick_push() returns skipped.
- It does not execute Git commands or push HEAD.
- The shutdown report therefore records a partial outcome rather than a false success.

### Scan completeness and history
- Per-file content reads are capped in raw bytes, not decoded characters.
- A truncated or unreadable candidate file makes the scan incomplete; incomplete scans cannot authorize synchronization.
- Candidate enumeration is NUL-delimited and capped at 20,000 paths.
- Outgoing history is walked in commit order and changed blobs are inspected, so a secret introduced in an intermediate commit and removed later is still detected.
- Outgoing-history budgets: 1,000 commits, 5,000 changed blobs, 64 MiB total blob content; each blob must fit the configured per-file content scan limit.
- Reaching a history budget, encountering a Git LFS pointer, or being unable to inspect a non-blob/submodule marks history validation incomplete.
- Secret values are not included in findings.

### Git mutation
- Dirty worktrees are not auto-committed. If auto-commit is enabled in config, the operation is blocked with a reason.
- Push-all-branches is blocked because each branch needs independent validation.
- Before sync, the engine rechecks full HEAD SHA, branch, sanitized origin identity and clean worktree.
- After fetch, it verifies the upstream SHA has not changed since scan.
- It pushes an explicit full-SHA-to-branch refspec, never an ambiguous HEAD.
- It verifies the remote branch points to the exact pushed SHA before reporting success.
- A changed repository or remote after scan causes a skip/block and requires a fresh scan.

### Subprocess output
- Git and GitHub CLI output is captured through temporary files and read into memory with a 4 MiB cap per stream.
- Truncated output is returned as a failed command result, not a successful partial result.
- Temporary-file disk consumption is not yet quota-limited; this remains a resource-hardening task.

### Reporting
- A run with blocked or skipped repository work is classified as partial, not clean.
- Remote URLs are sanitized before being stored in scan results.
- The historical Gitleaks false positive in the engineering audit is ignored by one exact fingerprint in .gitleaksignore; no broad path or rule suppression was added.

## Deliberately unavailable

These are disabled because their validation contracts are not complete:

1. Automatic commit of dirty worktrees. The current path must not use git add -A and commit without validating the exact staged index.
2. Push all branches. The current scan/push contract validates only the current branch.
3. Shutdown push. There is no fresh scan budget and validated commit handoff for shutdown yet.

Do not re-enable these by changing a config default or removing a guard. First implement the documented validation and regression tests.

## Known remaining engineering work

| Area | Remaining issue |
|---|---|
| Watcher | Full recursive workspace snapshot on each polling cycle; needs bounded/native event strategy and debounce |
| Journal / GUI | GUI history reader still loads more journal data than necessary; bounded tail reader and bounded UI queue required |
| Lock scope | Global lock exists; per-repository locks are required before parallel repository work |
| Filesystem | Git worktrees with a .git file need explicit support; symlink and submodule policy needs more integration coverage |
| Scanner | Binary files are not content-scanned; Git LFS pointers block push until LFS object scanning exists |
| Regex | User-configured regex complexity needs stronger validation/timeout strategy |
| Persistence | Config/registry corruption recovery, schema versioning and atomic-write durability remain incomplete |
| GUI | The GitHub Desktop-inspired shell is not visually/runtime-tested and is not yet a complete repository health/security centre |
| Packaging | Installer, upgrade, uninstall, signed release and real-user smoke tests remain outstanding |
| Performance | No representative benchmark/RSS measurements have been recorded yet |

## Next implementation order

1. Replace disk-backed unbounded subprocess capture with bounded streaming capture.
2. Add safe regex policy and binary/LFS policy tests.
3. Add bounded journal tail reading and bounded GUI worker/event queues.
4. Replace full-tree watcher polling with native notifications or a bounded fallback.
5. Add per-repository locking and worktree/submodule handling.
6. Implement staged-index validation before re-enabling auto-commit.
7. Add visual GUI tests, packaging and measured performance benchmarks.

## Release rule

Do not call the application production-ready until all critical/high risks are closed, tests cover each mutation path, all supported operating systems are tested, performance is measured, and install/upgrade/recovery workflows pass.
