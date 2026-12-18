# Security Scanning Contract

## 1. Purpose and limits

The scanner identifies likely credential leaks and oversized files before automated publication. Pattern scanning is heuristic, not a guarantee that a repository contains no secrets. Reports and UI must say **no findings detected**, not **secret-free**.

## 2. Candidate-file scope

The scanner must define its scope explicitly:
- tracked files in the commit/tree under evaluation;
- untracked, non-ignored files only when they could be included by an enabled auto-commit policy;
- staged/index content separately from working-tree content;
- symlinks, submodules, Git LFS pointers, binary/non-UTF-8 outgoing blobs and nested repositories handled deliberately.

Do not silently exclude a file from all security checks merely because it matches an allowlist. An allow rule must be narrow, visible in the report, and must not suppress unrelated size or commit-tree checks unless explicitly documented.

## 3. Byte and resource limits

The configured `max_scan_bytes` is a strict byte cap, not a decoded-character count:
- open files in binary mode;
- read at most the configured number of bytes;
- detect whether more bytes remain;
- mark the result `truncated` if the file exceeds the cap;
- decode the bounded buffer with a documented encoding/error policy;
- do not claim full content coverage for truncated files.

The application must also cap:
- total files considered per repository;
- total bytes scanned per repository;
- maximum file size eligible for content scanning;
- maximum number of findings stored;
- regex execution time/complexity (avoid untrusted catastrophic backtracking);
- Git output size and subprocess duration.

A cap reached during security scanning produces an incomplete scan status. Push is blocked by default unless the user explicitly configures a reviewed exception with a clear warning.

## 4. Filename patterns

Filename patterns may use glob matching against repository-relative POSIX paths and basenames. Matching rules must be deterministic across Windows, Linux and macOS. Normalize separators before matching. Hidden and ignored paths are not implicitly safe.

## 5. Content patterns

- Compile configured patterns at scanner initialization.
- Reject patterns longer than 512 characters, backreferences, lookarounds, quantified groups containing alternation/quantifiers, repeated broad wildcards and extreme numeric quantifiers.
- Invalid or rejected patterns make the scan incomplete and block automated push; they are not silently ignored.
- This is a conservative heuristic, not a formal regex sandbox or a hard execution-time timeout.
- Match only bounded byte buffers.
- Do not persist matched text or capture groups that may contain credentials.
- Store rule identifier, file path, finding category and line number only when line calculation is safe.
- Never include a secret value in logs, journal, exception text or HTML report.

## 6. Allowlist policy

An allowlist is an exception, not a security boundary:
- exact path patterns are preferred over broad wildcards;
- broad patterns such as `*`, `**/*`, or extension-wide patterns require a warning;
- each exception should include a reason and optional expiry in a future schema;
- report all active exceptions and the number of files they suppress;
- allowlists must not override hard GitHub size limits or path-safety rules.

## 7. File-size policy

Size is measured in bytes from the filesystem and, for commits, from Git object content where practical. The scanner must distinguish:
- warning threshold;
- hard provider limit;
- configured policy threshold;
- files skipped due to inaccessible paths or resource caps.

A file that changes between stat and read must be treated as a race: re-stat or compare identity/size and mark scan incomplete if unstable.

## 8. Scan completeness model

Each scan should carry:
- `complete: true|false`;
- skipped-file count and reason categories;
- truncated-file count;
- total candidate count and scanned count;
- configured byte/file/time budgets;
- scanner/policy version.

Incomplete scan means no automated push. This avoids treating inaccessible or unscanned content as safe.

## 9. Secret finding severity

Recommended categories:
- Critical: private key, cloud access key, recognized provider token.
- High: generic credential assignment with high-confidence value shape.
- Review: suspicious filename or low-confidence pattern.

Severity must be separated from confidence. False positives are expected; UI should support user review without silently whitelisting.

## 10. Required security tests

- UTF-8 multibyte file larger than cap is bounded by bytes.
- Binary file is not decoded as text.
- Secret at beginning and at final byte within cap is detected.
- Secret only beyond cap marks scan incomplete.
- Invalid regex is visible and blocks automated push under strict mode.
- Broad allowlist is warned and visible.
- Secret staged but absent from working tree is detected from index/commit content.
- Symlink outside repository is not followed.
- File mutation during scan is detected or scan marked incomplete.
- Report/journal never contains credential literal.
