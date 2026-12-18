# Testing and Verification Strategy

## 1. Test philosophy

Tests must prove safety properties, not only happy-path output. High-risk behavior is covered with regression tests using temporary directories and local bare Git remotes. Tests must never push to a real user repository.

No code is considered verified because it was reviewed visually. Record exact commands, OS/Python versions and results.

## 2. Current test coverage

The unittest suite currently covers:
- OS-managed lock contention and release;
- corrupt/oversized config/registry preservation, backup, size caps and blocked mutation;
- atomic registry persistence;
- strict per-file and total repository byte budgets;
- rejected unsafe regex patterns and broad allowlist warnings;
- outgoing-history secret detection, including intermediate commits later deleted;
- exact-SHA push to a temporary bare remote and remote-ref verification;
- stale HEAD rejection and fast-forward result reporting;
- GitHub push permission fail-closed behavior;
- managed-workspace path containment, repository-name validation and safe rename/quarantine behavior;
- credential removal from stored/rendered remote URLs and clone/rename Git commands;
- binary/non-UTF-8 outgoing blobs fail-closed behavior;
- bounded subprocess output and timeout handling;
- bounded journal tail reads and GUI event queue;
- bounded watcher snapshots and incomplete-snapshot suppression;
- shutdown safe-skip without Git/GitHub CLI calls and legacy scheduled-task removal;
- cross-platform folder-open command selection.

## 3. Current CI matrix

The workflow runs Python 3.11, 3.12, 3.13, 3.14 and 3.15 on Ubuntu, Windows and macOS (15 jobs). It runs compileall and unittest discovery. Secret scanning uses Gitleaks 8.30.1; CodeQL Advanced uses v4.

For baseline commit 06ffe17d61174f9f3d1f813d391422786de33fbb, all 15 Python jobs, Gitleaks 8.30.1 and CodeQL Advanced v4 passed.

Current code HEAD is f7ad8adba57d485ae2c6581c3284ea034dc9e8f4. Its Python tests, CodeQL and Secret Scan were newly queued at the time of this update; verify all workflows before treating that commit as fully checked.

Integration tests use local bare remotes and do not contact GitHub. This does not prove a real user's GitHub permissions, remote protection rules or credentials.

## 4. Known test gaps

The following are not yet fully covered:
- staged-index scanning and dirty auto-commit (feature remains blocked);
- per-branch authorization and push-all-branches (feature remains blocked);
- full binary and Git LFS object inspection (outgoing binary/LFS blobs currently fail closed rather than being inspected);
- worktree, nested submodule and unusual filename cases;
- a real Windows Task Scheduler install/uninstall smoke test in a disposable VM;
- GUI visual/runtime tests on interactive desktop sessions;
- performance/RSS/CPU/I/O benchmarks on large repositories;
- installer, upgrade, rollback and uninstall tests.

## 5. Test fixtures

Use tempfile repositories and local bare remotes. Configure test-only user.name/email and disable external credential helpers. Never rely on a real GitHub login, internet access, user home directory or existing repository state.

## 6. Tooling

The project currently uses unittest and compileall (standard library), GitHub Actions, CodeQL Advanced and Gitleaks. The runtime application remains standard-library-only. Ruff and static type checking are not yet configured.

## 7. Release gate

A release candidate is blocked by:
- any known critical/high security issue;
- any test that permits unvalidated push;
- data-loss/destructive Git command path;
- lock race or run lifecycle leak;
- unbounded resource path in a default workflow;
- inaccurate platform claims;
- missing recovery guidance.
