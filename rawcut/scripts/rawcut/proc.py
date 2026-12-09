"""Safe subprocess execution.

Rules enforced here:
- commands are argument lists, never shell strings (no shell=True anywhere)
- every argument is coerced to str; nothing is interpolated into a shell
- timeouts are mandatory-by-default and produce structured errors
- optional command log for reproducibility
"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .errors import E_PROCESS, E_TIMEOUT, E_TOOL_MISSING, StudioError

DEFAULT_TIMEOUT = 3600  # seconds; long renders pass their own

_command_log: Path | None = None


def set_command_log(path: Path | None) -> None:
    global _command_log
    _command_log = path


@dataclass
class Result:
    returncode: int
    stdout: bytes
    stderr: bytes
    seconds: float

    @property
    def out(self) -> str:
        return self.stdout.decode("utf-8", "replace")

    @property
    def err(self) -> str:
        return self.stderr.decode("utf-8", "replace")


def _log(cmd: list[str], seconds: float, rc: int) -> None:
    if _command_log is None:
        return
    try:
        _command_log.parent.mkdir(parents=True, exist_ok=True)
        with open(_command_log, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} rc={rc} {seconds:.2f}s {shlex.join(cmd)}\n")
    except OSError:
        pass


def run(
    cmd: list,
    *,
    timeout: float | None = DEFAULT_TIMEOUT,
    cwd: str | Path | None = None,
    input_bytes: bytes | None = None,
    check: bool = True,
    env: dict | None = None,
) -> Result:
    args = [str(a) for a in cmd]
    if not args:
        raise ValueError("empty command")
    t0 = time.monotonic()
    try:
        cp = subprocess.run(
            args,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            env=env,
            shell=False,
        )
    except FileNotFoundError as e:
        raise StudioError(E_TOOL_MISSING, f"executable not found: {args[0]}", "run `studio.py doctor`") from e
    except subprocess.TimeoutExpired as e:
        _log(args, time.monotonic() - t0, -9)
        raise StudioError(E_TIMEOUT, f"command timed out after {timeout}s: {args[0]}",
                          "increase timeout or reduce workload (use --quality draft / proxies)",
                          {"cmd": shlex.join(args)[:2000]}) from e
    dt = time.monotonic() - t0
    _log(args, dt, cp.returncode)
    res = Result(cp.returncode, cp.stdout, cp.stderr, dt)
    if check and cp.returncode != 0:
        tail = res.err.strip().splitlines()[-25:]
        raise StudioError(E_PROCESS, f"{Path(args[0]).name} failed (exit {cp.returncode})",
                          "see details.stderr_tail", {"cmd": shlex.join(args)[:4000], "stderr_tail": tail})
    return res


def popen_stdin(cmd: list, *, stderr_path: Path, cwd: str | Path | None = None) -> subprocess.Popen:
    """Start a process that consumes binary frames on stdin (used for the graphics pipe).

    stderr goes to a file so a full pipe can never deadlock the writer.
    """
    args = [str(a) for a in cmd]
    stderr_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(stderr_path, "wb")
    try:
        p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=fh,
                             cwd=str(cwd) if cwd else None, shell=False)
    except FileNotFoundError as e:
        fh.close()
        raise StudioError(E_TOOL_MISSING, f"executable not found: {args[0]}") from e
    p._rawcut_stderr_fh = fh  # type: ignore[attr-defined]
    _log(args, 0.0, 0)
    return p


def which(name: str) -> str | None:
    from shutil import which as _w
    return _w(name)


def env_with(**kv) -> dict:
    e = dict(os.environ)
    e.update({k: str(v) for k, v in kv.items()})
    return e
