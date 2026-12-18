import fnmatch
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import gitops
from .journal import utcnow

MAX_CANDIDATE_FILES = 20000
MAX_HISTORY_COMMITS = 2000
MAX_OUTGOING_HISTORY_SECONDS = 120


@dataclass
class ScanResult:
    repo: str
    repo_path: str = ""
    branch: str = ""
    head_sha: str = ""
    remote_url: str = ""
    upstream_sha: str = ""
    upstream_ref: str = ""
    dirty: bool = False
    modified: int = 0
    added: int = 0
    deleted: int = 0
    untracked: int = 0
    staged: int = 0
    ignored: int = 0
    ahead: int = 0
    behind: int = 0
    has_upstream: bool = False
    remote_configured: bool = False
    remote_reachable: bool = False
    permission: str = "UNKNOWN"
    secrets: list = field(default_factory=list)
    secret_findings: list = field(default_factory=list)
    oversize: list = field(default_factory=list)
    large: list = field(default_factory=list)
    files: list = field(default_factory=list)
    scan_complete: bool = True
    scan_warnings: list = field(default_factory=list)
    candidate_count: int = 0
    scanned_count: int = 0
    content_bytes_scanned: int = 0
    truncated_files: int = 0
    binary_files_skipped: int = 0
    history_scan_complete: bool = True
    history_findings: list = field(default_factory=list)
    history_warnings: list = field(default_factory=list)
    history_commits_scanned: int = 0
    history_files_scanned: int = 0
    history_bytes_scanned: int = 0
    status: str = "READY"

    def to_dict(self):
        return {
            "repo": self.repo,
            "repo_path": self.repo_path,
            "branch": self.branch,
            "head_sha": self.head_sha,
            "remote_url": self.remote_url,
            "upstream_sha": self.upstream_sha,
            "upstream_ref": self.upstream_ref,
            "dirty": self.dirty,
            "modified": self.modified,
            "added": self.added,
            "deleted": self.deleted,
            "untracked": self.untracked,
            "staged": self.staged,
            "ignored": self.ignored,
            "ahead": self.ahead,
            "behind": self.behind,
            "has_upstream": self.has_upstream,
            "remote_configured": self.remote_configured,
            "remote_reachable": self.remote_reachable,
            "permission": self.permission,
            "secrets": self.secrets,
            "secret_findings": self.secret_findings,
            "oversize": self.oversize,
            "large": self.large,
            "scan_complete": self.scan_complete,
            "scan_warnings": self.scan_warnings,
            "candidate_count": self.candidate_count,
            "scanned_count": self.scanned_count,
            "content_bytes_scanned": self.content_bytes_scanned,
            "truncated_files": self.truncated_files,
            "binary_files_skipped": self.binary_files_skipped,
            "history_scan_complete": self.history_scan_complete,
            "history_findings": self.history_findings,
            "history_warnings": self.history_warnings,
            "history_commits_scanned": self.history_commits_scanned,
            "history_files_scanned": self.history_files_scanned,
            "history_bytes_scanned": self.history_bytes_scanned,
            "status": self.status,
        }


def _repo_owner(url, fallback):
    path = (url or "").rstrip("/")
    parts = path.split("/")
    if len(parts) >= 2 and parts[-2]:
        return parts[-2]
    return fallback


def _status_counts(lines):
    untracked = added = deleted = modified = staged = 0
    for line in lines:
        if line.startswith("??"):
            untracked += 1
            continue
        x = line[0] if len(line) > 1 else " "
        y = line[1] if len(line) > 1 else " "
        if x in "AMDRC":
            staged += 1
        if x == "A" or y == "A":
            added += 1
        elif x == "D" or y == "D":
            deleted += 1
        else:
            modified += 1
    return untracked, added, deleted, modified, staged


def _name_matches(files, patterns):
    return [
        f for f in files
        if any(fnmatch.fnmatch(f, p) or fnmatch.fnmatch(Path(f).name, p) for p in patterns)
    ]


