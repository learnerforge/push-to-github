# URGithub Product and Logic Contract

**Status:** authoritative product/logic specification  
**Version:** 1.0-draft  
**Date:** 18 December 2026  
**Implementation rule:** documentation-first; code changes must follow this contract and its linked engineering contracts.

## 1. Product definition

URGithub is a local-first, lightweight desktop and CLI workspace for discovering, inspecting, protecting, and synchronizing multiple Git repositories. It orchestrates Git and GitHub CLI; it does not replace Git, own source files, or become a remote hosting service.

**Primary promise:** make repository automation predictable and safe. A skipped push with a clear reason is preferable to an unsafe successful push.

**Primary user:** an individual developer managing multiple local GitHub repositories. The first reliability release remains sequential and Windows-first for scheduling; the core is tested across Windows, Linux, and macOS by CI.

## 2. Product scope

### Included
- First-run setup, registration and environment diagnostics.
- Local repository discovery and registry management.
- Read-only repository inspection and secret/size scanning.
- Safe synchronization of eligible, already-created commits.
- Exact-SHA push authorization and remote verification.
- Run history, bounded logs, HTML reports and recovery diagnostics.
- Lightweight Tkinter/ttk desktop UI backed by the same application services as CLI.
- Windows Task Scheduler adapter; external scheduling on other platforms until native adapters are implemented and tested.

### Explicitly unavailable until separately designed and tested
- Automatic commit of dirty working trees or staged index content.
- Push-all-branches.
- Shutdown-time quick push.
- Automatic rebase, force push, reset, clean, destructive checkout or branch deletion.
- Treating binary or Git LFS content as scanned text. LFS pointers/uninspectable objects must block an automated push.
- Parallel repository mutation before per-repository locking exists.
- Claiming a repository is "secret-free". Scanner output may only say "no configured-pattern findings detected in the scanned scope".

## 3. Authority and source of truth

- Git objects, refs, index and worktree are authoritative for local repository state.
- The remote provider is authoritative for remote refs and provider permissions.
- URGithub configuration and registry are orchestration metadata, not substitutes for Git state.
- A scan result is a time-bounded observation, never a permanent permission token.
- GUI, CLI, scheduler, watcher and tray are adapters. They must call the same application runner and policy gates.
- `docs/engineering/` is the current contract. `docs/spec/` is historical design material and is not executable authority.

## 4. Non-negotiable invariants

1. **Fail closed:** unknown, stale, incomplete, malformed or contradictory state blocks mutation.
2. **No user-data destruction:** automated paths never discard, overwrite or delete user work.
3. **Exact identity:** validate and push the same full commit SHA to an explicit destination ref.
4. **Revalidate immediately before mutation:** repository path, worktree, index, branch, HEAD, remote, upstream and policy must still match.
5. **No unsafe shortcut:** every trigger, including shutdown, goes through the same safety policy; shutdown currently skips.
6. **One owner:** only one global run at a time; add per-repository locks before any parallelism.
7. **Terminal outcomes:** every opened run and repository operation reaches an explicit terminal state, including exceptions and preflight failures.
8. **Bounded resources:** all file reads, history walks, process output, queues, watcher state, reports and worker counts have hard caps.
9. **Secret minimization:** never persist matched secret values, tokens, credential-bearing remote URLs or sensitive subprocess arguments.
10. **Truthful UI/reporting:** partial, blocked, skipped, failed and incomplete are distinct; no false green status.
11. **Compatibility:** preserve existing user data and config keys; migrations are versioned, idempotent, backed up and recoverable.
12. **Test before enablement:** a guarded feature stays disabled until its complete state machine and negative cases are tested.

## 5. Runtime lifecycle

Target run flow:

```
ENTRY
  -> load config and validate schema
  -> registration gate
  -> resolve base paths and verify required directories
  -> acquire OS-managed global lock
  -> open journal run
  -> environment preflight (trigger-aware)
  -> discover/reconcile repositories (when policy requires)
  -> for each repo, sequentially:
       identify canonical worktree
       inspect Git state
       scan with explicit completeness metadata
       build immutable operation plan
       validate policy and plan freshness
       acquire repo lock (before future parallelism)
       re-check all preconditions
       fetch / fast-forward-only integration if eligible
       revalidate exact target commit and scan coverage
       push explicit full-SHA refspec
       query remote ref and verify exact SHA
       persist registry and repo result
  -> render report from immutable results
  -> best-effort notification
  -> close journal with terminal outcome
  -> release locks in guaranteed cleanup
EXIT
```

A report/notification failure must not rewrite a successful Git result as a Git failure. Conversely, a push failure must never be hidden by a successful report write.

## 6. State machines

### Run state
`NEW -> CONFIG_VALIDATED -> REGISTERED -> LOCKED -> PREFLIGHT_OK -> DISCOVERED -> PROCESSING -> PERSISTED -> REPORTED -> CLOSED`

