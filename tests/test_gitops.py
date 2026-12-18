import io
import sys
import unittest

from urgithub_core.gitops import _read_capped, _run_bounded, is_github_url, sanitize_remote_url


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

    def test_subprocess_capture_is_streamed_and_capped(self):
        result = _run_bounded(
            [sys.executable, "-c", "import sys; sys.stdout.write('x' * 200000); sys.stderr.write('y' * 200000)"],
            timeout=10,
            max_output_bytes=1024,
        )
        self.assertEqual(result.returncode, 125)
        self.assertEqual(len(result.stdout), 1024)
        self.assertEqual(len(result.stderr), 1024)
        self.assertTrue(result.stdout_truncated)
        self.assertTrue(result.stderr_truncated)

    def test_subprocess_timeout_is_reported(self):
        result = _run_bounded(
            [sys.executable, "-c", "import time; time.sleep(2)"],
            timeout=0.1,
            max_output_bytes=1024,
        )
        self.assertEqual(result.returncode, 124)
        self.assertTrue(result.timed_out)

    def test_remote_credentials_are_removed_before_reporting(self):
        self.assertEqual(
            sanitize_remote_url("https://user:token@example.com/owner/repo?access_token=secret"),
            "https://example.com/owner/repo",
        )
    def test_storage_url_removes_http_credentials_but_preserves_ssh_clone_syntax(self):
        from urgithub_core.gitops import safe_remote_url_for_storage

        self.assertEqual(
            safe_remote_url_for_storage(
                "https://user:token@example.com/owner/repo?access_token=secret"
            ),
            "https://example.com/owner/repo",
        )
        self.assertEqual(
            safe_remote_url_for_storage("git@github.com:owner/repo.git"),
            "git@github.com:owner/repo.git",
        )

        self.assertEqual(
            sanitize_remote_url("git@github.com:owner/repo.git"),
            "github.com:owner/repo.git",
        )
        self.assertTrue(is_github_url("github.com:owner/repo.git"))


if __name__ == "__main__":
    unittest.main()
