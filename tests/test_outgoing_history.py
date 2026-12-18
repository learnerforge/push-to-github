import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from urgithub_core.scan import ScanResult, Scanner, validate_result
from urgithub_core.sync import SyncEngine


def git(path, *args):
    return subprocess.run(
        ["git", *args],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class OutgoingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.repo = root / "repo"
        self.remote = root / "remote.git"
        self.repo.mkdir()
        git(root, "init", "--bare", "--initial-branch=main", str(self.remote))
        git(self.repo, "init", "--initial-branch=main")
        git(self.repo, "config", "user.name", "URGithub Test")
        git(self.repo, "config", "user.email", "urgithub-test@example.invalid")
        (self.repo / "README.md").write_text("safe baseline\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "baseline")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "-u", "origin", "main")
        self.base_sha = git(self.repo, "rev-parse", "origin/main")

    def tearDown(self):
        self.temp.cleanup()

    def config(self):
        return {
            "github_owner": "auto",
            "environment_snapshot": {},
            "security": {
                "patterns": [],
                "content_patterns": ["VERY_SECRET_VALUE"],
                "allow_files": [],
                "max_scan_bytes": 4096,
                "block_on_secrets": True,
            },
            "limits": {
                "max_file_mb": 100,
                "warn_file_mb": 50,
                "block_on_oversize": True,
            },
            "commit_policy": {"auto_commit": False},
            "push": {"timeout_seconds": 30, "push_all_branches": False},
        }

    def scanner(self, cfg=None):
        return Scanner(cfg or self.config(), journal=Mock(), log=Mock(), run_id="test", trigger="test")

    def test_secret_in_intermediate_commit_is_found_even_if_later_deleted(self):
        (self.repo / "credential.txt").write_text(
            "temporary=VERY_SECRET_VALUE\n", encoding="utf-8"
        )
        git(self.repo, "add", "credential.txt")
        git(self.repo, "commit", "-m", "add temporary credential")
        (self.repo / "credential.txt").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "remove temporary credential")
        head = git(self.repo, "rev-parse", "HEAD")

        result = ScanResult("demo")
        self.scanner()._scan_outgoing_history(self.repo, self.base_sha, head, result)

        self.assertTrue(result.history_scan_complete, result.history_warnings)
        self.assertTrue(any(
            item["file"] == "credential.txt" and item["kind"] == "content"
            for item in result.history_findings
        ))
        ok, reason = validate_result(result, self.config())
        self.assertFalse(ok)
        self.assertIn("secrets", reason)

    def test_safe_outgoing_commit_is_scanned_completely(self):
        with (self.repo / "README.md").open("a", encoding="utf-8") as handle:
            handle.write("ordinary documentation\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "update docs")
        head = git(self.repo, "rev-parse", "HEAD")

        result = ScanResult("demo")
        self.scanner()._scan_outgoing_history(self.repo, self.base_sha, head, result)

        self.assertTrue(result.history_scan_complete, result.history_warnings)
        self.assertEqual(result.history_findings, [])
        self.assertGreater(result.history_commits_scanned, 0)

    def test_sync_pushes_only_the_exact_commit_that_was_scanned(self):
        with (self.repo / "README.md").open("a", encoding="utf-8") as handle:
            handle.write("validated change\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "validated change")
        expected_sha = git(self.repo, "rev-parse", "HEAD")

        cfg = self.config()
        scan = self.scanner(cfg).scan_repo(
            "demo", {"path": str(self.repo), "status": "active"}
        )
        self.assertTrue(scan.history_scan_complete, scan.history_warnings)
        self.assertEqual(scan.head_sha, expected_sha)
        self.assertEqual(scan.ahead, 1)

        engine = SyncEngine(cfg, journal=Mock(), log=Mock(), run_id="test", trigger="test")
        result = engine.sync_repo(scan, {"path": str(self.repo), "auto_commit": False})

        self.assertEqual(result.action, "pushed", result.reason)
        self.assertEqual(result.after_sha, expected_sha)
        remote_sha = subprocess.run(
            ["git", "--git-dir", str(self.remote), "rev-parse", "refs/heads/main"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        self.assertEqual(remote_sha, expected_sha)

    def test_fast_forward_pull_is_reported_with_new_head_sha(self):
        root = self.repo.parent
        other = root / "other-clone"
        git(root, "clone", str(self.remote), str(other))
        git(other, "config", "user.name", "URGithub Test")
        git(other, "config", "user.email", "urgithub-test@example.invalid")
        with (other / "README.md").open("a", encoding="utf-8") as handle:
            handle.write("remote update\n")
        git(other, "add", "README.md")
        git(other, "commit", "-m", "remote update")
        git(other, "push", "origin", "main")
        remote_head = git(other, "rev-parse", "HEAD")
        git(self.repo, "fetch", "origin")

        cfg = self.config()
        scan = self.scanner(cfg).scan_repo(
            "demo", {"path": str(self.repo), "status": "active"}
        )
        self.assertEqual(scan.ahead, 0)
        self.assertGreater(scan.behind, 0)

        engine = SyncEngine(cfg, journal=Mock(), log=Mock(), run_id="test", trigger="test")
        result = engine.sync_repo(scan, {"path": str(self.repo), "auto_commit": False})

        self.assertEqual(result.action, "skipped")
        self.assertIn("fast-forward pull completed", result.reason)
        self.assertEqual(result.after_sha, remote_head)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), remote_head)

    def test_head_change_after_scan_blocks_push(self):
        with (self.repo / "README.md").open("a", encoding="utf-8") as handle:
            handle.write("first validated change\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "first change")

        cfg = self.config()
        scan = self.scanner(cfg).scan_repo(
            "demo", {"path": str(self.repo), "status": "active"}
        )
        with (self.repo / "README.md").open("a", encoding="utf-8") as handle:
            handle.write("changed after scan\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "post-scan change")

        engine = SyncEngine(cfg, journal=Mock(), log=Mock(), run_id="test", trigger="test")
        result = engine.sync_repo(scan, {"path": str(self.repo), "auto_commit": False})
        self.assertEqual(result.action, "blocked")
        self.assertIn("changed after scan", result.reason)

    def test_unknown_github_push_permission_blocks_mutation(self):
        result = ScanResult(
            "demo",
            remote_url="https://github.com/example/repo.git",
            remote_configured=True,
            remote_reachable=True,
            permission="UNKNOWN",
            status="READY",
        )
        ok, reason = validate_result(result, self.config())
        self.assertFalse(ok)
        self.assertIn("permission", reason)

    def test_incomplete_history_validation_blocks_sync(self):
        result = ScanResult("demo", history_scan_complete=False, status="INCOMPLETE")
        ok, reason = validate_result(result, {"security": {}, "limits": {}})
        self.assertFalse(ok)
        self.assertEqual(reason, "security scan incomplete")


if __name__ == "__main__":
    unittest.main()
