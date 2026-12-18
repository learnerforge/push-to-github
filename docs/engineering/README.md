# URGithub Engineering Contract

**Status:** design baseline for the reliability programme  
**Applies to:** the current Python desktop/CLI application and all future implementations  
**Authority:** this folder is the engineering decision record. Existing `docs/spec/` pages describe historical behaviour and must be reconciled with this contract before they are treated as authoritative.

## Purpose

URGithub manages local Git repositories and can create commits and push them to remotes. A logic error can publish private data, lose user work, or leave repositories in a misleading state. Safety and correctness therefore outrank convenience, automation, speed, and UI polish.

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

The current code is not yet compliant with every target rule. Confirmed high-risk gaps from source inspection include:

- `RunLock.acquire()` uses a check-then-write sequence and treats any lock older than 15 seconds as stale, without proving the owner process is dead.
- Shutdown `quick_push()` bypasses discovery, scanning, secret validation and exact-SHA authorization, then runs `git push origin HEAD`.
- Git subprocesses use `capture_output=True` without a universal output cap.
- Content scanning reads text characters, not a strict byte count.
- The file-history scan walks unbounded history/output.
- A failed environment check returns before closing the journal run record.
- The watcher rebuilds a full recursive snapshot on every polling cycle.

These are observed implementation gaps, not hypothetical design preferences. No code change is authorized by this document alone.

## Required implementation order

1. Review and approve this documentation baseline.
2. Add tests that reproduce the current defects and pin expected safe behaviour.
3. Implement critical safety fixes in isolation.
4. Implement bounded resource handling and reliable lifecycle/recovery.
5. Reconcile legacy specifications, README, setup guide and GUI claims.
6. Add integration and platform tests.
7. Package and release only after release gates pass.

## Document map

- [System architecture](01-system-architecture.md)
- [Runtime lifecycle and state machines](02-runtime-lifecycle.md)
- [Git mutation and push safety](03-git-safety-contract.md)
- [Security scanning contract](04-security-scanning-contract.md)
- [Persistence and recovery](05-state-storage-recovery.md)
- [Concurrency and performance](06-concurrency-performance.md)
- [Verification and test strategy](07-testing-verification.md)
- [Implementation plan and release gates](08-implementation-plan.md)

## Change control

Any change to a safety invariant requires:
- a written rationale and threat/failure analysis;
- tests that fail before the change and pass after it;
- review of every caller and trigger path;
- updated docs and migration notes where applicable;
- evidence from local tests or an explicit statement that a platform could not be tested.

A documentation statement is not proof that code implements it. Implementation status must be labelled **implemented**, **tested**, **partially tested**, or **planned**.