def _allowed_files(files, patterns):
    if not patterns:
        return set()
    return {
        f for f in files
        if any(fnmatch.fnmatch(f, p) or fnmatch.fnmatch(Path(f).name, p) for p in patterns)
    }


def _pattern_is_safe(pattern):
    """Reject common catastrophic/backtracking regex constructs conservatively."""
    if not isinstance(pattern, str) or not pattern or len(pattern) > 512:
        return False
    if re.search(r"\\[1-9]|\\g[<{]|\\k[<{]|\(\?[=!<]|\(\?\(", pattern):
        return False
    # Repeated groups containing alternation or quantifiers are a common
    # source of exponential backtracking (for example (a+)+ or (a|aa)+).
    if re.search(r"\([^)]*(?:[+*{]|\|)[^)]*\)(?:[+*?]|\{)", pattern):
        return False
    # Repeated broad wildcards can cause excessive backtracking on long files.
    if re.search(r"\.\*.*\.\*|\.\+.*\.\+", pattern):
        return False
    if re.search(r"\{\d{6,}(?:,\d*)?\}", pattern):
        return False
    return True


def _content_findings(file_path, patterns, max_bytes):
    """Return (matches, bytes_read, truncated, unreadable, binary).

    The configured limit is enforced on raw bytes before decoding. A truncated
    file is never represented as a complete security scan.
    """
    if not patterns:
        return [], 0, False, False, False
    limit = max(1, int(max_bytes))
    try:
        with open(file_path, "rb") as handle:
            raw = handle.read(limit + 1)
    except OSError:
        return [], 0, False, True, False

    truncated = len(raw) > limit
    raw = raw[:limit]
    if b"\x00" in raw[:8192]:
        return [], len(raw), truncated, False, True

    text = raw.decode("utf-8", errors="ignore")
    hits = []
    for pattern in patterns:
        try:
            if re.search(pattern, text):
                hits.append(pattern)
        except re.error:
            # Invalid configured expressions are separately marked as an
            # incomplete scan by Scanner.__init__.
            continue
    return hits, len(raw), truncated, False, False


