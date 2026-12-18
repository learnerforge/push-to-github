import queue
import tempfile
import unittest
from pathlib import Path

from urgithub_core.gui import ControlCenter
from urgithub_core.journal import Journal


class BoundedJournalAndGuiTests(unittest.TestCase):
    def test_journal_tail_is_limited_by_bytes_and_lines(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "journal.jsonl"
            journal = Journal(path)
            for index in range(1000):
                journal.write({
                    "ts": "2026-12-18T00:00:00Z",
                    "run_id": str(index),
                    "phase": "run-end",
                    "outcome": "clean",
                    "detail": {"padding": "x" * 40},
                })
            tail = journal.tail_lines(max_bytes=2048, max_lines=7)

        self.assertLessEqual(len(tail), 7)
        self.assertTrue(tail[-1].find('"run_id": "999"') >= 0)
        self.assertLessEqual(sum(len(line.encode("utf-8")) + 1 for line in tail), 2048)

    def test_journal_tail_handles_missing_file(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp) / "missing.jsonl")
            self.assertEqual(journal.tail_lines(), [])

    def test_gui_log_events_are_dropped_when_bounded_queue_is_full(self):
        control = ControlCenter.__new__(ControlCenter)
        control._ui_queue = queue.Queue(maxsize=1)

        def callback():
            pass

        def _append_log(line):
            pass

        self.assertTrue(control._ui(callback))
        self.assertFalse(control._ui(_append_log, "overflow"))
        self.assertEqual(control._ui_queue.qsize(), 1)

    def test_gui_critical_events_do_not_grow_queue_without_bound(self):
        control = ControlCenter.__new__(ControlCenter)
        control._ui_queue = queue.Queue(maxsize=1)

        def callback():
            pass

        self.assertTrue(control._ui(callback))
        self.assertFalse(control._ui(callback))
        self.assertEqual(control._ui_queue.qsize(), 1)


if __name__ == "__main__":
    unittest.main()
