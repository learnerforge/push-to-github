import unittest
from types import SimpleNamespace

from urgithub_core.runner import _outcome


class OutcomeTests(unittest.TestCase):
    def test_skipped_work_is_not_reported_as_clean(self):
        self.assertEqual(_outcome([SimpleNamespace(action="skipped")]), "partial")

    def test_blocked_work_is_partial(self):
        self.assertEqual(_outcome([SimpleNamespace(action="blocked")]), "partial")

    def test_failure_has_highest_precedence(self):
        self.assertEqual(
            _outcome([
                SimpleNamespace(action="pushed"),
                SimpleNamespace(action="failed"),
            ]),
            "failed",
        )

    def test_only_successful_mutations_are_ok(self):
        self.assertEqual(_outcome([SimpleNamespace(action="pushed")]), "ok")

    def test_no_results_is_clean(self):
        self.assertEqual(_outcome([]), "clean")


if __name__ == "__main__":
    unittest.main()
