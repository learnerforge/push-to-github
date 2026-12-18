# Testing and Verification Strategy

## 1. Test philosophy

Tests must prove safety properties, not only happy-path output. Every high-risk bug needs a regression test that fails on the current implementation. Tests should use temporary directories and local bare Git remotes; they must never push to a real user repository.

No code is considered verified because it was reviewed visually. Report exactly which commands ran, on which OS/Python versions, and their results.

## 2. Test layers

### Unit tests
- lock atomicity, owner identity and release;
- config schema validation, deep merge, corrupt file handling;
- path containment and symlink handling;
- status parsing including unusual filenames;
- scanner byte limits, completeness and allowlist semantics;
- validation gate ordering;
- operation-plan staleness;
- journal lifecycle and bounded tail reader;
- outcome aggregation and report escaping.

### Integration tests with local Git
Create a temporary working repo and a bare remote:
- initial clone and fetch;
- clean up-to-date repo;
- local-ahead push;
- remote-ahead fast-forward;
- divergence blocks safely;
- dirty tree with auto-commit off;
- dirty auto-commit remains blocked until exact staged-index validation is implemented;
- push rejected by remote;
- timeout and interrupted process;
- detached HEAD;
- changed origin/branch/HEAD after scan;
- worktree, submodule and symlink cases.

### Security tests
- known synthetic secrets in filenames, working tree, index and commit tree;
- multibyte byte-cap boundary;
- secret beyond cap produces incomplete scan;
- binary detection;
- invalid/bad regex;
- allowlist bypass attempts;
- no secret literal in logs, journal or report;
- credential-bearing remote URL redaction;
- path traversal and symlink escape.

### Lifecycle tests
- registration gate;
- lock contention;
- preflight failure closes run;
- exception in each pipeline phase closes run and releases lock;
- report failure preserves Git outcome;
- shutdown safe-skip executes no Git command;
- scheduler and watcher triggers call the same runner.

### GUI tests
- import without display where supported;
- UI callbacks dispatch service operations, not Git directly;
- worker completion is marshalled to Tk main thread;
- queue bounded/coalesced;
- cancellation and close handling;
- Windows/Linux/macOS platform-specific actions clearly report support.

## 3. Test fixtures

Use `tempfile` repositories and local bare remotes. Configure test-only user.name/email and disable external credential helpers. Set remote URLs to local paths. Never rely on a real GitHub login, internet access, user home directory or existing repository state.

## 4. Tooling

Proposed development tooling:
- pytest for tests;
- Ruff for linting;
- mypy or pyright only after type annotations are introduced consistently;
- GitHub Actions on supported Python versions;
- CodeQL and secret scanning retained.

The runtime application should remain standard-library-only unless a dependency is justified. Development dependencies belong in a separate development requirements group.

## 5. Required CI checks

At minimum:
1. syntax/compile check;
2. unit tests;
3. local Git integration tests;
4. lint;
5. packaging/import smoke test;
6. secret scanning;
7. Windows test job for Task Scheduler-adjacent code (mocked where hosted runner limitations apply);
8. Linux job for portable core.

macOS CI should be added before claiming macOS support.

## 6. Evidence format

Each implementation commit must state:
- files changed;
- tests added;
- exact test command(s);
- pass/fail counts;
- platform and Python version;
- known skipped tests and why;
- manual verification still required.

If tests cannot be run in the current environment, say so. Static inspection is not runtime verification.

## 7. Release gate

A release candidate is blocked by:
- any known critical/high security issue;
- any test that permits unvalidated push;
- data-loss/destructive Git command path;
- lock race or run lifecycle leak;
- unbounded resource path in a default workflow;
- inaccurate platform claims;
- missing recovery guidance.
