# Concurrency, Resource Budgets and Performance

## 1. Correctness before parallelism

The first reliable implementation should process repositories sequentially. Parallel Git mutations are not required for v1 reliability and increase locking, output, cancellation and race complexity.

If concurrency is introduced later:
- use a bounded worker pool;
- one mutation lock per repository;
- no concurrent operations against the same worktree;
- bounded result queue with backpressure;
- deterministic result aggregation;
- cancel only work not yet started.

## 2. Locking model

- Global lock: one URGithub orchestration run at a time.
- Per-repository lock: one mutation plan per worktree at a time.
- Lock acquisition must be atomic.
- Lock release must verify ownership.
- Lock expiry requires proven process death or a robust lease protocol.
- A long-running scan must never lose its lock merely because a fixed age threshold elapsed.

## 3. Resource budgets

Initial conservative targets (to be validated on representative hardware; these are engineering targets, not measured claims):

| Resource | Target |
|---|---|
| Content scan read buffer | at most 1 MiB per file, strict bytes |
| Total content bytes per repo | 64 MiB hard budget (configurable) |
| Candidate files per repo | 20,000 hard cap |
| Per-file scan time | bounded; avoid untrusted regex execution |
| Git/GH subprocess timeout | explicit per operation |
| Captured subprocess output | 4 MiB per stdout/stderr stream; truncation fails the command |
| Outgoing-history scan | 1,000 commits / 5,000 changed blobs / 64 MiB blob bytes / 120 s wall-clock budget |
| GUI worker count | existing worker strategy; per-repo parallel mutation is not enabled |
| GUI event queue | 1,000 queued events; at most 100 handled per 100 ms pump |
| Journal tail read | 128 KiB / 1,000 lines |
| Watcher state | 10,000 files / 50,000 directories / depth 16; incomplete snapshots suppress triggers |

These are implementation caps, not measured performance guarantees. Benchmark on representative hardware before changing them.

## 4. Memory interpretation

The 1 MiB goal applies to the scanner's per-file content buffer, not total application RSS. Python, Tkinter, imported modules, Git subprocesses and report rendering make a 1 MiB total-process limit unrealistic.

Measure:
- idle GUI RSS;
- scan peak RSS on small/large repos;
- maximum captured stdout/stderr;
- journal read memory;
- watcher memory over time;
- report-generation peak memory.

## 5. Watcher

The watcher uses a bounded polling fallback: at most 10,000 files, 50,000 directories and depth 16. It skips hidden trees, symlinks and common generated dependency/build directories. Incomplete snapshots suppress automatic triggers until a complete baseline is available.

Target behaviour:
- use native filesystem notifications where feasible; the bounded polling fallback is implemented;
- ignore Git internal directories and generated URGithub data;
- debounce bursts; the timer restarts whenever another change is observed;
- coalesce duplicate events;
- prevent a watcher-triggered run from overlapping another run;
- recover from missed events with periodic bounded reconciliation;
- expose watcher errors and overflow; overflow/incomplete snapshots pause automatic triggers.

A watcher event is only a trigger. It is not permission to sync.

## 6. Subprocess execution

Subprocess execution now uses concurrent pipe-drain threads with:
- timeout;
- 4 MiB per-stream in-memory output cap;
- encoding policy;
- return code;
- timeout/missing-executable flags;
- truncated stdout/stderr flags;
- duration;
- safe command label (not secret arguments).

Avoid unbounded `capture_output=True` for commands such as `git status`, `git ls-files`, `git log`, and `gh repo list`. Prefer NUL-delimited streaming where filenames can contain newlines or unusual characters.

## 7. Benchmark corpus

Use synthetic repositories:
- 10 files / 1 commit;
- 1,000 files / 100 commits;
- 10,000 files / 1,000 commits;
- long history with repeated file modifications;
- large binary files;
- many untracked/ignored files;
- nested worktrees/submodules;
- large JSONL journal.

Record wall time, peak RSS, bytes read, subprocess count/output, files scanned and truncated counts. Performance improvements must not weaken validation.