Any post-lock state may transition to `ABORTED -> CLOSED`. Lock contention yields `SKIPPED` without pretending the run owned the lock. Every state must be journalable. The exact set of intermediate phases may evolve, but every opened run must have one terminal run-end event.

### Repository state
`UNSEEN -> DISCOVERED -> INSPECTED -> SCANNED -> VALIDATED -> SYNCING -> CLEAN|PUSHED|BLOCKED|SKIPPED|FAILED`

A missing local path, invalid Git worktree, quarantined repo, remote-unreachable state, incomplete scan, stale plan or permission-unknown state must not enter PUSHING. Remote deletion suspicion is not proof of deletion. Network/auth/API failures must never trigger quarantine.

### Operation-plan state
`CREATED -> VALIDATED -> RECHECKED -> EXECUTING -> VERIFIED`

Any changed precondition transitions to `STALE`; any policy failure transitions to `REJECTED`. A stale/rejected plan cannot be reused. Plans are bound to repository identity, branch, HEAD SHA, origin identity, upstream state, worktree/index fingerprint, scanner/policy version and creation time.

## 7. Push authorization predicate

A push is permitted only when every predicate is true:

- canonical worktree root matches the registered path and is contained inside the managed workspace;
- repository is a valid worktree and not quarantined;
- intended remote is explicit, sanitized and unchanged;
- branch is a valid named branch (not detached HEAD), and its tracking ref is exactly `origin/<current-branch>`;
- current full HEAD SHA equals the validated SHA;
- index and worktree are in the exact state accepted by the policy;
- scan is complete for all content that could enter the pushed commit;
- no secret or hard-size policy finding blocks the commit;
- outgoing commit history, including intermediate blobs, is within scan budgets and fully inspected;
- upstream and remote state are understood; divergence is blocked;
- provider permission is positively confirmed where the provider supports it; unknown is not allowed;
- no other URGithub run owns the relevant lock;
- explicit refspec source is the approved full SHA and destination is the approved branch;
- immediately after push, the remote ref is queried and equals the exact approved SHA, including reconciliation after a non-zero/timeout push response.

If any condition cannot be established, do not push. Do not downgrade unknown to allowed.

## 8. Synchronization algorithm

1. Read-only inspect the repo and capture a complete snapshot.
2. Reject dirty index/worktree under the current release policy. Dirty auto-commit remains disabled.
3. Verify branch, remote, upstream and provider permission.
4. Fetch remote state.
5. Recompute upstream and divergence after fetch.
6. If remote is ahead and local can fast-forward without local changes, use fast-forward-only integration. If diverged, stop; never rebase or force.
7. Because fetch/merge may change HEAD, rescan/revalidate the exact resulting commit before push.
8. Push the exact full SHA to the explicit branch ref.
9. Query remote ref and compare to the pushed SHA.
10. Only then report `PUSHED` and update last-successful-sync metadata.

The algorithm is sequential. Do not run two mutation plans against the same worktree.

## 9. Scanner contract

Every scan result includes:
- canonical repo identity, full HEAD SHA and branch;
- scan start/end and scanner/policy version;
- candidate/scanned/skipped/truncated counts;
- bytes read and budget consumed;
- filename and content findings without secret values;
- outgoing history coverage;
- explicit `complete` boolean and reason codes.

Current conservative caps are defined in [concurrency/performance](06-concurrency-performance.md) and implementation status. A budget hit, unreadable path, malformed rule, unstable file, uninspectable blob, unsupported LFS object or incomplete history makes the scan incomplete and blocks push.

The 1 MiB goal is a strict per-file byte buffer, not total process RAM. Binary detection must use a bounded sample. Binary/LFS coverage is a known limitation, not a clean scan.

## 10. Error and recovery semantics

| Condition | Required result | Mutation allowed? |
|---|---|---:|
| Config missing/unregistered | setup-required | No |
| Config/registry corrupt or oversized | preserve source; read-only diagnostics | No |
| Git/GH missing or auth unavailable | preflight failure | No |
| Lock held by another process | skipped: run already active | No |
| Invalid worktree / path identity mismatch | blocked | No |
| Dirty index/worktree | skipped/blocked with exact reason | No |
| Secret finding | blocked | No |
| Scan truncated/incomplete | blocked | No |
| Permission false or unknown | blocked | No |
| Remote unreachable | failed/blocked; preserve state | No |
| Diverged histories | blocked; ask user to resolve | No |
| HEAD/branch/remote changes after scan | stale plan; rescan | No until revalidated |
| Fetch fast-forward failure | blocked; preserve worktree | No push |
| Push command timeout/nonzero | failed; inspect remote before retry | Do not assume failure or success |
| Push succeeded but remote verification unavailable | outcome uncertain; reconcile remote before retry | No duplicate blind retry |
| Report/notification failure | Git outcome retained; report subsystem failure recorded | Does not change Git state |
| Process crash | recover from journal + Git source of truth; never replay a push blindly | No automatic replay |

