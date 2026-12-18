import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from urgithub_core import runner


class FakePaths:
    def __init__(self):
        self.run_lock = Path("unused-run.lock")
        self.journal = Path("unused-journal.jsonl")
        self.base_location = Path(".")

    def ensure_all(self):
        pass


class FakeConfig:
    registered = True
    load_error = None

    def __init__(self):
        self.paths = FakePaths()


class RunnerLifecycleTests(unittest.TestCase):
    def test_shutdown_safe_skip_does_not_call_git_or_gh(self):
        cfg = FakeConfig()
        journal = Mock()
        journal.open_run.return_value = "run-shutdown"
        lock = Mock()
        lock.acquire.return_value = True
        with patch.object(runner.Config, "load", return_value=cfg), \
             patch.object(runner, "setup_logging", return_value=Mock()), \
             patch.object(runner, "Journal", return_value=journal), \
             patch.object(runner, "RunLock", return_value=lock), \
             patch.object(runner.gitops, "run_git", side_effect=AssertionError("git must not run")), \
             patch.object(runner.gitops, "run_gh", side_effect=AssertionError("gh must not run")), \
             patch.object(runner, "_run_pipeline", return_value="partial"):
            result = runner.run_trigger("shutdown")

        self.assertEqual(result, 0)
        journal.close_run.assert_called_once_with("run-shutdown", "shutdown", "partial")
        lock.release.assert_called_once()

    def test_preflight_failure_closes_run_and_releases_lock(self):
        cfg = FakeConfig()
        journal = Mock()
        journal.open_run.return_value = "run-123"
        lock = Mock()
        lock.acquire.return_value = True

        with patch.object(runner.Config, "load", return_value=cfg), \
             patch.object(runner, "setup_logging", return_value=Mock()), \
             patch.object(runner, "Journal", return_value=journal), \
             patch.object(runner, "RunLock", return_value=lock), \
             patch.object(runner, "_light_env_check", return_value=(False, True, True)):
            result = runner.run_trigger("manual")

        self.assertEqual(result, 1)
        journal.close_run.assert_called_once_with("run-123", "manual", "failed")
        lock.release.assert_called_once()


if __name__ == "__main__":
    unittest.main()
