import json
import os
import tempfile
import unittest
from pathlib import Path

from urgithub_core.lock import RunLock


class RunLockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "run.lock"

    def tearDown(self):
        self.temp.cleanup()

    def test_second_live_owner_cannot_acquire_even_after_age_threshold(self):
        first = RunLock(self.path, stale_seconds=0)
        second = RunLock(self.path, stale_seconds=0)

        self.assertTrue(first.acquire())
        self.assertFalse(second.acquire())

        first.release()
        self.assertTrue(second.acquire())
        second.release()

    def test_release_does_not_delete_persistent_lock_file(self):
        owner = RunLock(self.path)
        self.assertTrue(owner.acquire())
        owner.release()
        self.assertTrue(self.path.exists())

    def test_unlocked_file_with_malformed_old_metadata_can_be_acquired(self):
        self.path.write_text("{not-json", encoding="utf-8")
        contender = RunLock(self.path)
        self.assertTrue(contender.acquire())
        metadata = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(metadata["pid"], os.getpid())
        contender.release()

    def test_dead_pid_metadata_does_not_prevent_kernel_lock_acquisition(self):
        self.path.write_text(json.dumps({"pid": 2147483647}), encoding="utf-8")
        contender = RunLock(self.path)
        self.assertTrue(contender.acquire())
        contender.release()


if __name__ == "__main__":
    unittest.main()
