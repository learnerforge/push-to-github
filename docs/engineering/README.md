# URGithub Engineering Contract

**Status:** active engineering contract; implementation evidence is tracked in IMPLEMENTATION-STATUS.md  
**Applies to:** the current Python desktop/CLI application and all future implementations  
**Authority:** this folder is the engineering decision record. Existing `docs/spec/` pages describe historical behaviour and must be reconciled with this contract before they are treated as authoritative.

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

The following safeguards are implemented:

- OS-managed advisory global locking on POSIX and Windows; no age-based lock stealing.
- Shutdown pushing is disabled. The trigger is a safe skip, configuration is migrated off, and the scheduler installer removes legacy shutdown tasks.
- Normal push revalidates full HEAD SHA, branch, sanitized origin, upstream SHA and clean worktree; it pushes an explicit full-SHA refspec and verifies the remote branch.
- GitHub remotes require confirmed push permission. Unknown permission fails closed.
- Outgoing commit history is scanned by commit and blob, including intermediate versions later deleted. History limits are 1,000 commits, 5,000 changed blobs and 64 MiB total.
- Working-tree content reads use strict per-file byte limits and a 64 MiB total repository content budget; candidate enumeration is capped at 20,000 paths.
- Common catastrophic regex patterns are rejected. Broad allowlist globs produce visible warnings.
- Git/GitHub subprocess output is streamed through concurrent pipe readers and capped to 4 MiB per stream in memory.
- Journal tail reads, GUI event queue and watcher snapshots have explicit bounds.
- Config/registry files are capped at 1 MiB / 8 MiB. Corrupt or oversized files are preserved, mutations are blocked, and valid writes use atomic replacement plus fsync.
- Run closure and lock release are guaranteed through cleanup; partial work is reported as partial.

Important remaining gaps:

- Dirty-worktree auto-commit and push-all-branches are blocked pending staged-index/per-branch validation.
- Binary files are not content-scanned; Git LFS pointers block push until LFS object inspection exists.
- The watcher is a bounded polling fallback, not a native filesystem event watcher.
- Regex safeguards are conservative heuristics, not a hard execution-time sandbox.
- Schema versioning, richer config/registry recovery UI, and broader worktree/submodule integration tests remain.
- The GUI shell has not completed visual/runtime testing and is not yet a complete security centre.
- The scheduler adapter is Windows-only; Linux/macOS scheduling is external.
- Installer, upgrade/uninstall, signed release and measured performance benchmarks remain outstanding.

See [implementation status](IMPLEMENTATION-STATUS.md). A documented target is not evidence of implementation; only the test evidence recorded there should be treated as verified.

## Required implementation order

1. Keep safety contracts and implementation status synchronized.
2. Complete remaining scanner and persistence hardening.
3. Add per-repository locks before any parallel execution.
4. Finish GUI runtime/visual verification and recovery UX.
5. Add installer, upgrade/uninstall and measured performance benchmarks.
6. Release only after all release gates pass.

## Document map

- [System architecture](01-system-architecture.md)
- [Runtime lifecycle and state machines](02-runtime-lifecycle.md)
- [Git mutation and push safety](03-git-safety-contract.md)
- [Security scanning contract](04-security-scanning-contract.md)
- [Persistence and recovery](05-state-storage-recovery.md)
- [Concurrency and performance](06-concurrency-performance.md)
- [Verification and test strategy](07-testing-verification.md)
- [Implementation plan and release gates](08-implementation-plan.md)
- [Current implementation status and CI evidence](IMPLEMENTATION-STATUS.md)

## Change control

Any change to a safety invariant requires:
- a written rationale and threat/failure analysis;
- tests that fail before the change and pass after it;
- review of every caller and trigger path;
- updated docs and migration notes where applicable;
- evidence from local tests or an explicit statement that a platform could not be tested.

A documentation statement is not proof that code implements it. Implementation status must be labelled **implemented**, **tested**, **partially tested**, or **planned**.
