import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from urgithub_core.scan import ScanResult
from urgithub_core.sync import SyncEngine


class PushSafetyGateTests(unittest.TestCase):
    def make_engine(self):
        return SyncEngine(
            cfg={"security": {}, "limits": {}, "commit_policy": {}, "push": {}},
            journal=Mock(),
            log=Mock(),
            run_id="test-run",
            trigger="manual_sync",
        )

    def test_incomplete_history_scan_is_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            engine = self.make_engine()
            scan = ScanResult(
                "demo",
                branch="main",
                head_sha="a" * 40,
                ahead=1,
                history_scan_complete=False,
                status="INCOMPLETE",
            )
            with patch.object(engine, "_perform") as perform:
                result = engine.sync_repo(scan, {"path": temp, "auto_commit": False})
            self.assertEqual(result.action, "blocked")
            self.assertIn("incomplete", result.reason)
            perform.assert_not_called()

    def test_auto_commit_is_blocked_until_staged_content_validation_exists(self):
        with tempfile.TemporaryDirectory() as temp:
            engine = self.make_engine()
            scan = ScanResult("demo", dirty=True, status="DIRTY")
            with patch.object(engine, "_perform") as perform:
                result = engine.sync_repo(scan, {"path": temp, "auto_commit": True})
            self.assertEqual(result.action, "blocked")
            self.assertIn("staged-content validation", result.reason)
            perform.assert_not_called()


if __name__ == "__main__":
    unittest.main()
