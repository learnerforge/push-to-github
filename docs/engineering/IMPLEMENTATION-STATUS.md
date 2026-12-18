# Implementation Status — 18 December 2026

**Current code commit:** f7ad8adba57d485ae2c6581c3284ea034dc9e8f4  
**Branch:** main  
**Release status:** development; not production-ready

This is the authoritative status of the current implementation. Older specifications and release notes are historical wherever they conflict with this page.

## Verification evidence

The last fully verified baseline commit was 06ffe17d61174f9f3d1f813d391422786de33fbb. For that commit:

| Check | Result |
|---|---|
| Python 3.11–3.15 on Ubuntu | Passed |
| Python 3.11–3.15 on Windows | Passed |
| Python 3.11–3.15 on macOS | Passed |
| Secret Scan — Gitleaks 8.30.1 | Passed |
| CodeQL Advanced v4 | Passed |

The Python workflow runs compileall and unittest discovery across a 15-job OS/Python matrix. GitHub Actions checkout v7 and setup-python v7 are used. Integration tests create temporary local Git repositories and bare remotes; they never push to a real user repository.

For current HEAD 071ba75c3afe4a847c4af542092c5ebb48c1faa5, Python tests, CodeQL and Secret Scan were newly queued when this status was last checked. Do not treat the current HEAD as fully verified until all 15 Python jobs and both security workflows complete successfully. The tests do not verify an interactive GUI session, a packaged installer, real user repositories, long-duration performance, or every Windows Task Scheduler configuration.

## Implemented safeguards

### Run lifecycle and locking
- POSIX uses flock; Windows uses msvcrt.locking.
- The OS releases the advisory lock when the owning process exits; lock-file age is never used to steal a live lock.
- Run closure and lock release are handled through the runner cleanup path, including preflight failures and pipeline exceptions.
- Lock files remain as diagnostic metadata.

### Shutdown
- Shutdown-triggered pushing is disabled.
- The manual shutdown trigger is a safe skip; it skips Git and GitHub CLI environment checks and executes no repository command.
- Configuration migration turns off legacy shutdown settings.
- The scheduler installer removes the legacy shutdown task; it reports failure if deletion is denied.
- Windows Task Scheduler installation is explicitly Windows-only.

### Scan completeness and history
- Working-tree content reads use strict raw-byte limits: 1 MiB per file by default and 64 MiB total repository content.
- Candidate enumeration is NUL-delimited and capped at 20,000 paths.
- Truncated, unreadable or otherwise incomplete scans cannot authorize a push.
- Outgoing history is scanned in commit order, including intermediate versions later deleted.
- Outgoing-history budgets are 1,000 commits, 5,000 changed blobs and 64 MiB total blob content; each blob must fit the configured per-file scan cap.
- A Git LFS pointer, binary/non-UTF-8 outgoing blob or uninspectable submodule/non-blob marks history validation incomplete and blocks push.
- Existing/baseline binary files are not text-scanned by the working-tree text scanner. New binary content in outgoing commits requires manual review until a binary-aware scanner exists.
- Common catastrophic regex patterns are rejected. Invalid patterns or invalid scan limits make the scan incomplete.
- Broad allowlist globs produce warnings because allowed files bypass secret scanning.
- Secret values are not included in findings or logs.

### Git mutation and push authorization
- Dirty-worktree auto-commit is blocked even if enabled in configuration; exact staged-index validation is not implemented.
- Push-all-branches is blocked; only the current branch has a validated push path.
- GitHub remotes require confirmed push permission. Unknown permission fails closed.
- Before sync, the engine rechecks full HEAD SHA, branch, sanitized origin identity and clean worktree.
- After fetch, it verifies the upstream SHA has not changed since scan.
- It performs fast-forward-only integration; if HEAD changes, it records the resulting SHA and requires a fresh scan before pushing.
- Push uses an explicit full-SHA-to-branch refspec, never an ambiguous HEAD.
- The remote branch is queried after push and must point to the exact validated SHA before success is reported.
- Repository or remote changes after scan cause a block/skip and require a fresh scan.

