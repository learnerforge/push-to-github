import copy
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .paths import Paths

HOME_CONFIG_DIR = Path.home() / ".urgithub"
LOCATOR_FILE = HOME_CONFIG_DIR / "base.txt"
MAX_CONFIG_BYTES = 1024 * 1024


class ConfigLoadError(RuntimeError):
    pass


def _backup_corrupt(path, max_copy_bytes=MAX_CONFIG_BYTES * 2):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        if path.stat().st_size > max_copy_bytes:
            return "original preserved; backup skipped because file exceeds recovery-copy budget"
        shutil.copy2(path, backup)
        return str(backup)
    except OSError:
        return "backup failed; original file was left untouched"


def _atomic_write_json(path, data, max_bytes=MAX_CONFIG_BYTES):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    if len(payload.encode("utf-8")) > max_bytes:
        raise ValueError(f"state file exceeds {max_bytes} byte limit")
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


DEFAULTS = {
    "base_location": "",
    "registered": False,
    "registered_at": None,
    "environment_snapshot": {},
    "github_owner": "auto",
    "clone_missing_repos": True,
    "skip_forks": False,
    "commit_policy": {
        "auto_commit": False,
        "message_prefix": "sync:",
    },
    "push": {
        "push_all_branches": False,
        "timeout_seconds": 60,
    },
    "shutdown": {
        "enabled": False,
        "quick_push": False,
        "timeout_seconds": 30,
        "open_report": False,
    },
    "report": {
        "auto_open": True,
        "archive": True,
        "archive_keep_days": 90,
        "show_files": True,
        "files_max": 500,
    },
    "security": {
        "block_on_secrets": True,
        "patterns": [".env*", "*.pem", "*.key", "credentials.json", "secrets.json", "*.p12"],
        "content_patterns": [
            "-----BEGIN [A-Z ]*PRIVATE KEY-----",
            "gh[opsur]_[A-Za-z0-9]{20,}",
            "AKIA[0-9A-Z]{16}",
            "AIza[0-9A-Za-z\\-_]{35}",
            "xox[baprs]-[0-9A-Za-z\\-]{10,}",
            "sk_live_[0-9A-Za-z]{20,}",
            "sk-[A-Za-z0-9_\\-]{24,}",
            "(?i)(api[_-]?key|secret|password|passwd|access[_-]?token)\\s*[:=]\\s*['\"][^'\"]{8,}['\"]",
        ],
        "allow_files": [],
        "max_scan_bytes": 1048576,
        "max_total_scan_bytes": 67108864,
    },
    "limits": {
        "max_file_mb": 100,
        "warn_file_mb": 50,
        "block_on_oversize": True,
    },
    "deleted_repo_policy": {
        "confirm_scans": 3,
        "confirm_days": 7,
        "require_remote_confirmation": True,
        "require_user_confirmation": True,
    },
    "notify": {
        "toast_on_failure": True,
        "email": {
            "enabled": False,
            "smtp": "",
            "recipients": [],
        },
        "webhook": {
            "discord": "",
            "slack": "",
            "github_actions": False,
        },
    },
    "triggers": {
        "startup": True,
        "shutdown": False,
        "every_hours": 3,
        "every_minutes": 0,
        "at_time": None,
        "file_change": True,
        "manual": True,
    },
}


def deep_merge(base, override):
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def read_locator():
    try:
        if LOCATOR_FILE.exists():
            text = LOCATOR_FILE.read_text(encoding="utf-8").strip()
            if text:
                return text
    except OSError:
        pass
    return None


def write_locator(base_location):
    HOME_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    LOCATOR_FILE.write_text(str(base_location), encoding="utf-8")


class Config:
    def __init__(self, raw=None, base_location=None):
        self._data = deep_merge(DEFAULTS, raw or {})
        self.load_error = None
        if base_location:
            self._data["base_location"] = base_location
        self.paths = Paths(self._data.get("base_location") or "")

    @classmethod
    def load(cls):
        try:
            if LOCATOR_FILE.exists():
                base = LOCATOR_FILE.read_text(encoding="utf-8").strip() or None
            else:
                base = None
        except OSError as exc:
            cfg = cls({})
            cfg.load_error = f"Cannot read URGithub locator: {exc}"
            return cfg

        if not base:
            return cls({})
        cfg_path = Paths(base).config
        if not cfg_path.exists():
            return cls({}, base_location=base)
        try:
            if cfg_path.stat().st_size > MAX_CONFIG_BYTES:
                raise ValueError(f"configuration exceeds {MAX_CONFIG_BYTES} byte limit")
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("configuration root must be a JSON object")
            shutdown = raw.get("shutdown")
            triggers = raw.get("triggers")
            if (
                (isinstance(shutdown, dict) and (shutdown.get("quick_push") or shutdown.get("enabled")))
                or (isinstance(triggers, dict) and triggers.get("shutdown"))
            ):
                raw = copy.deepcopy(raw)
                if isinstance(raw.get("shutdown"), dict):
                    raw["shutdown"]["quick_push"] = False
                    raw["shutdown"]["enabled"] = False
                if isinstance(raw.get("triggers"), dict):
                    raw["triggers"]["shutdown"] = False
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            backup = _backup_corrupt(cfg_path, MAX_CONFIG_BYTES * 2)
            cfg = cls({}, base_location=base)
            cfg.load_error = (
                f"Configuration is unreadable ({exc}). Original preserved; recovery copy: {backup}"
            )
            return cfg
        return cls(raw, base_location=base)

    def save(self):
        if self.load_error:
            raise ConfigLoadError(self.load_error)
        self._data["base_location"] = str(self.paths.base_location)
        self.paths.ensure_all()
        _atomic_write_json(self.paths.config, self._data, MAX_CONFIG_BYTES)

    def register(self, snapshot):
        self._data["registered"] = True
        self._data["registered_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._data["environment_snapshot"] = snapshot
        self.save()

    @property
    def registered(self):
        if self.load_error:
            raise ConfigLoadError(self.load_error)
        return bool(self._data.get("registered"))

    def get(self, key, default=None):
        if self.load_error:
            raise ConfigLoadError(self.load_error)
        return self._data.get(key, default)
