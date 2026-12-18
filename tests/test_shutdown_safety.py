import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from urgithub_core.sync import SyncEngine


class ShutdownSafetyTests(unittest.TestCase):
    def test_quick_push_never_pushes_without_a_fresh_validation_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            repo.mkdir()
            (repo / ".git").mkdir()

            engine = SyncEngine(
                cfg=Mock(),
                journal=Mock(),
                log=Mock(),
                run_id="test-run",
                trigger="shutdown",
            )

            with patch("urgithub_core.sync.gitops.run_git") as run_git:
                result = engine.quick_push("demo", {"path": str(repo)}, 1)

            self.assertEqual(result.action, "skipped")
            self.assertIn("validation", result.reason.lower())
            run_git.assert_not_called()


if __name__ == "__main__":
    unittest.main()
