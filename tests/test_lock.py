import json
import os
import socket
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

    def test_release_only_removes_lock_owned_by_this_instance(self):
        owner = RunLock(self.path)
        other = RunLock(self.path)
        self.assertTrue(owner.acquire())

        original = json.loads(self.path.read_text(encoding="utf-8"))
        original["token"] = "replacement-owner"
        self.path.write_text(json.dumps(original), encoding="utf-8")

        owner.release()
        self.assertTrue(self.path.exists())
        self.assertFalse(other.acquire())

    def test_malformed_lock_fails_closed(self):
        self.path.write_text("{not-json", encoding="utf-8")
        contender = RunLock(self.path)
        self.assertFalse(contender.acquire())
        self.assertTrue(self.path.exists())

    def test_dead_local_process_lock_can_be_recovered(self):
        self.path.write_text(json.dumps({
            "pid": 2147483647,
            "hostname": socket.gethostname(),
            "token": "dead-owner",
            "created_at": "2000-01-01T00:00:00Z",
        }), encoding="utf-8")

        contender = RunLock(self.path)
        self.assertTrue(contender.acquire())
        current = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(current["pid"], os.getpid())
        self.assertNotEqual(current["token"], "dead-owner")
        contender.release()


if __name__ == "__main__":
    unittest.main()
