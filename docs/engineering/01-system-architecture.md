# System Architecture and Module Contracts

## 1. Product boundary

URGithub is a local-first repository management application. It orchestrates Git and GitHub CLI operations on the user's machine. It does not own repository contents, remote credentials, or GitHub account state. Git remains the source of truth for repository objects; GitHub remains the source of truth for remote repository state; URGithub stores orchestration metadata only.

The application must not silently modify user source files. Its permitted repository mutations are limited to explicitly configured Git operations, currently fetch, fast-forward merge, stage, commit, and push. Destructive Git commands are prohibited.

## 2. Layered architecture

```
Entry points
  CLI | Tkinter GUI | tray | scheduler | watcher | OS event
                    |
             Trigger adapter
                    |
           Application runner
       registration / lock / journal
                    |
        Discovery and registry service
                    |
             Scan service
                    |
          Policy validation gate
                    |
            Sync application
          fetch / ff-only / commit / push
                    |
      Journal + report + notifications
                    |
        filesystem / Git / GitHub CLI
```

### Dependency direction

- UI and trigger adapters may call application services.
- Application services may call domain services and infrastructure adapters.
- Domain policy must not import Tkinter, scheduler APIs, or UI modules.
- Git and GitHub CLI invocation must be centralized through `gitops.py` or a future adapter with the same contract.
- Report rendering consumes immutable result data; it must not perform Git mutations.
- Notifications are best-effort side effects and cannot change a successful Git operation into a failed one.

## 3. Current module responsibilities

| Module | Current responsibility | Contract to preserve |
|---|---|---|
| `urgithub.py` | top-level launcher | no business logic |
| `cli.py` | argument parsing and command routing | all commands use shared services |
| `config.py` | defaults, load/save, registration | validate schema and preserve unknown compatible keys |
| `paths.py` | canonical paths and directory creation | no scattered path construction |
| `envcheck.py` | Git/GH/environment checks | distinguish unavailable from unauthorized |
| `wizard.py` | registration UI/console | UI only; calls registration service |
| `discovery.py` | local discovery, GitHub reconcile, clone/quarantine | never delete user data |
| `registry.py` | repository metadata persistence | atomic writes and schema validation |
| `scan.py` | repository snapshot and policy inputs | bounded, read-only inspection |
| `sync.py` | Git mutation | accepts only validated operation plans |
| `runner.py` | orchestration, lifecycle, outcome | one lifecycle for all triggers |
| `lock.py` | process-level mutual exclusion | atomic acquisition and owner-safe release |
| `journal.py` | append-only run events | every opened run reaches a terminal record |
| `report.py` | HTML report generation | render data only; atomic output |
| `scheduler.py` | OS scheduling integration | platform adapter; never core policy |
| `watch.py` | filesystem change trigger | bounded, debounced, no duplicate runs |
| `gui.py` | Tkinter presentation | never executes Git on UI thread |
| `tray.py` | tray integration | delegates to runner |

## 4. Core data contracts

### ScanResult

A scan result is an immutable-in-practice snapshot of one repository at a point in time. It should include:
- canonical repository path and stable repo identifier;
- HEAD full object ID (not only seven-character display prefix);
- current branch or detached-HEAD marker;
- origin remote identity (sanitized URL; no embedded credentials);
- working tree and index state;
- upstream identity and ahead/behind counts;
- remote reachability and authorization observations, each with timestamp and error category;
- secret and size findings, including whether scanning was complete or truncated;
- scan start/end time and scanner version.

A scan result must not contain secret contents or access tokens. Display-shortened SHA values may be derived only for UI.

### OperationPlan

Before any mutation, construct an explicit plan containing:
- repository path and canonical identity;
- expected current HEAD full SHA;
- expected index/worktree state fingerprint;
- validated target branch and remote;
- intended operation sequence;
- policy decision and validation evidence;
- expiration/creation timestamp.

The plan is valid only while its preconditions still match. If HEAD, branch, index, worktree, upstream, remote URL, or relevant policy inputs change, discard the plan and rescan.

### SyncResult

Every attempted repository operation returns a structured terminal result:
`pushed`, `clean`, `committed`, `skipped`, `blocked`, or `failed`.
It includes phase, before/after full SHA, exact pushed ref/SHA when known, reason code, safe user-facing explanation, and whether local changes were made.

## 5. Infrastructure boundaries

### Git adapter
- Pass argument arrays; never build shell command strings.
- Set non-interactive Git environment.
- Use explicit working directory and timeout.
- Distinguish timeout, executable missing, non-zero exit, and malformed output.
- Provide bounded stdout/stderr capture with truncation metadata.
- Do not hide errors by converting every failure to an empty successful value.

### GitHub CLI adapter
- Treat API errors, 404, permission false, authentication failure, and network failure as distinct outcomes.
- A failed permission lookup is **unknown**, never equivalent to push permission.
- GitHub account listing failure must not be interpreted as an empty account or proof that remote repositories were deleted.

### Filesystem adapter
- Use atomic replace for state files.
- Use exclusive creation for locks.
- Normalize paths and reject paths escaping managed roots when moving/quarantining.
- Handle symlinks and Windows junctions deliberately; do not follow them outside configured roots by default.

## 6. UI contract

The GUI is a client of application services:
- no direct Git subprocess logic in widgets;
- background work uses a bounded executor/queue;
- UI updates occur on the Tk main thread;
- cancellation is cooperative and cannot interrupt a Git mutation in an unsafe half-state;
- all actions expose progress, terminal status and actionable errors;
- dangerous operations require explicit confirmation and show exact repository/ref scope.

## 7. Compatibility

Do not rename or remove existing JSON keys, folders, CLI flags, trigger names, or report fields without a versioned migration. New fields must have safe defaults. Unknown config keys should be retained unless validation explicitly rejects them with a clear message.
