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
