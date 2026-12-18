import io
import unittest

from urgithub_core.gitops import _read_capped, is_github_url, sanitize_remote_url


class GitOpsTests(unittest.TestCase):
    def test_output_reader_caps_bytes_and_reports_truncation(self):
        stream = io.BytesIO(b"0123456789")
        value, truncated = _read_capped(stream, 5)
        self.assertEqual(value, "01234")
        self.assertTrue(truncated)

    def test_output_reader_preserves_complete_small_output(self):
        stream = io.BytesIO(b"hello")
        value, truncated = _read_capped(stream, 5)
        self.assertEqual(value, "hello")
        self.assertFalse(truncated)

    def test_github_host_matching_is_exact(self):
        self.assertTrue(is_github_url("https://github.com/owner/repo.git"))
        self.assertTrue(is_github_url("git@github.com:owner/repo.git"))
        self.assertFalse(is_github_url("https://github.com.evil.example/owner/repo"))
        self.assertFalse(is_github_url("https://evilgithub.com/owner/repo"))
        self.assertFalse(is_github_url("https://example.com/owner/repo"))

    def test_remote_credentials_are_removed_before_reporting(self):
        self.assertEqual(
            sanitize_remote_url("https://user:token@example.com/owner/repo?access_token=secret"),
            "https://example.com/owner/repo",
        )
        self.assertEqual(
            sanitize_remote_url("git@github.com:owner/repo.git"),
            "github.com:owner/repo.git",
        )
        self.assertTrue(is_github_url("github.com:owner/repo.git"))


if __name__ == "__main__":
    unittest.main()
