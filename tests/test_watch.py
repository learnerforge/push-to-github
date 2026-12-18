import tempfile
import unittest
from pathlib import Path

from urgithub_core.watch import _changed, _snapshot


class BoundedWatcherTests(unittest.TestCase):
    def test_snapshot_skips_hidden_trees_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "visible.txt").write_text("visible", encoding="utf-8")
            hidden = root / ".git"
            hidden.mkdir()
            (hidden / "config").write_text("ignored", encoding="utf-8")
            link_target = root / "outside.txt"
            link_target.write_text("outside", encoding="utf-8")
            try:
                (root / "linked.txt").symlink_to(link_target)
            except (OSError, NotImplementedError):
                pass

            snapshot = _snapshot(root)

        self.assertTrue(snapshot.complete, snapshot.warnings)
        self.assertIn("visible.txt", snapshot.entries)
        self.assertNotIn(".git/config", snapshot.entries)
        self.assertNotIn("linked.txt", snapshot.entries)

    def test_file_budget_marks_snapshot_incomplete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for index in range(4):
                (root / f"{index}.txt").write_text("x", encoding="utf-8")
            snapshot = _snapshot(root, max_files=2)

        self.assertFalse(snapshot.complete)
        self.assertIn("watcher file budget exceeded", snapshot.warnings)

    def test_incomplete_snapshot_never_reports_a_change(self):
        before = _snapshot("/path/that/does/not/exist")
        after = type(before)(entries={"file": (1, 1)}, complete=False)
        self.assertFalse(_changed(before, after))

    def test_snapshot_detects_file_content_metadata_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            file_path = root / "data.txt"
            file_path.write_text("one", encoding="utf-8")
            before = _snapshot(root)
            file_path.write_text("a longer value", encoding="utf-8")
            after = _snapshot(root)

        self.assertTrue(_changed(before, after))


if __name__ == "__main__":
    unittest.main()
