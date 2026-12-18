import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from urgithub_core import runner, scheduler
from urgithub_core.gui import open_path
from urgithub_core.scan import ScanResult, Scanner, validate_result


def git(path, *args):
    return subprocess.run(
        ["git", *args], cwd=path, check=True,
        capture_output=True, text=True,
    ).stdout.strip()


class LogicRegressionTests(unittest.TestCase):
    def test_scheduler_platform_detection_is_defined(self):
        self.assertEqual(scheduler._is_windows(), os.name == "nt")

    def test_scan_outside_managed_workspace_is_incomplete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            outside = root / "outside"
            workspace.mkdir()
            outside.mkdir()
            (outside / ".git").mkdir()

            class ConfigWithWorkspace(dict):
                paths = SimpleNamespace(repos=workspace)

            scanner = Scanner(
                ConfigWithWorkspace({
                    "security": {"patterns": [], "content_patterns": []},
                    "limits": {},
                }),
                journal=Mock(), log=Mock(), run_id="test", trigger="test",
            )
            result = scanner.scan_repo("outside", {"path": str(outside), "status": "active"})
            self.assertEqual(result.status, "OUTSIDE_WORKSPACE")
            self.assertFalse(result.scan_complete)

    def test_sync_blocks_when_registry_path_differs_from_scanned_path(self):
        from urgithub_core.sync import SyncEngine

        with tempfile.TemporaryDirectory() as temp:
            engine = SyncEngine(
                cfg={"security": {}, "limits": {}, "commit_policy": {}, "push": {}},
                journal=Mock(), log=Mock(), run_id="test", trigger="test",
            )
            scan = ScanResult("demo", repo_path="/different/repository", status="READY")
            with patch.object(engine, "_perform") as perform:
                result = engine.sync_repo(scan, {"path": temp, "auto_commit": False})
            self.assertEqual(result.action, "blocked")
            self.assertIn("path changed", result.reason)
            perform.assert_not_called()

    def test_manual_scan_with_incomplete_coverage_is_not_clean(self):
        result = ScanResult("demo", scan_complete=False, status="INCOMPLETE")
        self.assertEqual(runner._scan_outcome([result]), "partial")

    def test_manual_scan_with_secret_findings_is_not_clean(self):
        result = ScanResult("demo", secrets=[".env"], status="READY")
        self.assertEqual(runner._scan_outcome([result]), "partial")

    def test_manual_scan_without_findings_is_successful_not_sync_clean(self):
        result = ScanResult("demo", scan_complete=True, history_scan_complete=True, status="READY")
        self.assertEqual(runner._scan_outcome([result]), "ok")

    def test_binary_outgoing_blob_makes_history_incomplete(self):
        from urgithub_core.scan import Scanner, ScanResult

        scanner = object.__new__(Scanner)
        scanner.allow_files = []
        scanner.patterns = []
        scanner.content_patterns = [r"secret"]
        scanner.max_file_bytes = 1024 * 1024
        scanner.max_scan_bytes = 1024 * 1024
        result = ScanResult("demo")
        binary = SimpleNamespace(
            returncode=0, stdout="\x89PNG\x00binary", stderr="", stdout_truncated=False
        )
        responses = [
            SimpleNamespace(returncode=0, stdout="a" * 40 + "\n", stderr="", stdout_truncated=False),
            SimpleNamespace(returncode=0, stdout="A\x00image.png\x00", stderr="", stdout_truncated=False),
            SimpleNamespace(returncode=0, stdout="blob\n", stderr="", stdout_truncated=False),
            SimpleNamespace(returncode=0, stdout="12\n", stderr="", stdout_truncated=False),
            binary,
        ]
        with patch("urgithub_core.scan.gitops.run_git", side_effect=responses):
            scanner._scan_outgoing_history(Path("."), "u" * 40, "h" * 40, result)

        self.assertFalse(result.history_scan_complete)
        self.assertTrue(any("binary outgoing blob" in item for item in result.history_warnings))

    def test_outgoing_history_wall_clock_budget_fails_closed(self):
        cfg = {
            "security": {
                "patterns": [],
                "content_patterns": ["SECRET_VALUE"],
                "allow_files": [],
                "max_scan_bytes": 4096,
                "max_total_scan_bytes": 8192,
            },
            "limits": {"max_file_mb": 1, "warn_file_mb": 1},
        }
        scanner = Scanner(cfg, journal=Mock(), log=Mock(), run_id="test", trigger="test")
        result = ScanResult("demo")
        with patch("urgithub_core.scan.time.monotonic", side_effect=[0.0, 121.0]), \
             patch("urgithub_core.scan.gitops.run_git") as run_git:
            scanner._scan_outgoing_history(Path("."), "a" * 40, "b" * 40, result)
        self.assertFalse(result.history_scan_complete)
        self.assertIn("time budget", result.history_warnings[0])
        run_git.assert_not_called()

    def test_pipeline_failure_returns_nonzero_exit_code(self):
        cfg = SimpleNamespace(
            registered=True,
            load_error=None,
            paths=SimpleNamespace(
                run_lock=Path("unused-run.lock"),
                journal=Path("unused-journal.jsonl"),
                base_location=Path("."),
                ensure_all=lambda: None,
            ),
        )
        journal = Mock()
        journal.open_run.return_value = "failed-run"
        lock = Mock()
        lock.acquire.return_value = True
        with patch.object(runner.Config, "load", return_value=cfg), \
             patch.object(runner, "setup_logging", return_value=Mock()), \
             patch.object(runner, "Journal", return_value=journal), \
             patch.object(runner, "RunLock", return_value=lock), \
             patch.object(runner, "_light_env_check", return_value=(True, True, True)), \
             patch.object(runner, "_run_pipeline", return_value="failed"):
            result = runner.run_trigger("manual")
        self.assertNotEqual(result, 0)
        journal.close_run.assert_called_once_with("failed-run", "manual", "failed")
        lock.release.assert_called_once()

    def test_oversized_outgoing_blob_makes_history_incomplete_even_if_size_block_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            remote = root / "remote.git"
            repo.mkdir()
            git(root, "init", "--bare", "--initial-branch=main", str(remote))
            git(repo, "init", "--initial-branch=main")
            git(repo, "config", "user.name", "URGithub Test")
            git(repo, "config", "user.email", "urgithub-test@example.invalid")
            (repo / "README.md").write_text("baseline\n", encoding="utf-8")
            git(repo, "add", "README.md")
            git(repo, "commit", "-m", "baseline")
            git(repo, "remote", "add", "origin", str(remote))
            git(repo, "push", "-u", "origin", "main")
            base_sha = git(repo, "rev-parse", "HEAD")

            (repo / "large.bin").write_bytes(b"A" * (1024 * 1024 + 1))
            git(repo, "add", "large.bin")
            git(repo, "commit", "-m", "add large file")
            head_sha = git(repo, "rev-parse", "HEAD")

            cfg = {
                "github_owner": "auto",
                "environment_snapshot": {},
                "security": {
                    "patterns": [],
                    "content_patterns": ["SECRET_VALUE"],
                    "allow_files": [],
                    "max_scan_bytes": 4096,
                    "max_total_scan_bytes": 8 * 1024 * 1024,
                },
                "limits": {
                    "max_file_mb": 1,
                    "warn_file_mb": 1,
                    "block_on_oversize": False,
                },
            }
            scanner = Scanner(cfg, journal=Mock(), log=Mock(), run_id="test", trigger="test")
            result = ScanResult("demo")
            scanner._scan_outgoing_history(repo, base_sha, head_sha, result)

            self.assertFalse(result.history_scan_complete)
            ok, reason = validate_result(result, cfg)
            self.assertFalse(ok)
            self.assertIn("incomplete", reason)

    def test_open_path_uses_platform_adapter(self):
        with patch("urgithub_core.gui.subprocess.Popen") as popen:
            open_path("/tmp/urgithub-report.html", platform="linux")
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["xdg-open", "/tmp/urgithub-report.html"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)

    def test_push_transport_error_is_reconciled_against_remote_ref(self):
        from urgithub_core.sync import SyncEngine

        engine = SyncEngine(
            cfg={"push": {"timeout_seconds": 1}},
            journal=Mock(), log=Mock(), run_id="test", trigger="test",
        )
        sha = "a" * 40
        success = SimpleNamespace(returncode=0, stdout="", stderr="", stdout_truncated=False)
        transport_error = SimpleNamespace(returncode=124, stdout="", stderr="timeout", stdout_truncated=False)
        remote_has_sha = SimpleNamespace(
            returncode=0,
            stdout=f"{sha}\trefs/heads/main\n",
            stderr="",
            stdout_truncated=False,
        )
        with patch("urgithub_core.sync.gitops.run_git", side_effect=[
            success, transport_error, remote_has_sha
        ]):
            result = engine._push(Path("."), sha, "main")
        self.assertEqual(result, "ok")

    def test_push_transport_error_without_remote_verification_is_uncertain(self):
        from urgithub_core.sync import SyncEngine

        engine = SyncEngine(
            cfg={"push": {"timeout_seconds": 1}},
            journal=Mock(), log=Mock(), run_id="test", trigger="test",
        )
        success = SimpleNamespace(returncode=0, stdout="", stderr="", stdout_truncated=False)
        transport_error = SimpleNamespace(returncode=124, stdout="", stderr="timeout", stdout_truncated=False)
        verify_error = SimpleNamespace(returncode=124, stdout="", stderr="timeout", stdout_truncated=False)
        with patch("urgithub_core.sync.gitops.run_git", side_effect=[
            success, transport_error, verify_error
        ]):
            result = engine._push(Path("."), "b" * 40, "main")
        self.assertIn("uncertain", result)

    def test_head_change_at_final_gate_blocks_before_push(self):
        from urgithub_core.sync import SyncEngine

        engine = SyncEngine(
            cfg={"push": {"timeout_seconds": 1}},
            journal=Mock(), log=Mock(), run_id="test", trigger="test",
        )
        sha = "a" * 40
        upstream = "b" * 40
        ok = lambda value="": SimpleNamespace(
            returncode=0, stdout=value, stderr="", stdout_truncated=False
        )
        changed = "c" * 40
        with patch("urgithub_core.sync.gitops.run_git", side_effect=[
            ok(sha), ok("main"), ok("https://github.com/example/repo.git"), ok(""),
            ok("origin/main"),
            ok(""), ok("origin/main"), ok(upstream), ok(""),
            ok(sha), ok("main"), ok(""),
            ok("0 1"),
            ok(changed), ok("main"), ok("https://github.com/example/repo.git"),
            ok(""), ok("origin/main"), ok(upstream),
        ]):
            with patch.object(engine, "_push") as push:
                result = engine._perform(
                    Path("."),
                    ScanResult(
                        "demo", branch="main", head_sha=sha,
                        remote_url="https://github.com/example/repo.git",
                        upstream_sha=upstream, upstream_ref="origin/main", has_upstream=True,
                        ahead=1, behind=0, status="READY",
                    ),
                    False,
                )
        self.assertEqual(result.action, "blocked")
        self.assertIn("immediately before push", result.reason)
        push.assert_not_called()


if __name__ == "__main__":
    unittest.main()
