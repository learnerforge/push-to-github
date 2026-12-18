import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from urgithub_core import scheduler


class ShutdownTaskSafetyTests(unittest.TestCase):
    def test_schedule_install_never_creates_shutdown_task(self):
        with tempfile.TemporaryDirectory() as temp:
            cfg = Mock()
            cfg.paths = SimpleNamespace(run=Path(temp))
            values = {
                "triggers": {
                    "startup": False,
                    "shutdown": True,
                    "every_hours": 0,
                    "every_minutes": 0,
                    "at_time": None,
                }
            }
            cfg.get.side_effect = lambda key, default=None: values.get(key, default)
            log = Mock()
            with patch.object(scheduler, "_is_windows", return_value=True), \
                 patch.object(scheduler, "deploy_launchers"), \
                 patch.object(scheduler, "_remove_shutdown_task", return_value={"rc": 0}) as remove, \
                 patch.object(scheduler, "_create_shutdown") as create:
                result = scheduler.install(cfg, log)

        self.assertTrue(result)
        remove.assert_called_once()
        create.assert_not_called()

    def test_legacy_shutdown_task_missing_is_treated_as_removed(self):
        log = Mock()
        missing = SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="ERROR: The system cannot find the file specified.",
        )
        with patch.object(scheduler, "_run_schtasks", return_value=missing):
            result = scheduler._remove_shutdown_task(log)
        self.assertEqual(result["rc"], 0)

    def test_shutdown_task_access_denied_is_not_reported_as_removed(self):
        log = Mock()
        denied = SimpleNamespace(returncode=1, stdout="", stderr="Access is denied.")
        with patch.object(scheduler, "_run_schtasks", return_value=denied):
            result = scheduler._remove_shutdown_task(log)
        self.assertEqual(result["rc"], 1)

    def test_install_refuses_windows_scheduler_on_other_platforms(self):
        cfg = Mock()
        log = Mock()
        with patch.object(scheduler, "_is_windows", return_value=False), \
             patch.object(scheduler, "deploy_launchers") as deploy:
            self.assertFalse(scheduler.install(cfg, log))
        deploy.assert_not_called()

    def test_elevated_shutdown_install_is_disabled(self):
        self.assertFalse(scheduler.elevate_shutdown(None, Mock()))


if __name__ == "__main__":
    unittest.main()
