import json
import os
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - exercised on Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - exercised on POSIX
    msvcrt = None


class RunLock:
    """Cross-process advisory lock, released automatically by the OS on exit.

    The lock file is intentionally persistent. Its timestamp is diagnostic
    metadata only; file age is never used to steal a live lock.
    """

    def __init__(self, path, stale_seconds=15):
        self.path = Path(path)
        self.stale_seconds = stale_seconds  # retained for caller compatibility
        self._file = None
        self._token = None

    def _lock(self, handle):
        if os.name == "nt":  # pragma: no cover - Windows CI
            if msvcrt is None:
                raise OSError("Windows file-locking support is unavailable")
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b" ")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            if fcntl is None:
                raise OSError("POSIX file-locking support is unavailable")
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(self, handle):
        if os.name == "nt":  # pragma: no cover - Windows CI
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def acquire(self):
        if self._file is not None:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = self.path.open("a+b")
        except OSError:
            return False

        try:
            self._lock(handle)
            token = uuid.uuid4().hex
            record = {
                "pid": os.getpid(),
                "hostname": socket.gethostname(),
                "token": token,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            # The file is opened in append mode for race-safe creation. Empty
            # it explicitly before writing so Windows O_APPEND cannot retain
            # stale or malformed metadata ahead of the new JSON record.
            os.ftruncate(handle.fileno(), 0)
            handle.seek(0)
            handle.write(json.dumps(record).encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        except (OSError, ValueError):
            try:
                handle.close()
            except OSError:
                pass
            return False

        self._file = handle
        self._token = token
        return True

    def release(self):
        handle = self._file
        if handle is None:
            return
        self._file = None
        self._token = None
        try:
            self._unlock(handle)
        except OSError:
            pass
        finally:
            try:
                handle.close()
            except OSError:
                pass
