# URGithub Engineering Audit — 18 December 2026

**Repository:** [learnerforge/push-to-github](https://github.com/learnerforge/push-to-github)  
**Branch inspected:** `main`  
**Scope:** source-level bug review, issue/PR review, memory profile, reliability/security gates, and lightweight GUI direction.  
**Audit type:** static source inspection of the GitHub default branch. This is not a claim that the application has passed runtime tests.

---

## 1. Executive assessment

URGithub has a coherent product concept: local-first Git automation, a single sync pipeline, secret checks, fast-forward-only pulls, an append-only journal, and HTML reporting. The standard-library-only approach is a good foundation for a low-dependency desktop utility.

**It is not yet possible to certify the current branch as production-safe.** The highest-risk problems are concurrency control, shutdown push safety, unbounded history/file-system work, and the absence of a committed repeatable test/CI gate.

### Current repository signals observed

| Check | Result at audit time |
|---|---|
| Default branch | `main` |
| Public repository | Yes |
| GitHub open issues returned by repository-scoped search | 0 |
| GitHub pull requests returned by repository-scoped search | 0 |
| `tests/run_tests.py` | Not found |
| `.github/workflows/ci.yml` | Not found |
| Runtime test execution | Not performed in this source-only audit |
| Release/production certification | Not established |

The zero issue/PR count means there is no visible GitHub issue queue to reconcile against; it does **not** mean the code is bug-free. The existing `docs/ISSUE-BACKLOG.md` contains proposed work and two items explicitly marked “verify first”.

---

## 2. Findings — fix in priority order

Severity describes potential impact, not a claim that a failure has already occurred in production.

### P0 — Run lock is not safe under concurrency

**File:** `urgithub_core/lock.py`

The lock currently checks whether the lock file exists and then writes the PID. That check-then-write sequence is not atomic: two processes can both observe a missing file and both believe they acquired the lock.

The stale timeout is 15 seconds, but a legitimate repository scan, network fetch, clone, or push can run longer than 15 seconds. A second process can therefore replace a live process's lock while the first run is still operating. This conflicts with the documented claim that the global lock serializes runs.

**Required correction**
- Acquire with an atomic exclusive create (`os.open(..., O_CREAT | O_EXCL)`) or an equivalent cross-platform lock primitive.
- Store PID, creation time, and process identity where available.
- Treat age alone as insufficient evidence that a lock is stale; verify process liveness before stealing it.
- Use a heartbeat/lease only if it is updated safely and does not permit two owners.
- Release only when the lock ownership token still matches.

**Acceptance tests**
- Start two processes at the same time: exactly one acquires the lock.
- Keep a process alive for more than 15 seconds: a second process must not steal its lock.
- Kill the owner: a later process can recover the abandoned lock safely.
- A process must never delete another process's lock.

### P0 — Shutdown quick-push bypasses the safety scan

**Files:** `urgithub_core/runner.py`, `urgithub_core/sync.py`

The shutdown path intentionally skips discovery and scanning, then pushes each active registry entry using `git push origin HEAD`. This is fast, but it also means the shutdown path does not re-run the secret, oversize, divergence, and reachability validation gates.

A secret accidentally committed after the last normal scan can therefore be included in the shutdown push. The README's “nothing unsafe gets pushed” wording is stronger than this exception supports.

**Required correction**
- Choose and document an explicit shutdown policy: safest is **push only a commit SHA that was already validated during a recent successful scan**.
- Persist the validated local HEAD SHA and validation timestamp in the registry/journal.
- At shutdown, compare current HEAD with that validated SHA. If it differs, skip and report; do not silently push it.
- Alternatively, perform a bounded emergency validation of the commits/files to be pushed, with a strict total time budget.
- Keep the shutdown deadline hard, but make “not pushed because validation could not complete” a valid safe outcome.

**Acceptance tests**
- A validated unchanged HEAD can be quick-pushed.
- A new unvalidated commit is skipped.
- A commit containing a configured secret is never quick-pushed.
- Diverged history is never force-pushed.
- Every skipped/failed quick-push has a clear journal and report reason.

### P1 — Per-file commit history walk is unbounded

**File:** `urgithub_core/scan.py`, method `_file_commits`

The scanner runs a full `git log --name-only` over the repository's entire history and captures the complete output in memory. The 60-second subprocess timeout limits elapsed time, but it does not limit the amount of output or peak memory. Large repositories can produce very large output and delay every scan.

**Required correction**
- Add a configurable history budget: maximum commits, maximum output bytes, and/or maximum wall-clock time.
- Prefer a bounded newest-first walk (for example, `--max-count`) and stop once every tracked path has a timestamp or the budget is reached.
- Mark unresolved paths as `history not scanned` rather than implying they are uncommitted.
- Do not capture unlimited history output.

**Acceptance tests**
- Synthetic repository with a long history stays within the configured budget.
- Recent file timestamps remain correct.
- Older unresolved files are labelled as unknown/truncated, not falsely as uncommitted.
- Normal small repositories retain current report behavior.

### P1 — File watcher builds a complete in-memory snapshot repeatedly

**File:** `urgithub_core/watch.py`, `_snapshot`

Every polling interval, the watcher recursively walks the workspace and stores a dictionary entry for every visible file. This costs memory proportional to the number of files and performs a full tree traversal every interval. Large workspaces can consume substantial memory and disk I/O even when nothing changes.

**Required correction**
- Prefer OS-native notifications behind an optional adapter, with a low-memory polling fallback.
- If polling remains the default, make interval configurable and support ignored directory patterns, depth/file limits, and early cancellation.
- Consider per-repository snapshots and a bounded metadata cache instead of one giant workspace dictionary.
- Do not repeatedly rescan immutable paths when a reliable change signal is available.

**Acceptance tests**
- Large synthetic tree has a measured memory ceiling and bounded scan duration.
- Changes to nested files are detected.
- Changes under ignored directories do not trigger runs.
- Permission errors, disappearing files, and symlinks do not crash the watcher.

### P1 — Scanner's “1 MB” setting is a character limit, not a byte limit

**File:** `urgithub_core/scan.py`, `_content_findings`

The default `max_scan_bytes` is 1,048,576, but the file is opened in text mode and `read(max_bytes)` limits decoded characters. For multi-byte UTF-8 content, the number of bytes read can exceed the configured value. In addition, the scanner retains the decoded text and runs each regular expression against it.

**Required correction**
- Enforce the limit in binary mode using bytes actually read.
- Decode only the bounded byte buffer.
- Define whether a truncated file is reported as scanned/truncated.
- Keep the binary-file check bounded and avoid duplicate file reads where practical.
- Bound regex complexity and test configured patterns against adversarial long inputs; a byte cap alone does not prevent catastrophic regex backtracking.

**Acceptance tests**
- ASCII and multi-byte UTF-8 files never exceed the configured byte-read limit.
- Binary files are skipped without loading the whole file.
- A match within the scanned prefix is detected.
- A match beyond the scan boundary is reported as not fully scanned/truncated, not as a definitive clean result.

### P1 — Candidate and Git command output can scale without a memory ceiling

**File:** `urgithub_core/scan.py`; shared subprocess wrapper: `urgithub_core/gitops.py`

The scanner materializes tracked/untracked file lists and captures full stdout for Git commands such as status and file listing. `subprocess.run(capture_output=True)` buffers all output. A repository with a very large number of files can create a high transient memory peak.

**Required correction**
- Introduce a streaming subprocess iterator for commands whose output can be large.
- Add maximum record/file counts and explicit “truncated scan” status.
- Use NUL-delimited Git output (`-z`) for robust paths containing tabs/newlines and parse records incrementally.
- Keep the current simple wrapper for small, bounded commands.

**Acceptance tests**
- Huge synthetic untracked-file tree does not cause unbounded output buffering.
- Filenames containing spaces, tabs, Unicode, and newlines are parsed correctly.
- Truncation is visible in the report and does not result in a false security PASS.

### P1 — GUI log/history reads can load entire files

**File:** `urgithub_core/gui.py`

The Control Center's last-outcome helper reads the complete JSONL journal into a string, splits it into a list, and then scans backwards. The GUI also keeps a bounded in-memory log list, which is good, but the journal read is not bounded.

**Required correction**
- Read the journal backwards in fixed-size byte chunks until the latest `run-end` record is found.
- Set a maximum number of UI log rows and preserve the current bounded log list.
- Keep UI updates on the Tk main thread and all I/O in workers.
- Add a single-flight/limited worker queue; repeated button clicks should not create unlimited daemon threads.

**Acceptance tests**
- A multi-gigabyte synthetic journal lookup reads only a small tail.
- Rapid repeated button clicks do not create unbounded threads or queued UI events.
- Closing the window shuts down watcher/timer workers cleanly.

### P1 — GUI has Windows-only folder-opening calls despite cross-platform claims

**File:** `urgithub_core/gui.py`

The folder-opening/report actions use `os.startfile`, which is Windows-specific. The README and release notes describe the GUI as cross-platform. On Linux/macOS this action can fail.

**Required correction**
- Use a platform adapter: Windows `os.startfile`, macOS `open`, Linux `xdg-open`.
- Handle missing desktop opener and subprocess failures without crashing the GUI.
- Add platform-specific tests with subprocess calls mocked.

### P1 — Scheduler implementation and advertised platform support disagree

**Files:** `urgithub_core/scheduler.py`, `urgithub_core/cli.py`, README, release notes

The scheduler implementation shown is based on Windows `schtasks` and generated `.bat` launchers. The roadmap still lists Linux/macOS scheduling generators as future work, while other project documentation describes broad cross-platform scheduling support.

**Required correction**
- Clearly label Windows Task Scheduler and shutdown integration as Windows-only.
- Until Linux systemd/cron and macOS launchd adapters exist and are tested, describe non-Windows scheduling as manual/external scheduling only.
- Add explicit OS guards so unsupported schedule operations fail with a helpful message rather than attempting Windows commands.

### P1 — Run journal can be left with an unmatched run-start record

**File:** `urgithub_core/runner.py`

After `journal.open_run()`, the environment-check failure branch returns before `journal.close_run()`. The lock is released in `finally`, but the journal may retain an incomplete run record.

**Required correction**
- Ensure every opened run is closed in a `finally`/context-manager path.
- Record terminal outcomes such as `env_failed`, `cancelled`, and `exception`.
- Preserve the original exception and report/journal failures separately.

**Acceptance tests**
- Missing Git, missing GitHub authentication, and unavailable base directory all produce a terminal run record.
- An unexpected exception still releases the lock and closes the run as failed.

### P2 — Shutdown quick-push checks repository validity after invoking Git

**File:** `urgithub_core/sync.py`, `quick_push`

The method runs `git rev-parse HEAD` before checking whether the path contains a Git repository. A missing or invalid working directory therefore incurs an avoidable subprocess attempt and can produce a misleading “git not found” style result from the shared wrapper.

**Required correction**
- Validate the path and Git worktree before any Git subprocess.
- Use `git rev-parse --is-inside-work-tree` rather than relying only on the existence of a `.git` directory (worktrees can use a `.git` file).
- Return a structured skipped/blocked reason.

### P2 — Secret scan allow-list bypass needs a narrower contract

**File:** `urgithub_core/scan.py`

Configured `allow_files` entries are excluded from both filename and content secret checks. This is a deliberate false-positive escape hatch, but it can also create a broad blind spot if a glob is too permissive.

**Required correction**
- Document that allow-list entries disable all secret checks for matched paths.
- Display active allow-list matches in the report.
- Warn on broad patterns and require explicit user confirmation when adding a wildcard that matches many files.
- Never silently convert scan errors or truncated scans into a clean security PASS.

---

## 3. Memory target: practical interpretation of “nearest to 1 MB”

A **1 MB total process-memory target is not realistic** for a Python desktop application: the interpreter, imported standard-library modules, Tk, Tcl/Tk, Git subprocesses, and the operating system's GUI runtime already exceed that in ordinary environments.

The useful engineering target is instead:

> **Keep incremental application memory for scanning one file at or below approximately 1 MiB, and keep memory growth bounded as repository size increases.**

### Recommended memory budgets

| Component | Target / control |
|---|---|
| Secret content buffer | At most 1,048,576 bytes per file, enforced in binary mode |
| Binary detection | 8 KiB sample; do not read the whole file |
| Regex work | Bounded input; safe patterns; explicit timeout/isolation if user-supplied patterns are ever supported |
| Per-file history | Bounded commit walk and output bytes |
| File lists | Stream NUL-delimited records; cap records and report truncation |
| Watcher | Avoid full-workspace dictionary snapshots; otherwise cap/cache metadata |
| GUI log view | 1,500 retained lines (existing policy); bounded journal tail reads |
| UI task execution | One or two workers; bounded queue; single-flight actions |
| Reports | Stream or cap per-repository file rows; existing `files_max` should be applied before materialization |
| Git subprocesses | Avoid unbounded `capture_output` for large-output commands |

### How to verify memory instead of guessing

1. Add a benchmark harness using `tracemalloc` for Python allocations and process RSS measurement (for example, `psutil` as a test-only optional dependency, or OS-native measurement).
2. Generate synthetic repositories with 1k, 10k, and 100k files; include long histories and multi-byte text.
3. Measure baseline process RSS separately from incremental peak RSS.
4. Record peak memory, bytes read, files visited, commits visited, and elapsed time.
5. Fail CI on regression thresholds for deterministic Python allocations; report RSS as a platform-specific benchmark rather than a brittle universal CI assertion.
6. Confirm that peak memory is bounded when repository size grows. A fixed 1 MiB per-file buffer is not enough if other lists and subprocess outputs remain unbounded.

**Important:** The present `max_scan_bytes` default is 1 MiB as a configured read limit, but due to text-mode character counting it is not currently a strict 1 MiB byte ceiling.

---

## 4. GUI recommendation — simple, lightweight, maintainable

### Recommended now: Tkinter + ttk, with a small UI architecture cleanup

For this project, keep **Tkinter with themed ttk widgets** as the primary GUI. It is included with many Python distributions, introduces no mandatory third-party Python package, and is materially lighter than bundling a web runtime or a large Qt stack.

Build the Control Center as a conventional desktop application:

- **Dashboard:** last run, status totals, next run, and clear Scan / Sync actions.
- **Repositories:** searchable table with status, branch, ahead/behind, last sync, and a details panel.
- **Activity:** bounded live log plus links to HTML reports.
- **Schedule:** explicit platform capability and next-run display.
- **Settings:** validated form controls; keep raw JSON editing behind an Advanced section.
- **Safety centre:** secret findings, skipped/truncated scans, divergence, and unvalidated shutdown commits.

### GUI implementation rules

1. Keep the engine independent of Tkinter. The GUI calls public service functions; core modules must not import GUI modules.
2. Keep every Tk widget mutation on the main thread through the existing queue + `after()` pattern.
3. Replace ad-hoc thread creation with one bounded worker executor or a single worker queue.
4. Disable action buttons while the same operation is running; show progress and cancellation where safe.
5. Use `ttk.Treeview` for repository lists; load detail rows on selection rather than rendering every file at once.
6. Use platform adapters for opening folders, reports, notifications, and scheduling.
7. Keep the HTML report as the rich, portable detail view; do not duplicate the entire report renderer inside Tk.
8. Provide keyboard navigation, accessible labels, readable contrast, and clear confirmation dialogs for destructive or security-sensitive actions.
9. Make the GUI optional: CLI and core sync must work without Tk installed.

### When to consider another GUI toolkit

| Toolkit | Recommendation |
|---|---|
| Tkinter + ttk | **Best fit for the current lightweight, standard-library goal.** |
| ttkbootstrap | Optional visual polish if adding a small third-party dependency is acceptable; not necessary for the first reliability release. |
| PySide6 / Qt | Use only if the product later needs a substantially richer desktop UI, complex models, tray integration, or advanced widgets. Larger install/runtime footprint. |
| Electron / webview shell | Not recommended for this project's low-memory, local-first goal; introduces a web runtime and packaging complexity. |

Do not optimize the GUI's appearance before fixing the lock, shutdown validation, unbounded scans, and CI coverage.

---

## 5. Verification and test plan required before a production claim

### A. Repository and CI baseline

- [ ] Commit a `tests/` directory; the current branch did not expose `tests/run_tests.py`.
- [ ] Add GitHub Actions on pull requests and pushes.
- [ ] Test supported Python versions (minimum declared version through current supported versions).
- [ ] Run `compileall`, unit tests, static lint, and dependency/security checks.
- [ ] Add Windows, Linux, and macOS jobs only for features actually supported on each OS.
- [ ] Publish test results and coverage as CI artifacts.

### B. Unit tests

- [ ] Lock atomicity, stale-owner recovery, and owner-only release.
- [ ] Secret filename patterns, content patterns, binary detection, UTF-8 byte boundaries, allow-list behavior.
- [ ] File-size boundaries at exactly limit, one byte below, and one byte above.
- [ ] Ahead/behind/diverged states and fast-forward-only behavior.
- [ ] Rename, local-folder-missing, quarantine, and clone failure handling.
- [ ] Journal closure on normal, environment-failure, and exception paths.
- [ ] Scheduler time calculations and OS capability detection.
- [ ] GUI queue bounds, worker limits, and main-thread-only widget updates.

### C. Integration tests using disposable repositories

Use temporary local Git repositories and a local bare remote. Do not run tests against a user's real repositories or account.

- [ ] Clean repo: no-op, report generated.
- [ ] Local commit: push succeeds.
- [ ] Remote-only commit: fast-forward pull succeeds.
- [ ] Diverged histories: operation blocks; no destructive command runs.
- [ ] Secret in an uncommitted file: push blocked.
- [ ] Secret committed after last scan: shutdown quick-push blocked.
- [ ] Oversized file: push blocked.
- [ ] Remote unavailable: clear failure and journal entry.
- [ ] Multiple repos: one blocked repo does not stop independent safe repos.
- [ ] Concurrent triggers: exactly one run owns the lock.
- [ ] Interrupted process: stale lock recovery is safe.

### D. Performance tests

- [ ] 1k / 10k / 100k file repositories.
- [ ] Deep and long Git history.
- [ ] Large ignored directories.
- [ ] Large JSONL journal.
- [ ] Multiple repositories scanned sequentially.
- [ ] GUI open while watcher and scheduled checks are active.

Track peak RSS, Python allocation peak, wall time, files visited, Git output bytes, and report size.

### E. Security and data-integrity checks

- [ ] Verify no code path invokes `git push --force`, `reset`, `rebase`, or `clean`.
- [ ] Verify credentials are never written to logs or reports.
- [ ] Verify scan truncation is never represented as a definitive security PASS.
- [ ] Verify symlink and Git worktree handling.
- [ ] Verify all filesystem moves are collision-safe and journaled.
- [ ] Verify shutdown work has a hard total deadline, not just a timeout per subprocess.
- [ ] Verify HTML report escapes repository names, file paths, and Git output before rendering.

---

## 6. Suggested implementation sequence

| Order | Work | Exit condition |
|---|---|---|
| 1 | Atomic process lock | Concurrency tests pass |
| 2 | Shutdown validated-commit gate | Unvalidated commit cannot be pushed at shutdown |
| 3 | Bounded scanner and byte-accurate 1 MiB reads | Large-repo memory tests pass |
| 4 | Bounded watcher and journal tail reader | Memory stays bounded as files/history grow |
| 5 | Journal lifecycle and structured failure outcomes | Every opened run has a terminal record |
| 6 | Platform adapters and truthful support matrix | GUI actions do not call Windows-only APIs on other OSes |
| 7 | Commit tests + CI | Green CI on every supported OS/Python combination |
| 8 | Tkinter GUI cleanup | Bounded workers, responsive UI, accessible workflows |
| 9 | Real-world beta | Reproducible test report and documented known limitations |

---

## 7. Release gate — what “high confidence” should mean

Do not call a release “fully verified” merely because the application starts or a single push succeeds.

A high-confidence release requires all of the following:

- **Correctness:** unit and integration tests pass, including adversarial Git states.
- **Safety:** secret, divergence, and shutdown bypass tests pass.
- **Concurrency:** overlapping triggers cannot run sync operations concurrently.
- **Performance:** measured memory and runtime stay within documented budgets on large synthetic repositories.
- **Portability:** every claimed platform has a passing CI job and working platform adapters.
- **Observability:** every run has a terminal journal event and a report, including failures.
- **Reproducibility:** a clean clone can install prerequisites, run tests, and reproduce the documented demo.
- **Transparency:** known limitations and unsupported features are stated in the README and release notes.

Until these gates pass, label the project **“engineering audit completed; runtime verification pending”**, not production-certified.

---

## 8. Audit limitations and source references

This audit inspected the public default-branch files available on 18 December 2026, including:

- `README.md`, `SETUP.md`
- `urgithub_core/scan.py`
- `urgithub_core/sync.py`
- `urgithub_core/gitops.py`
- `urgithub_core/runner.py`
- `urgithub_core/lock.py`
- `urgithub_core/watch.py`
- `urgithub_core/gui.py`
- `urgithub_core/scheduler.py`
- `urgithub_core/discovery.py`
- `docs/README.md`
- `docs/ISSUE-BACKLOG.md`
- `docs/ROADMAP.md`
- `docs/RELEASE-NOTES.md`
- `docs/URGITHUB-TASKS.md`
- `docs/LAUNCH.md`

GitHub issue and PR searches returned no repository-scoped results during this review. Runtime tests, manual GUI testing, Windows Task Scheduler execution, and multi-platform execution were not performed. Re-run the audit after fixes and attach CI logs and benchmark results before making a production-readiness claim.