class Scanner:
    """Bounded repository inspection producing a ScanResult per repo."""

    def __init__(self, cfg, journal, log, run_id, trigger, interactive=False):
        self.cfg = cfg
        self.journal = journal
        self.log = log
        self.run_id = run_id
        self.trigger = trigger
        self.interactive = interactive
        self.invalid_content_patterns = []

        self.owner = self.cfg.get("github_owner", "auto")
        if self.owner == "auto":
            environment = self.cfg.get("environment_snapshot", {})
            github = environment.get("github", {}) if isinstance(environment, dict) else {}
            self.owner = github.get("login", "") if isinstance(github, dict) else ""

        security = self.cfg.get("security", {})
        if not isinstance(security, dict):
            self.invalid_content_patterns.append("security must be an object")
            security = {}
        self.security = security

        configured_name_patterns = security.get("patterns", [])
        if isinstance(configured_name_patterns, list) and all(
            isinstance(pattern, str) for pattern in configured_name_patterns
        ):
            self.patterns = configured_name_patterns
        else:
            self.patterns = []
            self.invalid_content_patterns.append("patterns must be a list of strings")

        configured_allow_files = security.get("allow_files", [])
        if isinstance(configured_allow_files, list) and all(
            isinstance(pattern, str) for pattern in configured_allow_files
        ):
            self.allow_files = configured_allow_files
        else:
            self.allow_files = []
            self.invalid_content_patterns.append("allow_files must be a list of strings")
        self.broad_allow_patterns = [
            pattern for pattern in self.allow_files
            if pattern in ("*", "**", "**/*")
            or pattern.count("*") >= 2
            or (pattern.startswith("*.") and len(pattern) <= 7)
        ]

        configured_content_patterns = security.get("content_patterns", [])
        self.content_patterns = []
        if not isinstance(configured_content_patterns, list):
            self.invalid_content_patterns.append("content_patterns must be a list")
            configured_content_patterns = []
        for pattern in configured_content_patterns:
            if not _pattern_is_safe(pattern):
                self.invalid_content_patterns.append(str(pattern)[:80])
                continue
            try:
                re.compile(pattern)
            except (re.error, TypeError):
                self.invalid_content_patterns.append(str(pattern)[:80])
            else:
                self.content_patterns.append(pattern)

        def positive_int(value, default, label):
            try:
                parsed = int(value)
                if parsed <= 0:
                    raise ValueError("must be positive")
                return parsed
            except (TypeError, ValueError):
                self.invalid_content_patterns.append(f"{label} must be a positive integer")
                return default

        self.max_scan_bytes = positive_int(
            security.get("max_scan_bytes", 1048576), 1048576, "max_scan_bytes"
        )
        self.max_total_scan_bytes = positive_int(
            security.get("max_total_scan_bytes", 64 * 1024 * 1024),
            64 * 1024 * 1024,
            "max_total_scan_bytes",
        )
        self.max_scan_files = MAX_CANDIDATE_FILES

        limits = self.cfg.get("limits", {})
        if not isinstance(limits, dict):
            self.invalid_content_patterns.append("limits must be an object")
            limits = {}
        self.limits = limits
        self.max_file_bytes = positive_int(
            limits.get("max_file_mb", 100), 100, "max_file_mb"
        ) * 1024 * 1024
        self.warn_file_bytes = positive_int(
            limits.get("warn_file_mb", 50), 50, "warn_file_mb"
        ) * 1024 * 1024

    def _j(self, phase, outcome, detail=None, repo=None):
        record = {
            "ts": utcnow(),
            "run_id": self.run_id,
            "trigger": self.trigger,
            "phase": phase,
            "outcome": outcome,
        }
        if repo:
            record["repo"] = repo
        if detail:
            record["detail"] = detail
        self.journal.write(record)

    def scan_repo(self, name, entry):
        path = Path(entry.get("path", ""))
        registry_status = entry.get("status")

        if registry_status == "quarantined":
            return ScanResult(name, status="QUARANTINED")
        if registry_status in ("deleted", "missing", "LOCAL_MISSING"):
            return ScanResult(name, status="MISSING")
        try:
            resolved_path = path.resolve(strict=True)
        except OSError:
            return ScanResult(
                name, status="MISSING", scan_complete=False,
                scan_warnings=["registered repository path could not be resolved"],
            )

        workspace = getattr(getattr(self.cfg, "paths", None), "repos", None)
        if workspace is not None:
            try:
                resolved_workspace = Path(workspace).resolve(strict=True)
                resolved_path.relative_to(resolved_workspace)
            except (OSError, ValueError):
                return ScanResult(
                    name, repo_path=str(resolved_path), status="OUTSIDE_WORKSPACE",
                    scan_complete=False,
                    scan_warnings=["repository path is outside the managed workspace"],
                )

        if not path.is_dir() or not (path / ".git").exists():
            return ScanResult(name, repo_path=str(resolved_path), status="MISSING")

        result = self._inspect(name, path)
        self._j(
            "scan",
            "done" if result.status != "NOT_GIT" and result.scan_complete and result.history_scan_complete else "incomplete",
            result.to_dict(),
            repo=name,
        )
        return result

    def _inspect(self, name, path):
        r = ScanResult(name)
        try:
            r.repo_path = str(path.resolve(strict=True))
        except OSError:
            r.scan_complete = False
            r.status = "MISSING"
            r.scan_warnings.append("repository path could not be resolved")
            return r
        if self.invalid_content_patterns:
            r.scan_complete = False
            r.scan_warnings.append("invalid security scanner configuration")
        if self.broad_allow_patterns:
            r.scan_warnings.append(
                "broad allowlist patterns exclude files from security scanning: "
                + ", ".join(self.broad_allow_patterns[:10])
            )

        chk = gitops.run_git(["rev-parse", "--git-dir"], cwd=path, timeout=15)
        top = gitops.run_git(["rev-parse", "--show-toplevel"], cwd=path, timeout=15)
        if (
            chk.returncode != 0 or chk.stdout_truncated
            or top.returncode != 0 or top.stdout_truncated
        ):
            r.status = "NOT_GIT"
            r.scan_complete = False
            r.scan_warnings.append("Git worktree verification failed")
            return r
        try:
            if not Path(top.stdout.strip()).samefile(path):
                r.status = "NOT_GIT"
                r.scan_complete = False
                r.scan_warnings.append("registered path is not the Git worktree root")
                return r
        except OSError:
            r.status = "NOT_GIT"
            r.scan_complete = False
            r.scan_warnings.append("Git worktree root identity could not be verified")
            return r

        br = gitops.run_git(["symbolic-ref", "--short", "HEAD"], cwd=path, timeout=15)
        r.branch = br.stdout.strip() if br.returncode == 0 else "(detached)"

        head = gitops.run_git(["rev-parse", "HEAD"], cwd=path, timeout=15)
        r.head_sha = (head.stdout or "").strip() if head.returncode == 0 else ""
        if not r.head_sha:
            r.scan_complete = False
            r.scan_warnings.append("HEAD could not be resolved")

        remote = gitops.run_git(["remote", "get-url", "origin"], cwd=path, timeout=15)
        r.remote_configured = remote.returncode == 0
        url = remote.stdout.strip() if r.remote_configured else ""
        r.remote_url = gitops.sanitize_remote_url(url)

        if r.remote_configured:
            ls = gitops.run_git(["ls-remote", "--heads", "origin"], cwd=path, timeout=20)
            r.remote_reachable = ls.returncode == 0

        if r.remote_reachable and self.owner and gitops.is_github_url(url):
            r.permission = self._permission(_repo_owner(url, self.owner), name)

        st = gitops.run_git(["status", "--porcelain"], cwd=path, timeout=20)
        if st.returncode != 0 or st.stdout_truncated:
            r.scan_complete = False
            r.scan_warnings.append("working-tree status output incomplete")
        lines = (st.stdout or "").splitlines()
        r.untracked, r.added, r.deleted, r.modified, r.staged = _status_counts(lines)
        r.dirty = bool(lines)

        ig = gitops.run_git(["status", "--porcelain", "--ignored"], cwd=path, timeout=20)
        if ig.returncode != 0 or ig.stdout_truncated:
            r.scan_complete = False
            r.scan_warnings.append("ignored-file status output incomplete")
        r.ignored = sum(1 for line in (ig.stdout or "").splitlines() if line.startswith("!!"))

        candidates, candidates_complete = self._candidate_files(path)
        r.candidate_count = len(candidates)
        if not candidates_complete:
            r.scan_complete = False
            r.scan_warnings.append("candidate file list incomplete or exceeded file limit")

        allowed = _allowed_files(candidates, self.allow_files)
        to_scan = [f for f in candidates if f not in allowed]
        name_hits = _name_matches(to_scan, self.patterns)
        content_hits = []
        for relative in to_scan:
            if relative in name_hits:
                continue
            target = path / relative
            try:
                if target.is_symlink():
                    r.binary_files_skipped += 1
                    continue
            except OSError:
                r.scan_complete = False
                r.scan_warnings.append("file metadata could not be read")
                continue
            remaining_budget = self.max_total_scan_bytes - r.content_bytes_scanned
            if remaining_budget <= 0:
                r.scan_complete = False
                r.scan_warnings.append("total repository content-scan byte budget exceeded")
                break
            file_budget = min(self.max_scan_bytes, remaining_budget)
            hits, bytes_read, truncated, unreadable, binary = _content_findings(
                target, self.content_patterns, file_budget
            )
            r.content_bytes_scanned += bytes_read
            if unreadable:
                r.scan_complete = False
                r.scan_warnings.append("one or more candidate files could not be read")
                continue
            if truncated:
                r.truncated_files += 1
                r.scan_complete = False
                if file_budget < self.max_scan_bytes:
                    r.scan_warnings.append("total repository content-scan byte budget reached")
                    break
            if binary:
                r.binary_files_skipped += 1
            if hits:
                content_hits.append({"file": relative, "patterns": hits})
            if bytes_read or binary:
                r.scanned_count += 1

        r.secrets = name_hits + [item["file"] for item in content_hits]
        r.secret_findings = [{"file": f, "kind": "name"} for f in name_hits]
        r.secret_findings += [
            {"file": item["file"], "kind": "content", "patterns": item["patterns"]}
            for item in content_hits
        ]

        if r.truncated_files:
            r.scan_warnings.append(f"{r.truncated_files} file(s) exceeded the per-file byte scan limit")
        if r.binary_files_skipped:
            r.scan_warnings.append(f"{r.binary_files_skipped} binary or symlink file(s) were not content-scanned")

        r.oversize, r.large = self._candidate_sizes(path, candidates)
        r.files = self._file_commits(path, candidates)

        upstream = gitops.run_git(["rev-parse", "--abbrev-ref", "@{u}"], cwd=path, timeout=15)
        r.has_upstream = upstream.returncode == 0 and not upstream.stdout_truncated
        if r.has_upstream:
            r.upstream_ref = upstream.stdout.strip()
            upstream_sha = gitops.run_git(["rev-parse", "--verify", "@{u}"], cwd=path, timeout=15)
            if upstream_sha.returncode == 0:
                r.upstream_sha = upstream_sha.stdout.strip()
            else:
                r.scan_complete = False
                r.scan_warnings.append("upstream commit could not be resolved")

            rc = gitops.run_git(["rev-list", "--left-right", "--count", "@{u}...HEAD"], cwd=path, timeout=30)
            if rc.returncode == 0:
                try:
                    behind, ahead = (rc.stdout or "").split()
                    r.behind, r.ahead = int(behind), int(ahead)
                except ValueError:
                    r.scan_complete = False
                    r.scan_warnings.append("ahead/behind result could not be parsed")
            else:
                r.scan_complete = False
                r.scan_warnings.append("ahead/behind check failed")

            if r.ahead > 0 and r.upstream_sha and r.head_sha:
                self._scan_outgoing_history(path, r.upstream_sha, r.head_sha, r)

        r.status = self._compose(r)
        return r

    def _permission(self, owner, name):
        result = gitops.run_gh(["api", f"repos/{owner}/{name}", "--jq", ".permissions.push"], timeout=30)
        if result.returncode == 0:
            return "PUSH" if result.stdout.strip() == "true" else "READ"
        return "UNKNOWN"

    def _candidate_files(self, path):
        tracked = gitops.run_git(["ls-files", "-z"], cwd=path, timeout=20)
        untracked = gitops.run_git(
            ["ls-files", "--others", "--exclude-standard", "-z"], cwd=path, timeout=20
        )
        if tracked.returncode != 0 or untracked.returncode != 0:
            return [], False
        if tracked.stdout_truncated or untracked.stdout_truncated:
            return [], False
        files = [item for item in (tracked.stdout or "").split("\x00") if item]
        files += [item for item in (untracked.stdout or "").split("\x00") if item]
        # Keep the first occurrence while preserving deterministic Git order.
        files = list(dict.fromkeys(files))
        if len(files) > self.max_scan_files:
            return files[:self.max_scan_files], False
        return files, True

    def _scan_outgoing_history(self, path, upstream_sha, head_sha, result):
        """Inspect every changed blob in outgoing commits before authorizing push.

        Limits are deliberately conservative. Reaching any cap marks history
        validation incomplete, which the sync gate treats as a block.
        """
        max_commits = 1000
        max_files = 5000
        max_total_bytes = 64 * 1024 * 1024
        max_file_bytes = self.max_file_bytes
        byte_cap = max(1, self.max_scan_bytes)
        deadline = time.monotonic() + MAX_OUTGOING_HISTORY_SECONDS

        def history_git(args, timeout=30, max_output_bytes=None):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            kwargs = {"cwd": path, "timeout": min(float(timeout), remaining)}
            if max_output_bytes is not None:
                kwargs["max_output_bytes"] = max_output_bytes
            return gitops.run_git(args, **kwargs)

        commits = history_git(
            ["rev-list", "--reverse", f"--max-count={max_commits + 1}",
             f"{upstream_sha}..{head_sha}"],
            timeout=30,
        )
        if commits is None:
            result.history_scan_complete = False
            result.history_warnings.append("outgoing history exceeded time budget")
            return
        if commits.returncode != 0 or commits.stdout_truncated:
            result.history_scan_complete = False
            result.history_warnings.append("outgoing commit list could not be read completely")
            return

        commit_ids = [line.strip() for line in commits.stdout.splitlines() if line.strip()]
        if len(commit_ids) > max_commits:
            result.history_scan_complete = False
            result.history_warnings.append("outgoing history exceeded commit limit")
            return

        for commit_id in commit_ids:
            changed = history_git(
                ["diff-tree", "--root", "--no-commit-id", "--name-status",
                 "-r", "-m", "-z", commit_id],
                timeout=30,
            )
            if changed is None:
                result.history_scan_complete = False
                result.history_warnings.append("outgoing history exceeded time budget")
                return
            if changed.returncode != 0 or changed.stdout_truncated:
                result.history_scan_complete = False
                result.history_warnings.append("outgoing commit file list was incomplete")
                return

            tokens = [token for token in changed.stdout.split("\x00") if token]
            paths = []
            index = 0
            while index < len(tokens):
                status = tokens[index]
                index += 1
                if status.startswith(("R", "C")):
                    if index + 1 >= len(tokens):
                        result.history_scan_complete = False
                        result.history_warnings.append("malformed rename/copy record in Git output")
                        return
                    index += 1
                    paths.append(tokens[index])
                    index += 1
                else:
                    if index >= len(tokens):
                        result.history_scan_complete = False
                        result.history_warnings.append("malformed changed-file record in Git output")
                        return
                    relative = tokens[index]
                    index += 1
                    if not status.startswith("D"):
                        paths.append(relative)

            result.history_commits_scanned += 1
            for relative in dict.fromkeys(paths):
                result.history_files_scanned += 1
                if result.history_files_scanned > max_files:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing history exceeded changed-file limit")
                    return
                if any(
                    fnmatch.fnmatch(relative, pattern)
                    or fnmatch.fnmatch(Path(relative).name, pattern)
                    for pattern in self.allow_files
                ):
                    continue
                if any(
                    fnmatch.fnmatch(relative, pattern)
                    or fnmatch.fnmatch(Path(relative).name, pattern)
                    for pattern in self.patterns
                ):
                    result.history_findings.append({
                        "commit": commit_id, "file": relative, "kind": "name"
                    })
                    continue

                object_spec = f"{commit_id}:{relative}"
                kind = history_git(["cat-file", "-t", object_spec], timeout=15)
                if kind is None:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing history exceeded time budget")
                    return
                if kind.returncode != 0:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing blob type could not be verified")
                    return
                if kind.stdout.strip() != "blob":
                    result.history_scan_complete = False
                    result.history_warnings.append("submodule or non-blob content requires manual review")
                    return

                size_result = history_git(["cat-file", "-s", object_spec], timeout=15)
                if size_result is None:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing history exceeded time budget")
                    return
                if size_result.returncode != 0:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing blob size could not be verified")
                    return
                try:
                    blob_size = int(size_result.stdout.strip())
                except ValueError:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing blob size was malformed")
                    return

                if blob_size > max_file_bytes:
                    result.history_findings.append({
                        "commit": commit_id, "file": relative,
                        "kind": "oversize", "bytes": blob_size,
                    })
                    # An oversized blob is not content-inspected. If the user
                    # disables the size block, it must still not become an
                    # implicit pass for secret scanning.
                    result.history_scan_complete = False
                    result.history_warnings.append(
                        "outgoing blob exceeds configured content inspection limit"
                    )
                    continue
                if blob_size > byte_cap:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing blob exceeds content scan byte limit")
                    continue
                if result.history_bytes_scanned + blob_size > max_total_bytes:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing history exceeded total byte scan budget")
                    return

                blob = history_git(
                    ["cat-file", "blob", object_spec],
                    timeout=20,
                    max_output_bytes=byte_cap + 1,
                )
                if blob is None:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing history exceeded time budget")
                    return
                if blob.returncode != 0 or blob.stdout_truncated:
                    result.history_scan_complete = False
                    result.history_warnings.append("outgoing blob content could not be read completely")
                    continue
                import os
                raw = os.fsencode(blob.stdout)
                result.history_bytes_scanned += len(raw)
                if raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
                    result.history_scan_complete = False
                    result.history_warnings.append("Git LFS object content was not inspected")
                    continue
                # A binary or non-UTF-8 blob has not been inspected by the
                # text secret scanner. It must not silently count as a clean
                # outgoing change; require manual review until binary scanning
                # is implemented.
                if b"\x00" in raw[:8192]:
                    result.history_scan_complete = False
                    result.history_warnings.append("binary outgoing blob was not content-inspected")
                    continue
                try:
                    content = raw.decode("utf-8")
                except UnicodeDecodeError:
                    result.history_scan_complete = False
                    result.history_warnings.append("non-UTF-8 outgoing blob was not content-inspected")
                    continue
                for pattern in self.content_patterns:
                    try:
                        matched = re.search(pattern, content)
                    except (re.error, TypeError):
                        result.history_scan_complete = False
                        result.history_warnings.append("invalid content regex prevents history validation")
                        continue
                    if matched:
                        result.history_findings.append({
                            "commit": commit_id, "file": relative,
                            "kind": "content", "patterns": [str(pattern)],
                        })

    def _file_commits(self, path, candidates=None):
        """Bounded report-only history walk; never used as push authorization."""
        candidates = candidates if candidates is not None else []
        tracked = gitops.run_git(["ls-files", "-z"], cwd=path, timeout=20)
        untracked = gitops.run_git(
            ["ls-files", "--others", "--exclude-standard", "-z"], cwd=path, timeout=20
        )
        if tracked.returncode != 0 or untracked.returncode != 0:
            return [{"file": f, "committed_at": ""} for f in candidates]
        tracked_files = [f for f in (tracked.stdout or "").split("\x00") if f]
        untracked_files = [f for f in (untracked.stdout or "").split("\x00") if f]
        walk = gitops.run_git(
            ["log", f"--max-count={MAX_HISTORY_COMMITS}",
             "--date=iso-strict", "--pretty=format:%ad%x00", "--name-only"],
            cwd=path,
            timeout=60,
        )
        last = {}
        current = ""
        for line in (walk.stdout or "").splitlines():
            if "\x00" in line:
                current = line.replace("\x00", "")
            elif line and line not in last:
                last[line] = current
        files = [{"file": f, "committed_at": last.get(f, "")} for f in tracked_files]
        files += [{"file": f, "committed_at": ""} for f in untracked_files if f not in last]
        return files

    def _candidate_sizes(self, path, files):
        max_b = int(self.limits.get("max_file_mb", 100)) * 1024 * 1024
        warn_b = int(self.limits.get("warn_file_mb", 50)) * 1024 * 1024
        oversize, large = [], []
        for relative in files:
            try:
                size = (path / relative).lstat().st_size
            except OSError:
                continue
            if size > max_b:
                oversize.append({"file": relative, "bytes": size})
            elif size > warn_b:
                large.append({"file": relative, "bytes": size})
        return oversize, large

    def _compose(self, r):
        if not r.scan_complete or not r.history_scan_complete:
            return "INCOMPLETE"
        if not r.remote_configured:
            return "NO_REMOTE"
        if not r.remote_reachable:
            return "AUTH_FAIL"
        if r.permission == "NONE":
            return "NO_PERMISSION"
        if r.ahead > 0 and r.behind > 0:
            return "DIVERGED"
        if r.dirty:
            return "DIRTY"
        return "READY"

    def render(self, result):
        lines = [
            result.repo,
            "─" * len(result.repo),
            f"Branch: {result.branch}",
            f"Working tree: {'DIRTY' if result.dirty else 'CLEAN'}",
        ]
        if result.dirty:
            lines += [
                f"Modified: {result.modified}",
                f"Added: {result.added}",
                f"Deleted: {result.deleted}",
                f"Untracked: {result.untracked}",
                f"Staged: {result.staged}",
            ]
        lines += [
            f"Local commits ahead: {result.ahead}",
            f"Remote commits ahead: {result.behind}",
            f"Remote: {'configured' if result.remote_configured else 'NOT CONFIGURED'}",
            f"Remote access: {result.permission}",
            f"Security: {'FAIL' if result.secrets else 'NO FINDINGS'}",
            f"Scan completeness: {'COMPLETE' if result.scan_complete and result.history_scan_complete else 'INCOMPLETE'}",
            f"Oversize files: {len(result.oversize)}",
            f"Sync: {result.status}",
        ]
        if result.scan_warnings or result.history_warnings:
            lines.append("  Scan warnings:")
            lines.extend(f"    ! {warning}" for warning in result.scan_warnings + result.history_warnings)
        if result.history_findings:
            lines.append(f"  Outgoing-history findings: {len(result.history_findings)}")
        if result.secrets:
            lines.append("  Flagged files:")
            for file_name in result.secrets:
                lines.append(f"    ! {file_name}")
        for item in result.oversize:
            lines.append(f"    ! oversized: {item['file']} ({item['bytes'] // (1024 * 1024)} MB)")
        return "\n".join(lines)


