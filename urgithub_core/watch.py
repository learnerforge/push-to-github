import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import runner

MAX_WATCH_FILES = 10000
MAX_WATCH_DIRS = 50000
MAX_WATCH_DEPTH = 16
IGNORED_DIRS = {
    "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".tox", ".mypy_cache", ".pytest_cache", ".next", "site-packages",
}


@dataclass
class WorkspaceSnapshot:
    entries: dict = field(default_factory=dict)
    complete: bool = True
    files_seen: int = 0
    dirs_seen: int = 0
    warnings: list = field(default_factory=list)


def _snapshot(
    repos_dir,
    max_files=MAX_WATCH_FILES,
    max_dirs=MAX_WATCH_DIRS,
    max_depth=MAX_WATCH_DEPTH,
):
    """Build a bounded snapshot without following symlinks or hidden trees."""
    root = Path(repos_dir)
    result = WorkspaceSnapshot()
    try:
        if root.is_symlink():
            result.complete = False
            result.warnings.append("repository root is a symlink")
            return result
        if not root.is_dir():
            return result
    except OSError:
        result.complete = False
        result.warnings.append("repository root could not be inspected")
        return result

    stack = [(root, 0)]
    while stack:
        directory, depth = stack.pop()
        result.dirs_seen += 1
        if result.dirs_seen > max_dirs:
            result.complete = False
            result.warnings.append("watcher directory budget exceeded")
            return result
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    name = entry.name
                    if name.startswith(".") or name.lower() in IGNORED_DIRS:
                        continue
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if depth >= max_depth:
                                result.complete = False
                                result.warnings.append("watcher depth budget exceeded")
                                continue
                            stack.append((Path(entry.path), depth + 1))
                        elif entry.is_file(follow_symlinks=False):
                            result.files_seen += 1
                            if result.files_seen > max_files:
                                result.complete = False
                                result.warnings.append("watcher file budget exceeded")
                                return result
                            stat = entry.stat(follow_symlinks=False)
                            relative = os.path.relpath(entry.path, root)
                            result.entries[relative] = (stat.st_mtime_ns, stat.st_size)
                    except OSError:
                        result.complete = False
                        result.warnings.append("one or more workspace entries could not be inspected")
        except OSError:
            result.complete = False
            result.warnings.append("one or more workspace directories could not be inspected")
    return result


def _changed(before, after):
    if not before.complete or not after.complete:
        return False
    if len(before.entries) != len(after.entries):
        return True
    return any(before.entries.get(key) != value for key, value in after.entries.items())


def run_watcher(cfg, log, interval=10, debounce=30):
    """Poll with strict entry/depth budgets and fire only after a quiet period.

    An incomplete snapshot never triggers automatic synchronization. The user
    can still run a manual scan; the watcher will resume after it obtains a
    complete baseline.
    """
    paths = cfg.paths
    paths.ensure_all()
    interval = max(1, float(interval))
    debounce = max(0, float(debounce))
    observed = _snapshot(paths.repos)
    pending_since = None
    last_warning = None
    if not observed.complete:
        last_warning = tuple(observed.warnings)
        log.warning("Watcher baseline incomplete; automatic file-change triggers are paused: %s",
                    "; ".join(observed.warnings))

    log.info("File watcher started on %s (interval=%ss, debounce=%ss, max_files=%s)",
             paths.repos, interval, debounce, MAX_WATCH_FILES)
    try:
        while True:
            time.sleep(interval)
            current = _snapshot(paths.repos)
            if not current.complete:
                pending_since = None
                warning = tuple(current.warnings)
                if warning != last_warning:
                    log.warning("Watcher snapshot incomplete; no automatic trigger will run: %s",
                                "; ".join(current.warnings))
                    last_warning = warning
                observed = current
                continue

            if not observed.complete:
                observed = current
                pending_since = None
                last_warning = None
                log.info("Watcher obtained a complete baseline; monitoring resumed")
                continue

            if _changed(observed, current):
                observed = current
                pending_since = time.monotonic()
                log.info("Workspace change detected; debounce timer restarted")
                continue

            if pending_since is not None and time.monotonic() - pending_since >= debounce:
                log.info("Workspace quiet period elapsed; firing file_change trigger")
                pending_since = None
                runner.run_trigger("file_change")
    except KeyboardInterrupt:
        log.info("File watcher stopped")
