# Implementation Plan and Release Gates

## Strategy

Deliver correctness in small reviewable commits. Preserve the Tkinter frontend and standard-library runtime while the core engine is stabilized. Any code change that affects discovery, scanning, Git mutation, persistence or lifecycle must have a regression test.

## Phase 0 — Documentation baseline

- [x] Inspect the repository tree and core execution modules.
- [x] Record product invariants, system boundaries, state machines and mutation contracts.
- [x] Mark `docs/spec/` as historical and point to the authoritative engineering contracts.
- [x] Review the main trigger → discovery → scan → validate → sync → report call path.
- [ ] Finish a line-by-line reconciliation of every historical specification paragraph.

**Exit gate:** current mutation paths and safety restrictions are documented. Historical docs must not be treated as executable behavior.

## Phase 1 — Safety regression tests

- [x] Establish unittest framework and temporary local Git fixtures.
- [x] Cover OS-managed lock contention and release.
- [x] Cover shutdown safe-skip; shutdown performs no Git/GitHub command.
- [x] Cover stale HEAD/upstream and changed repository state at final push gate.
- [x] Cover journal closure on preflight failure.
- [x] Cover strict scan byte caps, incomplete scan behavior and outgoing-history secret detection.
- [x] Cover bounded Git subprocess output and timeout handling.
- [x] Cover exact-SHA push to a temporary bare remote and remote-ref verification.
- [x] Cover uncertain push outcomes and remote reconciliation.
- [x] Cover managed-workspace path containment, repository-name validation and safe quarantine refusal.
- [x] Cover remote credential removal from logs, journal, registry and rendered reports.
- [ ] Expand worktree, nested submodule, unusual filename and platform edge-case coverage.

## Phase 2 — Critical safety fixes

1. [x] Disable shutdown quick-push; shutdown records a safe skip.
2. [x] Replace check-then-write lock with OS-managed advisory locking.
3. [x] Close opened runs and release locks through cleanup paths.
4. [x] Revalidate HEAD, branch, origin, upstream ref/SHA and clean worktree before mutation.
5. [x] Push an explicit validated full SHA and verify the remote branch.
6. [x] Reconcile uncertain push outcomes against the remote ref.
7. [x] Scan outgoing history under commit, blob, byte and wall-clock budgets.
8. [x] Block dirty-worktree auto-commit and push-all-branches until separately validated.
9. [x] Bind scans/sync to the canonical repository path inside the managed workspace.
10. [x] Validate repository names before filesystem operations.
11. [ ] Add per-repository locks before enabling parallel repository mutation.

**Exit gate:** automated tests prove no push occurs after validation becomes stale or when repository/remote state is unknown. Per-repository parallel mutation remains disabled.

## Phase 3 — Scanner and resource bounds

- [x] Strict per-file content byte cap and truncation state.
- [x] Per-repository total content-scan budget (64 MiB default).
- [x] Candidate path cap and NUL-delimited Git path enumeration.
- [x] Outgoing-history limits for commits, changed blobs, total bytes and wall-clock duration.
- [x] Incomplete history, oversized outgoing blobs, LFS pointers and uninspectable objects block push.
- [x] Bounded Git/GitHub subprocess output with truncation treated as failure.
- [x] Bounded report-only file-history walk.
- [x] Bounded journal tail reader and GUI event queue.
- [x] Bounded polling watcher; incomplete snapshots suppress automatic triggers.
- [x] Conservative rejection of common catastrophic regex patterns.
- [ ] Add hard regex execution-time isolation/timeout; current pattern checks are heuristics.
- [ ] Add full binary and Git LFS object inspection.
- [ ] Benchmark RSS, CPU, I/O and scan latency on representative large repositories.

**Exit gate:** resource caps are explicit and incomplete scans never authorize push. Performance claims remain provisional until reproducible benchmarks exist.

## Phase 4 — Persistence and recovery

- [x] Preserve corrupt config/registry files where recovery-copy budgets permit.
- [x] Block mutations when config/registry loading fails; never silently replace corruption with defaults.
- [x] Atomic durable config/registry writes.
- [x] Bound persistent state file sizes (1 MiB config, 8 MiB registry).
- [ ] Add config/registry schema versioning and explicit migration framework.
- [ ] Add journal schema version and interrupted-run recovery inference.
- [ ] Add user-facing recovery UI/CLI diagnostics.
- [x] Enforce managed-workspace containment and repository identity before quarantine/rename.
- [ ] Add an explicit, tested quarantine restore workflow.

**Exit gate:** simulated crashes and corrupt state do not destroy user data or silently replay Git mutations.

## Phase 5 — GUI and product quality

- [x] Implement GitHub Desktop-inspired Tkinter navigation shell.
- [x] Keep the GUI on the shared runner/application services rather than separate Git mutation code.
- [x] Bound the UI event queue and keep long-running actions off the UI thread.
- [ ] Connect a full repository health dashboard to live scan and sync state.
- [ ] Add a dedicated Security Centre with findings, severity, incomplete-scan reasons and remediation.
- [ ] Confirm risky actions and show exact repository, branch and remote before execution.
- [ ] Add accessibility, keyboard navigation, high-DPI and clear empty/error states.
- [ ] Complete interactive GUI visual/runtime tests on supported desktop platforms.

**Exit gate:** UI state matches domain state and no UI-only shortcut bypasses policy.

## Phase 6 — CI, packaging and release

- [x] GitHub Actions compile and unittest matrix for Python 3.11–3.15 on Windows, Linux and macOS.
- [x] CodeQL Advanced and Gitleaks workflows.
- [ ] Complete all CI jobs for the current HEAD before treating that commit as verified.
- [ ] Add representative performance benchmarks to CI or release validation.
- [ ] Windows packaged build and installer/upgrade/uninstaller smoke tests.
- [ ] Linux/macOS GUI and scheduling support only after real platform tests.
- [ ] Reproducible versioned release artifacts and release notes.
- [ ] Align every README performance/platform claim to reproducible evidence.

**Exit gate:** all release criteria in `07-testing-verification.md` pass. The current branch is still development, not a production v1.0 release.

## Current highest-priority work

| Priority | Work | Why |
|---|---|---|
| P1 | Binary/Git LFS inspection | Text scanning does not inspect every object type |
| P1 | Regex execution isolation | Pattern heuristics are not a hard timeout |
| P1 | Schema versioning and crash recovery | State evolution and interrupted-run inference |
| P1 | Full GUI security/health views | Expose scan completeness and blocked reasons |
| P1 | Current-head CI completion | Do not claim verification while jobs are queued |
| P2 | Per-repository locks | Required before parallel mutation |
| P2 | Performance benchmarks | Quantify memory, CPU, I/O and scan time |
| P2 | Worktree/submodule/unusual-path coverage | Reduce Git edge-case risk |
| P3 | Packaging and cross-platform scheduling | Distribution after core safety |

## Release definition

A release is not "top rated" because it has a polished UI or many stars. It is release-ready only when:
- no known critical/high risk remains open;
- safety regression and local Git integration suites pass;
- no unvalidated push path exists;
- run/lock recovery is deterministic;
- scanner incompleteness blocks push;
- performance claims are measured and reproducible;
- installation, upgrade, uninstall and recovery are tested;
- supported operating systems are tested, not merely detected.
