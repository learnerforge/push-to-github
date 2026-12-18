# Changelog

All notable user-visible changes are recorded here. The project is not yet at a production v1.0 release.

## Unreleased — 18 December 2026

### Safety and correctness
- Fixed repository rename handling to remove the undefined URL variable and strip embedded credentials/query tokens before updating the Git origin and registry.
- Prevented fallback Git clone operations from persisting credentialed HTTPS URLs in .git/config or registry state.
- Replaced age-based lock stealing with OS-managed advisory locking on POSIX and Windows.
- Disabled shutdown-triggered pushes; the installer removes legacy shutdown tasks and the manual trigger performs a safe skip.
- Blocked dirty-worktree auto-commit and push-all-branches until exact staged-index/per-branch validation is implemented.
- Added outgoing-history scanning that detects secrets in intermediate commits even if the file is later deleted.
- Added complete-scan gates, strict byte limits, per-repository scan budgets, conservative regex rejection and broad-allowlist warnings.
- Added GitHub push-permission confirmation and fail-closed behavior for unknown permission.
- Revalidated repository state before mutation; pushes use an explicit full-SHA refspec and verify the remote branch SHA.
- Added safe fast-forward reporting with the resulting HEAD SHA.

### Resource bounds and recovery
- Streamed subprocess output with a 4 MiB per-stream in-memory cap and explicit truncation/timeout results.
- Bounded journal tail reads, GUI event queue and workspace watcher snapshots.
- Added timestamped backups for corrupt config/registry files and atomic durable writes for valid state.
- Added safe legacy shutdown-setting migration.

### Desktop and CI
- Updated the Tkinter shell and added cross-platform folder-open behavior.
- Updated GitHub Actions to current major versions and expanded CI to Python 3.11–3.15 on Windows, Linux and macOS.
- Updated Gitleaks to 8.30.1 and retained CodeQL Advanced v4.

### Known limitations
- Dirty-worktree auto-commit, push-all-branches and shutdown pushing remain disabled.
- Outgoing binary/non-UTF-8 blobs and Git LFS pointers now mark history validation incomplete and block push; existing/baseline binary files remain outside text scanning.
- Native filesystem notifications, complete GUI visual tests, packaging and performance benchmarks remain future work.
