from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import gitops
from .journal import utcnow
from .scan import ScanResult, validate_result


@dataclass
class SyncResult:
    repo: str
    action: str = "skipped"          # pushed | clean | committed | skipped | blocked | failed
    before_sha: str = ""
    after_sha: str = ""
    reason: str = ""
    changed: list = field(default_factory=list)

    def to_dict(self):
        return {
            "repo": self.repo,
            "action": self.action,
            "before_sha": self.before_sha,
            "after_sha": self.after_sha,
            "reason": self.reason,
            "changed": self.changed,
        }


def _utc_ts():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _short(ref):
    return (ref or "").strip()[:7]


class SyncEngine:
    """Phase 4 — safe pull, commit, push. Never force, never rebase, never reset."""

    FORBIDDEN = ["reset", "--force", "--hard", "rebase", "clean"]

    def __init__(self, cfg, journal, log, run_id, trigger, interactive=False):
        self.cfg = cfg
        self.journal = journal
        self.log = log
        self.run_id = run_id
        self.trigger = trigger
        self.interactive = interactive
        self.commit_policy = cfg.get("commit_policy", {})
        self.push_cfg = cfg.get("push", {})
        self.push_timeout = int(self.push_cfg.get("timeout_seconds", 60))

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

    # -- Full sync (startup / manual sync) ------------------------------

    def run(self, scan_results, registry):
        results = []
        for scan in scan_results:
            entry = registry.get(scan.repo)
            results.append(self.sync_repo(scan, entry))
        return results

    def sync_repo(self, scan, entry):
        path = Path(entry.get("path", "")) if entry else None
        if not path or not path.is_dir():
            return SyncResult(scan.repo, action="blocked", reason="missing")
        try:
            resolved_path = path.resolve(strict=True)
        except OSError:
            return SyncResult(scan.repo, action="blocked", reason="repository path could not be resolved")
        if scan.repo_path and resolved_path != Path(scan.repo_path):
            return SyncResult(
                scan.repo, action="blocked",
                reason="registry repository path changed after scan",
            )
        workspace = getattr(getattr(self.cfg, "paths", None), "repos", None)
        if workspace is not None:
            try:
                resolved_path.relative_to(Path(workspace).resolve(strict=True))
            except (OSError, ValueError):
                return SyncResult(
                    scan.repo, action="blocked",
                    reason="repository path is outside the managed workspace",
                )

        ok, reason = validate_result(scan, self.cfg)
        if not ok:
            return SyncResult(scan.repo, action="blocked", reason=reason)

        auto_commit = bool((entry or {}).get("auto_commit", self.commit_policy.get("auto_commit", False)))
        if scan.dirty and auto_commit:
            reason = "automatic commit blocked: staged-content validation is not implemented"
            self._j("sync", "blocked", {"reason": reason}, repo=scan.repo)
            return SyncResult(scan.repo, action="blocked", reason=reason)
        if scan.dirty:
            reason = "dirty, auto_commit off"
            self._j("sync", "skipped", {"reason": reason}, repo=scan.repo)
            return SyncResult(scan.repo, action="skipped", reason=reason)
        if self.push_cfg.get("push_all_branches", False):
            reason = "push-all-branches blocked: every branch requires independent validation"
            self._j("sync", "blocked", {"reason": reason}, repo=scan.repo)
            return SyncResult(scan.repo, action="blocked", reason=reason)

        return self._perform(path, scan, auto_commit)

    def _perform(self, path, scan, auto_commit):
        result = SyncResult(scan.repo)
        result.before_sha = scan.head_sha

        if scan.has_upstream and scan.upstream_ref != f"origin/{scan.branch}":
            result.action = "blocked"
            result.reason = "upstream must match origin and the current branch"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        # Revalidate the exact state that was scanned before doing any mutation.
        current_head = gitops.run_git(["rev-parse", "HEAD"], cwd=path, timeout=15)
        current_branch = gitops.run_git(["symbolic-ref", "--short", "HEAD"], cwd=path, timeout=15)
        current_remote = gitops.run_git(["remote", "get-url", "origin"], cwd=path, timeout=15)
        current_status = gitops.run_git(["status", "--porcelain"], cwd=path, timeout=20)
        current_upstream_ref = (
            gitops.run_git(["rev-parse", "--abbrev-ref", "@{u}"], cwd=path, timeout=15)
            if scan.has_upstream else None
        )
        initial_checks = [current_head, current_branch, current_remote, current_status]
        if current_upstream_ref is not None:
            initial_checks.append(current_upstream_ref)
        if any(item.returncode != 0 or item.stdout_truncated for item in initial_checks):
            result.action = "blocked"
            result.reason = "repository state could not be revalidated"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result
        if (
            current_head.stdout.strip() != scan.head_sha
            or current_branch.stdout.strip() != scan.branch
            or gitops.sanitize_remote_url(current_remote.stdout.strip()) != scan.remote_url
            or current_status.stdout.strip()
            or (
                current_upstream_ref is not None
                and current_upstream_ref.stdout.strip() != scan.upstream_ref
            )
        ):
            result.action = "blocked"
            result.reason = "repository changed after scan; a fresh scan is required"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        if scan.ahead > 0 and (not scan.has_upstream or not scan.upstream_sha):
            result.action = "blocked"
            result.reason = "outgoing history has no verified upstream"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        fetch = gitops.run_git(["fetch", "origin"], cwd=path, timeout=self.push_timeout)
        if fetch.returncode != 0:
            result.action = "failed"
            result.reason = "fetch failed: " + (fetch.stderr or "").strip()[:100]
            self._j("sync", "failed", {"action": "fetch", "error": result.reason}, repo=scan.repo)
            return result

        upstream_ref_after = gitops.run_git(
            ["rev-parse", "--abbrev-ref", "@{u}"], cwd=path, timeout=15
        )
        if (
            upstream_ref_after.returncode != 0
            or upstream_ref_after.stdout_truncated
            or upstream_ref_after.stdout.strip() != scan.upstream_ref
        ):
            result.action = "blocked"
            result.reason = "upstream changed after scan; a fresh scan is required"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        upstream_after = gitops.run_git(["rev-parse", "--verify", "@{u}"], cwd=path, timeout=15)
        if upstream_after.returncode != 0:
            result.action = "skipped"
            result.reason = "no upstream configured"
            self._j("sync", "skipped", {"reason": result.reason}, repo=scan.repo)
            return result
        if scan.upstream_sha and upstream_after.stdout.strip() != scan.upstream_sha:
            result.action = "skipped"
            result.reason = "remote changed after scan; rescan required"
            self._j("sync", "skipped", {"reason": result.reason}, repo=scan.repo)
            return result

        ff = gitops.run_git(["merge", "--ff-only", "@{u}"], cwd=path, timeout=self.push_timeout)
        if ff.returncode != 0:
            result.action = "blocked"
            result.reason = "divergence (fast-forward failed)"
            self._j("sync", "blocked", {"action": "pull", "error": (ff.stderr or "").strip()[:120]}, repo=scan.repo)
            return result

        head_after_merge = gitops.run_git(["rev-parse", "HEAD"], cwd=path, timeout=15)
        branch_after_merge = gitops.run_git(["symbolic-ref", "--short", "HEAD"], cwd=path, timeout=15)
        status_after_merge = gitops.run_git(["status", "--porcelain"], cwd=path, timeout=20)
        if any(item.returncode != 0 or item.stdout_truncated for item in (
            head_after_merge, branch_after_merge, status_after_merge
        )):
            result.action = "blocked"
            result.reason = "repository state could not be verified after fast-forward"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result
        result.after_sha = head_after_merge.stdout.strip()
        if result.after_sha != scan.head_sha:
            result.action = "skipped"
            result.reason = "fast-forward pull completed; rescan required before push"
            self._j(
                "sync", "skipped",
                {"reason": result.reason, "before": scan.head_sha, "after": result.after_sha},
                repo=scan.repo,
            )
            return result
        if (
            branch_after_merge.stdout.strip() != scan.branch
            or status_after_merge.stdout.strip()
        ):
            result.action = "skipped"
            result.reason = "repository changed during fetch; rescan required"
            self._j("sync", "skipped", {"reason": result.reason, "after": result.after_sha}, repo=scan.repo)
            return result

        counts = gitops.run_git(
            ["rev-list", "--left-right", "--count", "@{u}...HEAD"],
            cwd=path,
            timeout=30,
        )
        if counts.returncode != 0 or counts.stdout_truncated:
            result.action = "blocked"
            result.reason = "ahead/behind state could not be verified"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result
        try:
            behind, ahead = (counts.stdout or "").split()
            behind, ahead = int(behind), int(ahead)
        except ValueError:
            result.action = "blocked"
            result.reason = "ahead/behind output was malformed"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        if ahead <= 0:
            result.action = "clean"
            result.reason = "up to date"
            result.after_sha = scan.head_sha
            self._j("sync", "clean", repo=scan.repo)
            return result
        if ahead != scan.ahead or behind != scan.behind:
            result.action = "skipped"
            result.reason = "commit graph changed after scan; rescan required"
            self._j("sync", "skipped", {"reason": result.reason}, repo=scan.repo)
            return result

        # Re-check the mutable worktree and remote configuration at the last
        # possible point before pushing. The global URGithub lock does not
        # prevent a user or another Git client from changing this repository.
        final_head = gitops.run_git(["rev-parse", "HEAD"], cwd=path, timeout=15)
        final_branch = gitops.run_git(["symbolic-ref", "--short", "HEAD"], cwd=path, timeout=15)
        final_remote = gitops.run_git(["remote", "get-url", "origin"], cwd=path, timeout=15)
        final_status = gitops.run_git(["status", "--porcelain"], cwd=path, timeout=20)
        final_upstream_ref = gitops.run_git(
            ["rev-parse", "--abbrev-ref", "@{u}"], cwd=path, timeout=15
        )
        final_upstream = gitops.run_git(["rev-parse", "--verify", "@{u}"], cwd=path, timeout=15)
        final_checks = (
            final_head, final_branch, final_remote, final_status,
            final_upstream_ref, final_upstream,
        )
        if any(item.returncode != 0 or item.stdout_truncated for item in final_checks):
            result.action = "blocked"
            result.reason = "repository state could not be revalidated immediately before push"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result
        if (
            final_head.stdout.strip() != scan.head_sha
            or final_branch.stdout.strip() != scan.branch
            or gitops.sanitize_remote_url(final_remote.stdout.strip()) != scan.remote_url
            or final_status.stdout.strip()
            or final_upstream_ref.stdout.strip() != scan.upstream_ref
            or (scan.upstream_sha and final_upstream.stdout.strip() != scan.upstream_sha)
        ):
            result.action = "blocked"
            result.reason = "repository or remote changed immediately before push; a fresh scan is required"
            self._j("sync", "blocked", {"reason": result.reason}, repo=scan.repo)
            return result

        push = self._push(path, scan.head_sha, scan.branch)
        result.after_sha = scan.head_sha if push == "ok" else ""
        if push == "ok":
            result.action = "pushed"
            result.reason = ""
            result.changed = self._changed_files(path, scan.branch)
            self._j(
                "sync",
                "pushed",
                {"before": result.before_sha, "after": result.after_sha,
                 "pushed_sha": scan.head_sha, "files": len(result.changed)},
                repo=scan.repo,
            )
        else:
            result.action = "failed"
            result.reason = "push failed or could not be verified: " + push
            self._j("sync", "failed", {"action": "push", "error": push}, repo=scan.repo)
        return result

    def _push(self, path, commit_sha, branch):
        check = gitops.run_git(["check-ref-format", "--branch", branch], cwd=path, timeout=15)
        if check.returncode != 0:
            return "refusing invalid branch name"
        args = ["push", "origin", f"{commit_sha}:refs/heads/{branch}"]
        if any(token in args for token in self.FORBIDDEN):
            return "refusing unsafe push arguments"
        push = gitops.run_git(args, cwd=path, timeout=self.push_timeout)

        # Always reconcile the remote after an attempted push. A network
        # timeout/non-zero exit may happen after the remote accepted the ref.
        verify = gitops.run_git(
            ["ls-remote", "origin", f"refs/heads/{branch}"],
            cwd=path,
            timeout=self.push_timeout,
        )
        if verify.returncode != 0 or verify.stdout_truncated:
            if push.returncode != 0:
                return "push outcome uncertain; remote ref could not be verified"
            return "push completed but remote ref verification failed"

        fields = verify.stdout.strip().split()
        if len(fields) == 2 and fields[0] == commit_sha and fields[1] == f"refs/heads/{branch}":
            return "ok"
        if push.returncode != 0:
            return "push failed and remote ref does not contain the validated commit"
        return "remote ref does not match the validated commit"

    def _changed_files(self, path, branch):
        log = gitops.run_git(["log", "-1", "--name-status", "--format="], cwd=path, timeout=30)
        files = []
        for line in (log.stdout or "").splitlines():
            parts = line.split("\t")
            if len(parts) == 2:
                status = parts[0][0]
                files.append({"status": status, "path": parts[1]})
        return files

    # -- Quick push (shutdown) ------------------------------------------

    def quick_push(self, name, entry, timeout_seconds):
        """Legacy shutdown hook: deliberately disabled until it can validate.

        A registry entry and a short timeout are not authorization to publish
        HEAD. The safe shutdown path currently records a skip; a future version
        may push only an exact commit covered by a fresh, complete scan.
        """
        result = SyncResult(
            name,
            action="skipped",
            reason="shutdown push skipped: fresh security validation is not available",
        )
        self._j(
            "quick_push",
            "skipped",
            {"reason": result.reason, "timeout_seconds": int(timeout_seconds)},
            repo=name,
        )
        return result
