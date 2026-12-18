# Implementation Plan and Release Gates

## Strategy

Deliver correctness in small reviewable commits. Do not combine broad refactoring with safety fixes. Keep the current Tkinter frontend and standard-library runtime while core logic is stabilized.

## Phase 0 — Documentation baseline

- [x] Inspect current repository tree and core execution modules.
- [x] Record confirmed implementation risks and design contracts.
- [ ] Reconcile older `docs/spec/` statements with this contract.
- [ ] Review the full call graph before modifying any core method.

**Exit gate:** all critical state transitions and mutation paths are documented.

## Phase 1 — Safety regression tests

- [ ] Establish test framework and temporary local Git fixture.
- [ ] Add failing lock race/live-lock tests.
- [ ] Add failing shutdown unvalidated-push test.
- [ ] Add stale scan / changed HEAD / changed origin tests.
- [ ] Add journal close-on-preflight-failure test.
- [ ] Add scanner byte-cap and truncation tests.
- [ ] Add Git subprocess output/time limit tests.

**Exit gate:** every critical defect has a reproducible regression test.

## Phase 2 — Critical safety fixes

Recommended order:
1. Disable unsafe shutdown quick push immediately; replace with safe skip until a validated shutdown flow exists.
2. Replace check-then-write lock with atomic owner-aware lock.
3. Ensure every opened run closes exactly once and lock always releases.
4. Introduce validated operation plan and stale-plan rejection.
5. Revalidate HEAD, branch, remote, index/worktree and scan completeness before mutation.
6. Restrict push to explicit validated ref/SHA.
7. Review auto-commit staging to ensure only scanned/approved files are staged.
8. Add per-repository locking before any parallelism.

**Exit gate:** tests prove no push occurs after validation becomes stale or when state is unknown.

## Phase 3 — Scanner and resource bounds

- [ ] Strict binary byte-limited scanning with truncation state.
- [ ] Candidate and total-byte budgets.
- [ ] Safer regex compilation/execution strategy.
- [ ] Bounded Git output and NUL-safe filename handling.
- [ ] Bounded file history walk.
- [ ] Bounded journal reader and GUI worker queue.
- [ ] Replace or bound recursive polling watcher.

**Exit gate:** benchmark corpus demonstrates bounded memory/output and acceptable scan time without hiding incomplete scans.

## Phase 4 — Persistence and recovery

- [ ] Config schema version and validation.
- [ ] Preserve corrupt config/registry files for recovery.
- [ ] Atomic durable state writes.
- [ ] Journal schema version and interrupted-run detection.
- [ ] Recovery UI/CLI diagnostics.
- [ ] Safe quarantine path containment and reversible restore.

**Exit gate:** simulated crashes at every phase do not destroy metadata or silently replay mutations.

## Phase 5 — GUI and product quality

- [ ] Connect dashboard to real repository state without blocking UI.
- [ ] Show scan completeness, findings, stale plans, blocked reasons and operation history.
- [ ] Confirm all risky actions and show exact target branch/remote.
- [ ] Ensure GUI and CLI use identical application services.
- [ ] Add accessibility, keyboard navigation and clear empty/error states.

**Exit gate:** UI state matches domain state; no UI-only shortcut bypasses policy.

## Phase 6 — CI, packaging and release

- [ ] Automated CI on supported platforms.
- [ ] Windows packaged build and installer/uninstaller tests.
- [ ] Linux/macOS support only after real platform tests.
- [ ] Reproducible versioned release and changelog.
- [ ] README, screenshots, troubleshooting and privacy/security docs aligned to tested behaviour.

**Exit gate:** all release criteria in `07-testing-verification.md` pass.

## Priority order

| Priority | Work | Reason |
|---|---|---|
| P0 | shutdown push bypass | can publish unvalidated content |
| P0 | lock race/stale takeover | concurrent mutation and corrupted run state |
| P0 | lifecycle closure | incomplete journal/recovery state |
| P1 | exact-SHA operation plans | prevent stale validation |
| P1 | scanner strict byte cap/completeness | avoid false-safe scan |
| P1 | bounded subprocess output/history | memory and denial-of-service risk |
| P1 | auto-commit staging policy | prevent accidental file publication |
| P2 | watcher/GUI bounded queues | reliability and responsiveness |
| P2 | config/registry recovery | preserve user state |
| P3 | cross-platform scheduler and packaging | product reach after core safety |

## Release definition

A release is not "top rated" because it has a polished UI or a high star count. It is release-ready when:
- no known critical/high risk remains open;
- safety regression and local Git integration suites pass;
- no unvalidated push path exists;
- run/lock recovery is deterministic;
- scanner incompleteness blocks push;
- performance claims are measured and reproducible;
- installation, upgrade, uninstall and recovery are documented;
- supported operating systems are tested, not merely detected.
