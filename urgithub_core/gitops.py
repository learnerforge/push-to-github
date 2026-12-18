import os
import subprocess
import threading
import time

NON_INTERACTIVE_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "Never",
}
DEFAULT_MAX_OUTPUT_BYTES = 4 * 1024 * 1024


def merged_env():
    env = dict(os.environ)
    env.update(NON_INTERACTIVE_ENV)
    return env


class _Result:
    def __init__(
        self, returncode, stdout="", stderr="", *,
        stdout_truncated=False, stderr_truncated=False, timed_out=False,
        duration_seconds=0.0,
    ):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.stdout_truncated = stdout_truncated
        self.stderr_truncated = stderr_truncated
        self.timed_out = timed_out
        self.duration_seconds = duration_seconds


def _read_capped(handle, max_bytes):
    handle.seek(0)
    raw = handle.read(max_bytes + 1)
    truncated = len(raw) > max_bytes
    if truncated:
        raw = raw[:max_bytes]
    return os.fsdecode(raw), truncated


def _drain_pipe(pipe, limit, target):
    """Drain a child pipe while retaining no more than limit bytes."""
    captured = bytearray()
    truncated = False
    try:
        while True:
            chunk = pipe.read(65536)
            if not chunk:
                break
            remaining = limit - len(captured)
            if remaining > 0:
                captured.extend(chunk[:remaining])
            if len(chunk) > max(0, remaining):
                truncated = True
    finally:
        try:
            pipe.close()
        except OSError:
            pass
    target["data"] = bytes(captured)
    target["truncated"] = truncated


def _run_bounded(command, cwd=None, timeout=60, max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES):
    """Run a process with streaming pipes and strict in-memory output caps."""
    started = time.monotonic()
    limit = max(1, int(max_output_bytes))
    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=merged_env(),
            bufsize=0,
        )
    except FileNotFoundError:
        tool = command[0] if command else "process"
        return _Result(127, "", f"{tool} not found on PATH",
                       duration_seconds=time.monotonic() - started)
    except OSError as exc:
        return _Result(126, "", str(exc)[:500],
                       duration_seconds=time.monotonic() - started)

    stdout_data = {}
    stderr_data = {}
    readers = [
        threading.Thread(target=_drain_pipe, args=(process.stdout, limit, stdout_data), daemon=True),
        threading.Thread(target=_drain_pipe, args=(process.stderr, limit, stderr_data), daemon=True),
    ]
    for reader in readers:
        reader.start()

    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        process.wait()

    for reader in readers:
        reader.join()

    stdout = os.fsdecode(stdout_data.get("data", b""))
    stderr = os.fsdecode(stderr_data.get("data", b""))
    stdout_truncated = bool(stdout_data.get("truncated"))
    stderr_truncated = bool(stderr_data.get("truncated"))
    returncode = 124 if timed_out else process.returncode
    if (stdout_truncated or stderr_truncated) and not timed_out:
        # Incomplete output must never be parsed as a successful result.
        returncode = 125
    return _Result(
        returncode,
        stdout,
        stderr,
        stdout_truncated=stdout_truncated,
        stderr_truncated=stderr_truncated,
        timed_out=timed_out,
        duration_seconds=time.monotonic() - started,
    )


def run_git(args, cwd=None, timeout=60, max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES):
    return _run_bounded(
        ["git"] + list(args), cwd=cwd, timeout=timeout,
        max_output_bytes=max_output_bytes,
    )


def run_gh(args, timeout=60, max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES):
    return _run_bounded(
        ["gh"] + list(args), timeout=timeout,
        max_output_bytes=max_output_bytes,
    )



def safe_remote_url_for_storage(url):
    """Remove URL credentials/query secrets while preserving cloneable SSH URLs."""
    value = (url or "").strip()
    if "://" not in value:
        return value
    from urllib.parse import urlsplit, urlunsplit
    parsed = urlsplit(value)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    return value


def sanitize_remote_url(url):
    """Remove credentials from a remote URL before it enters logs or reports."""
    value = (url or "").strip()
    if "://" in value:
        from urllib.parse import urlsplit, urlunsplit
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    if "@" in value and ":" in value:
        return value.split("@", 1)[1]
    return value

def is_github_url(url):
    value = (url or "").strip()
    if "://" in value:
        from urllib.parse import urlsplit
        return (urlsplit(value).hostname or "").lower() == "github.com"
    if value.startswith("git@") and ":" in value:
        host = value.split("@", 1)[1].split(":", 1)[0]
        return host.lower() == "github.com"
    if value.lower().startswith("github.com:"):
        return True
    return False
