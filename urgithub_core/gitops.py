import os
import subprocess
import tempfile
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


def _run_bounded(command, cwd=None, timeout=60, max_output_bytes=DEFAULT_MAX_OUTPUT_BYTES):
    """Run a process with disk-backed capture and bounded in-memory output."""
    started = time.monotonic()
    try:
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            timed_out = False
            try:
                completed = subprocess.run(
                    command,
                    cwd=cwd,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    env=merged_env(),
                    timeout=timeout,
                    check=False,
                )
                returncode = completed.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                returncode = 124
            stdout, stdout_truncated = _read_capped(stdout_file, max_output_bytes)
            stderr, stderr_truncated = _read_capped(stderr_file, max_output_bytes)
            if (stdout_truncated or stderr_truncated) and not timed_out:
                # A successful command with incomplete captured output is not
                # a successful result from the caller's point of view.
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
    except FileNotFoundError:
        tool = command[0] if command else "process"
        return _Result(127, "", f"{tool} not found on PATH",
                       duration_seconds=time.monotonic() - started)
    except OSError as exc:
        return _Result(126, "", str(exc)[:500],
                       duration_seconds=time.monotonic() - started)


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