### Resource bounds
- Git/GitHub subprocess output is drained through concurrent pipe readers; each stream retains at most 4 MiB in memory.
- Output beyond the cap is discarded while pipes continue draining; truncated output is treated as a failed command result.
- Journal history reads are capped at 128 KiB / 1,000 lines.
- The Tk event queue is capped at 1,000 events and processes at most 100 events per UI tick. Low-priority log events may be dropped when full; critical callbacks wait briefly and fail closed if the queue remains full.
- Watcher snapshots are capped at 10,000 files, 50,000 directories and depth 16. Hidden trees, symlinks and common generated dependency/build directories are skipped.
- An incomplete watcher snapshot never triggers automatic synchronization. The polling debounce timer restarts on each observed change.

### Persistence and reporting
- Config files are capped at 1 MiB and registry files at 8 MiB.
- Corrupt/oversized config or registry files are copied to timestamped recovery backups where possible. For files larger than twice the configured size budget, the original is preserved and duplicate backup is skipped to avoid uncontrolled disk use.
- Corrupt state is not treated as empty defaults; reads/mutations are blocked and the original file is not overwritten.
- Valid config/registry writes use a unique temporary file, flush/fsync, atomic replace and parent-directory fsync where supported.
- Remote URLs are sanitized before entering scan results, journals, reports, registry state, clone commands and Git origin configuration.
- Runs with blocked/skipped repository work are reported as partial, not clean.

### Frontend and platform support
- Tkinter/ttk remains the lightweight desktop GUI.
- The GitHub Desktop-inspired navigation shell is implemented.
- Folder opening has Windows, macOS and Linux adapters.
- Core tests run on Windows, Linux and macOS. The interactive GUI has not completed visual/runtime testing.
- Windows Task Scheduler is Windows-only; Linux/macOS scheduling must be provided externally.

## Deliberately unavailable

Do not re-enable these by changing configuration defaults or removing guards:

1. Dirty-worktree automatic commit — requires exact staged-index scanning and race-safe index validation.
2. Push-all-branches — requires independent scan and authorization for every branch.
3. Shutdown push — requires a bounded shutdown handoff of a previously validated exact SHA.
4. Binary/Git LFS content scanning — outgoing binary/non-UTF-8 blobs and LFS pointers block push; full object inspection is not implemented.

## Remaining engineering work

| Area | Remaining issue |
|---|---|
| Regex | Conservative pattern rejection exists; no hard execution-time sandbox/timeout |
| Scanner | Full binary and Git LFS object inspection; more path/symlink/submodule cases |
| Watcher | Native filesystem notifications; current bounded polling fallback is safe but less efficient |
| Persistence | Schema versioning, explicit migrations beyond shutdown settings, and a recovery UI |
| Locking | Per-repository locks before any parallel repository work |
| Git support | More integration coverage for worktrees, submodules and unusual filenames |
| GUI | Live repository health dashboard/security centre, visual tests, accessibility and high-DPI verification |
| Scheduler | Cross-platform scheduler adapters and disposable-VM install/uninstall smoke tests |
| Distribution | Installer, upgrade, rollback, uninstall and signed release artifacts |
| Performance | Representative RSS, CPU, I/O and large-repository benchmarks |

## Next implementation order

1. Add full binary/LFS inspection and additional scanner path cases; outgoing uninspectable blobs already fail closed.
2. Add schema versioning and recovery UI.
3. Add per-repository locking before parallel work.
4. Finish GUI health/security centre and visual/runtime tests.
5. Add cross-platform scheduler support or clearly scope the product to Windows-first scheduling.
6. Package and measure the application on representative repositories.

## Release rule

Do not call URGithub production-ready until all critical/high risks are closed, the full mutation paths are covered, security workflows pass, supported platforms are tested, performance is measured, and install/upgrade/recovery workflows pass.
