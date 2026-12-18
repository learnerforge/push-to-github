import subprocess
import tempfile
import unittest
from pathlib import Path

from unittest.mock import Mock

from urgithub_core.scan import Scanner, _content_findings


class ContentScanLimitTests(unittest.TestCase):
    def test_limit_is_enforced_in_bytes_for_multibyte_utf8(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "unicode.txt"
            path.write_text("ééé", encoding="utf-8")
            hits, bytes_read, truncated, unreadable, binary = _content_findings(
                path, ["é"], 3
            )
        self.assertEqual(bytes_read, 3)
        self.assertTrue(truncated)
        self.assertFalse(unreadable)
        self.assertFalse(binary)
        self.assertEqual(hits, ["é"])

    def test_secret_beyond_limit_marks_file_truncated(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.txt"
            path.write_bytes(b"xxxxSECRET")
            hits, bytes_read, truncated, unreadable, binary = _content_findings(
                path, ["SECRET"], 4
            )
        self.assertEqual(hits, [])
        self.assertEqual(bytes_read, 4)
        self.assertTrue(truncated)
        self.assertFalse(unreadable)
        self.assertFalse(binary)

    def test_broad_allowlist_patterns_are_reported(self):
        scanner = Scanner(
            {
                "security": {
                    "patterns": [],
                    "content_patterns": [],
                    "allow_files": ["*", "*.txt"],
                    "max_scan_bytes": 100,
                },
                "limits": {},
            },
            journal=Mock(),
            log=Mock(),
            run_id="test",
            trigger="test",
        )
        self.assertEqual(scanner.broad_allow_patterns, ["*", "*.txt"])

    def test_invalid_scan_limits_mark_scanner_configuration_invalid(self):
        scanner = Scanner(
            {
                "security": {
                    "patterns": [],
                    "content_patterns": [],
                    "allow_files": [],
                    "max_scan_bytes": -1,
                },
                "limits": {"max_file_mb": "not-a-number"},
            },
            journal=Mock(),
            log=Mock(),
            run_id="test",
            trigger="test",
        )
        self.assertTrue(scanner.invalid_content_patterns)
        self.assertEqual(scanner.max_scan_bytes, 1048576)

    def test_total_repository_scan_budget_is_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
            (repo / "one.txt").write_bytes(b"aaaa")
            (repo / "two.txt").write_bytes(b"bbbb")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "baseline"], cwd=repo, check=True, capture_output=True)

            scanner = Scanner(
                {
                    "security": {
                        "patterns": [],
                        "content_patterns": ["NEVER_MATCH_THIS"],
                        "allow_files": [],
                        "max_scan_bytes": 10,
                        "max_total_scan_bytes": 5,
                    },
                    "limits": {},
                },
                journal=Mock(),
                log=Mock(),
                run_id="test",
                trigger="test",
            )
            result = scanner._inspect("repo", repo)

        self.assertFalse(result.scan_complete)
        self.assertEqual(result.content_bytes_scanned, 5)
        self.assertEqual(result.truncated_files, 1)
        self.assertTrue(any("total repository" in warning for warning in result.scan_warnings))

    def test_catastrophic_regex_patterns_are_rejected_before_scanning(self):
        scanner = Scanner(
            {
                "security": {
                    "patterns": [],
                    "content_patterns": ["(a+)+$", "(a|aa)+$", "SAFE_TOKEN_[A-Z]+"],
                    "allow_files": [],
                },
                "limits": {},
            },
            journal=Mock(),
            log=Mock(),
            run_id="test",
            trigger="test",
        )
        self.assertEqual(scanner.content_patterns, ["SAFE_TOKEN_[A-Z]+"])
        self.assertEqual(len(scanner.invalid_content_patterns), 2)

    def test_binary_file_is_reported_as_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "binary.bin"
            path.write_bytes(b"abc\x00SECRET")
            hits, bytes_read, truncated, unreadable, binary = _content_findings(
                path, ["SECRET"], 32
            )
        self.assertEqual(hits, [])
        self.assertTrue(binary)
        self.assertFalse(unreadable)


if __name__ == "__main__":
    unittest.main()