An interrupted push is an **uncertain outcome**, not an automatic retry. On restart, inspect the remote ref and compare it with the intended SHA before any further action.

## 11. Persistence contract

- Configuration and registry are schema-versioned JSON with strict validation and bounded file sizes.
- Writes use unique temporary files, flush/fsync, atomic replace and parent-directory fsync where supported.
- Corrupt/oversized files are preserved and copied to a bounded recovery backup where safe; they are never replaced with empty defaults.
- Journal is append-only JSONL with bounded records and a terminal run event.
- Reports are generated from collected immutable results; HTML-escape all untrusted names, paths and Git output.
- Recovery must not infer that a missing/corrupt registry means no repositories exist.
- Migrations are idempotent, tested against old fixtures, and preserve unknown compatible keys.

## 12. Concurrency and performance

- First reliable release processes repositories sequentially.
- Global OS-managed lock prevents overlapping application runs.
- Add per-repository OS-managed lock before any future parallel repository processing.
- No age-based lock stealing.
- Bound every queue and subprocess output stream; apply backpressure or fail closed.
- Incomplete watcher snapshots do not trigger synchronization.
- UI work is single-flight/bounded and all Tk mutations happen on the Tk main thread.
- Performance budgets are ceilings to verify, not claims about measured speed.

## 13. UI behaviour contract

The GUI is a presentation client, not an alternate engine:
- Dashboard: overall state, last run, clear Scan and Sync actions.
- Repositories: status, branch, worktree, ahead/behind, last scan/sync, reason.
- Security Centre: findings, scan completeness, skipped/truncated coverage, allowlist warnings.
- Activity: bounded event history and report access.
- Automation: explicit OS capability and next-run state.
- Settings: validated forms; advanced raw config is guarded.
- Every operation shows progress and a terminal result.
- Buttons disable while a single-flight action is active.
- UI actions call the same services and policy gates as CLI.
- Never show a green security state for incomplete coverage.

## 14. Verification matrix

### Unit tests
- state transitions and outcome aggregation;
- permission true/false/unknown;
- exact-SHA plan freshness;
- branch/remote/upstream/worktree/index mutation between scan and push;
- scan truncation, unreadable file, UTF-8 byte boundary, binary, LFS and history budget;
- lock contention, owner release and process death;
- journal terminal events for every early return and exception;
- atomic persistence, corrupt file recovery and migration idempotency;
- queue/worker bounds, cancellation and report escaping.

### Integration tests
Use temporary local repositories and bare remotes only:
- clean repo;
- local ahead push;
- remote ahead fast-forward;
- divergence;
- secret in current tree;
- secret in an intermediate outgoing commit later deleted;
- dirty index and dirty worktree;
- changed HEAD/branch/origin/upstream between scan and mutation;
- push timeout with remote outcome reconciliation;
- multiple repos with one blocked;
- simultaneous triggers;
- worktree, submodule, symlink and unusual filenames;
- crash at each lifecycle phase.

### GUI tests
- launch on interactive Windows/Linux/macOS desktop where supported;
- every page, empty/error/loading state;
- high-DPI scaling, keyboard-only navigation, readable contrast;
- UI stays responsive during scans;
- no Tk calls from worker threads;
- bounded worker/event queue and graceful close.

### Release tests
- clean-clone install;
- setup/upgrade/rollback/uninstall;
- no data deletion on uninstall;
- Windows scheduler install/uninstall in disposable VM;
- representative large-repository RSS/CPU/I/O benchmark;
- signed/reproducible artifacts and release notes.

## 15. Release gates

Do not call a release production-ready until:
- no open critical/high security or data-integrity defect remains;
- all push paths are covered by positive and negative tests;
- incomplete scans and unknown permissions demonstrably block push;
- exact SHA is verified at the remote;
- run and lock recovery are deterministic;
- corrupt state is preserved and recoverable;
- every advertised platform and scheduler capability is tested;
- performance is measured on representative repositories;
- installer, upgrade, rollback and uninstall pass;
- README, setup, security, privacy and support claims match actual behaviour.

## 16. Implementation order

1. Documentation baseline and contradiction audit.
2. Re-read current code and tests; map every invariant to implementation and test.
3. Close critical/high logic gaps with regression tests first.
4. Complete scanner/persistence/worktree edge cases.
5. Add per-repository locks before any parallelism.
6. Finish GUI health/security centre using existing services only.
7. Verify GUI on real desktop sessions.
8. Benchmark and package only after core safety gates pass.

A feature is not complete because it compiles. It is complete when its state transitions, negative paths, recovery and tests satisfy this contract.