def validate_result(result, cfg):
    """Fail-closed security, completeness, size, divergence and remote gates."""
    if not result.scan_complete or not result.history_scan_complete:
        return False, "security scan incomplete"
    security = cfg.get("security", {})
    limits = cfg.get("limits", {})
    if security.get("block_on_secrets", True):
        if result.secrets:
            return False, "secrets"
        if any(item.get("kind") in ("name", "content") for item in result.history_findings):
            return False, "secrets in outgoing commit history"
    if limits.get("block_on_oversize", True):
        if result.oversize:
            return False, "oversize files"
        if any(item.get("kind") == "oversize" for item in result.history_findings):
            return False, "oversize files in outgoing commit history"
    if result.branch == "(detached)":
        return False, "detached HEAD cannot be synchronized automatically"
    if result.has_upstream and result.upstream_ref != f"origin/{result.branch}":
        return False, "upstream must match origin and the current branch"
    if result.has_upstream and result.ahead > 0 and not result.upstream_sha:
        return False, "outgoing history has no verified upstream"
    if gitops.is_github_url(result.remote_url) and result.permission != "PUSH":
        return False, "GitHub push permission is not confirmed"
    if result.status == "DIVERGED":
        return False, "divergence"
    if result.status == "AUTH_FAIL":
        return False, "remote unreachable"
    if result.status == "NO_PERMISSION":
        return False, "no push permission"
    if result.status == "NO_REMOTE":
        return False, "no remote configured"
    if result.status in ("MISSING", "NOT_GIT", "QUARANTINED", "OUTSIDE_WORKSPACE"):
        return False, result.status.lower()
    return True, ""
