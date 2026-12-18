import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path


class RegistryLoadError(RuntimeError):
    pass


def _backup_corrupt(path):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        shutil.copy2(path, backup)
        return str(backup)
    except OSError:
        return "backup failed; original file was left untouched"


def _atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        if os.name != "nt":
            try:
                dir_fd = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


class Registry:
    def __init__(self, path):
        self.path = Path(path)
        self._data = {}
        self.load_error = None

    def load(self):
        self._data = {}
        self.load_error = None
        if not self.path.exists():
            return self
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("registry root must be a JSON object")
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            backup = _backup_corrupt(self.path)
            self.load_error = (
                f"Registry is unreadable ({exc}). Original preserved; recovery copy: {backup}"
            )
        else:
            self._data = data
        return self

    def ensure_valid(self):
        if self.load_error:
            raise RegistryLoadError(self.load_error)

    def save(self):
        self.ensure_valid()
        _atomic_write_json(self.path, self._data)

    def get(self, name, default=None):
        self.ensure_valid()
        return self._data.get(name, default)

    def set(self, name, entry):
        self.ensure_valid()
        self._data[name] = entry

    def remove(self, name):
        self.ensure_valid()
        self._data.pop(name, None)

    @property
    def data(self):
        self.ensure_valid()
        return self._data

    def __len__(self):
        self.ensure_valid()
        return len(self._data)
