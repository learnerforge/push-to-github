# URGithub Engineering Contract

**Status:** active engineering contract; implementation evidence is tracked in IMPLEMENTATION-STATUS.md  
**Applies to:** the current Python desktop/CLI application and all future implementations  
**Authority:** this folder is the current engineering decision record. The product/logic contract is the highest-level product authority. Existing `docs/spec/` pages are historical and must not override this contract.

## Purpose

URGithub discovers and scans local Git repositories, synchronizes eligible clean repositories, and pushes already-created commits to remotes. Dirty-worktree auto-commit is intentionally blocked. A logic error can publish private data, lose user work, or leave repositories in a misleading state. Safety and correctness therefore outrank convenience, automation, speed, and UI polish.

## Non-negotiable principles

1. **Fail closed.** If the application cannot establish that an operation is safe, it must not push.
2. **No stale authorization.** A scan result is a snapshot, not a permanent permission token. Re-check relevant state immediately before mutation.
3. **Never destroy user work.** No automatic reset, clean, force push, rebase, hard checkout, or deletion of repository data.
4. **Exact commit identity.** A push must identify the exact commit that passed validation. Never validate one state and later push a different state without revalidation.
5. **Explicit state transitions.** Every run and repository operation has a defined start, terminal outcome, and recoverable failure state.
6. **Bound resources.** File reads, subprocess output, history walks, worker queues, watcher state, and report generation must have documented limits.
7. **Truthful reporting.** A partial operation must never be presented as complete success.
8. **One engine.** GUI, CLI, scheduler, watcher, tray and shutdown entry points must delegate to the same domain services and policy gates.
9. **No secret values in logs.** Report only file/path, finding type, and safe metadata; never print matched credential text.
10. **Compatibility before refactoring.** Preserve current user configuration and on-disk data; migrations must be explicit, backed up, and reversible.

## Current implementation facts

The repository currently uses Python standard-library modules, Git CLI, GitHub CLI, JSON configuration/registry, JSONL journal, HTML reports, Tkinter GUI, Windows Task Scheduler and a polling watcher.

The following safeguards are implemented and tracked in [implementation status](IMPLEMENTATION-STATUS.md):

- OS-managed advisory global locking on POSIX and Windows; no age-based lock stealing.
- Shutdown pushing is disabled. The trigger is a safe skip, configuration is migrated off, and the scheduler installer removes legacy shutdown tasks.
- Scan evidence is bound to the canonical Git worktree root inside the managed workspace; discovery refuses to quarantine registry paths outside that workspace.
- Normal push revalidates full HEAD SHA, branch, sanitized origin, exact `origin/<branch>` upstream ref/SHA and clean worktree immediately before mutation; it pushes an explicit full-SHA refspec and reconciles the remote branch even after an ambiguous push response.
- GitHub remotes require confirmed push permission. Unknown permission fails closed.
- Outgoing commit history is scanned by commit and blob, including intermediate versions later deleted; history and blob budgets are enforced.
- Working-tree content reads use strict byte limits and a total repository content budget; candidate enumeration is capped.
- Git/GitHub subprocess output, journal tail reads, GUI event queue and watcher snapshots have explicit bounds.
- Corrupt/oversized config or registry files are preserved; valid writes use atomic replacement and fsync.
- Run closure and lock release are handled through cleanup; partial work is reported as partial.

Important remaining gaps:

- Dirty-worktree auto-commit and push-all-branches are blocked pending independent staged-index/per-branch validation.
- Outgoing binary/non-UTF-8 blobs, Git LFS pointers and uninspectable objects mark history incomplete and block push. Existing/baseline binary files are not text-scanned.
- Credentialed HTTPS clone/rename URLs are sanitized before they are passed to Git or stored in registry state.
- The watcher is a bounded polling fallback, not a native filesystem event watcher.
- Regex safeguards are conservative heuristics, not a hard execution-time sandbox.
- Schema versioning, richer config/registry recovery UI, and broader worktree/submodule integration tests remain.
- The GUI shell has not completed visual/runtime testing and is not yet a complete security centre.
- The scheduler adapter is Windows-only; Linux/macOS scheduling is external.
- Installer, upgrade/uninstall, signed release and measured performance benchmarks remain outstanding.

A documented target is not proof of implementation. Only evidence in [implementation status](IMPLEMENTATION-STATUS.md) and actual CI/test results should be treated as verified.

## Required implementation order

1. Reconcile documentation and preserve a single authoritative logic contract.
2. Map every invariant to current code and a regression test.
3. Close critical/high logic gaps; tests must fail before the fix and pass after.
4. Complete scanner, persistence and Git edge-case coverage.
5. Add per-repository locking before any parallel execution.
6. Finish GUI runtime/visual verification and recovery UX.
7. Add installer, upgrade/uninstall and measured performance benchmarks.
8. Release only after all gates pass.

## Document map

- [Product and logic contract](00-product-logic-contract.md)
- [System architecture](01-system-architecture.md)
- [Runtime lifecycle and state machines](02-runtime-lifecycle.md)
- [Git mutation and push safety](03-git-safety-contract.md)
- [Security scanning contract](04-security-scanning-contract.md)
- [Persistence and recovery](05-state-storage-recovery.md)
- [Concurrency and performance](06-concurrency-performance.md)
- [Verification and test strategy](07-testing-verification.md)
- [Implementation plan and release gates](08-implementation-plan.md)
- [Current implementation status and CI evidence](IMPLEMENTATION-STATUS.md)
- [Historical specification index](../spec/README.md)

## Change control

Any change to a safety invariant requires:
- a written rationale and threat/failure analysis;
- tests that fail before the change and pass after it;
- review of every caller and trigger path;
- updated docs and migration notes where applicable;
- evidence from local tests or an explicit statement that a platform could not be tested.

A documentation statement is not proof that code implements it. Implementation status must be labelled **implemented**, **tested**, **partially tested**, or **planned**.
