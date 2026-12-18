# Runtime Lifecycle, Triggers and State Machines

## 1. One execution path

All entry points must call one application-level function. Entry points may supply trigger metadata and interaction mode, but must not implement separate sync logic.

Triggers currently include startup, shutdown, scheduled, file_change, manual, manual_scan and manual_sync. Windows Task Scheduler is the only implemented scheduler adapter in the inspected code. Linux/macOS scheduling and event_hook are roadmap items, not current capabilities.

## 2. Run lifecycle

Target lifecycle:

1. Load and validate configuration.
2. Verify registration and required paths.
3. Acquire global run lock atomically.
4. Open a journal run record.
5. Run environment preflight appropriate to the trigger.
6. Discover/reconcile repositories when the trigger policy requires it.
7. Scan each eligible repository.
8. Build and validate an operation plan for each repository.
9. Execute only approved plans.
10. Persist registry updates.
11. Generate the report from collected data.
12. Emit best-effort notifications.
13. Close the journal run with a terminal outcome.
14. Release the lock in a guaranteed cleanup path.

The exact ordering of lock acquisition and journal open may be changed only with an explicit crash-consistency rationale. The implementation must never leak a lock or leave a run permanently marked as running after an ordinary exception or early return.

## 3. Run state machine

```
NEW -> CONFIG_LOADED -> REGISTERED -> LOCKED -> PREFLIGHT_OK
   -> DISCOVERED -> SCANNED -> VALIDATED -> EXECUTING
   -> PERSISTED -> REPORTED -> CLOSED

Any state -> ABORTED -> CLOSED
Lock contention -> SKIPPED (no lock ownership)
```

- A run may skip discovery only when the trigger explicitly requires a restricted mode and the restriction is safe.
- A run may skip scanning only if it performs no repository mutation.
- A shutdown deadline is not a reason to bypass security validation. If there is insufficient time for a bounded safe check, skip the push and report it.
- Report failure must not erase or mislabel the underlying Git operation result.
- Journal-close and lock-release are cleanup responsibilities and must execute in `finally`/context-manager paths.

## 4. Repository state machine

```
UNREGISTERED -> DISCOVERED -> ACTIVE
ACTIVE -> SCANNED -> VALIDATED -> SYNCING
SYNCING -> CLEAN | PUSHED | SKIPPED | BLOCKED | FAILED
ACTIVE -> MISSING (local absence)
ACTIVE -> PENDING_DELETE (remote deletion suspected)
PENDING_DELETE -> ACTIVE (remote confirmed present)
PENDING_DELETE -> QUARANTINED (all confirmation policy gates pass)
QUARANTINED -> ACTIVE only by explicit restore
```

Actual registry strings include additional legacy values. A migration must map legacy values explicitly and preserve unknown values for manual recovery rather than silently deleting entries.

## 5. Trigger policy

| Trigger | Discovery | Scan | Mutation | Report |
|---|---:|---:|---:|---:|
| manual_scan | yes | yes | no | yes |
| manual_sync | yes | yes | validated plan only | yes |
| startup | yes | yes | validated plan only | yes |
| scheduled | yes | yes | validated plan only | yes |
| file_change | yes | yes | validated plan only | yes |
| shutdown | bounded/optional | required before push | exact validated commit only; otherwise skip | best effort within deadline |
| manual | same as configured manual policy | yes | validated plan only | yes |

A shutdown-specific deadline may reduce work, but it cannot weaken the safety gate. The old quick-push path is unsafe because it pushes without scan/validation; it must be disabled until replaced with a deadline-aware validated flow.

## 6. Per-repository execution

A failure in one repository must not prevent other independent repositories from being processed, unless the failure indicates a global trust failure (e.g. Git executable unavailable, config corruption, lock ownership lost). Each repo gets its own result and phase journal events.

Before any mutation, re-check:
- repository directory and Git worktree identity;
- current branch and full HEAD SHA;
- origin URL and upstream;
- index/worktree state;
- current validation result and scan completeness;
- policy values relevant to the plan.

If a precondition differs, mark the plan stale, rescan, and do not proceed using old authorization.

## 7. Outcome aggregation

Recommended precedence:
- `failed`: one or more execution/infrastructure failures;
- `partial`: at least one blocked repo, policy skip, or incomplete scan, with other work possibly successful;
- `ok`: at least one successful mutation and no failure/block/skip;
- `clean`: all eligible repos are already synchronized and no operation was blocked or skipped;
- `aborted`: global preflight/config/lock/lifecycle failure.

Do not classify a report-generation failure as a Git push failure. Preserve both dimensions in run metadata.

## 8. Cancellation and shutdown

Cancellation is cooperative:
- stop scheduling new repositories;
- allow the current Git process to finish or terminate it using documented timeout semantics;
- never kill between a local commit and its journal/registry persistence without recording recoverable state;
- never start another push after cancellation/deadline;
- if a shutdown run cannot complete safe preflight within budget, report `skipped: insufficient shutdown budget`.

## 9. Current implementation discrepancies to resolve

- Current runner opens the journal run only after acquiring lock, which is acceptable, but environment-check failure returns before `close_run()`.
- Shutdown quick-push is disabled; the manual trigger records a safe skip and runs no Git command.
- The global lock uses OS-managed advisory locking; no age-based stale-lock stealing remains.
- Remaining lifecycle gaps are watcher event efficiency, GUI runtime verification and richer recovery UX.
- Current run report is generated inside pipeline, but exceptions outside the reporter block can still leave lifecycle records incomplete.
