"""Shared workspace coordination and strict Studio filesystem boundary."""

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path

from ..errors import E_STATE, StudioError
from ..jsonio import append_jsonl, write_json
from ..paths import SKILL_DIR

DIST = SKILL_DIR / "studio/dist"


def check(condition, message="Invalid request"):
    if not condition:
        raise ValueError(message)


def safe(ws, path):
    path = Path(path)
    check(
        path.is_relative_to(ws.root) and ".." not in path.parts and path.resolve() == path,
        "Unsafe path or symlink",
    )
    return path


@contextmanager
def lock(ws, name="write", wait=True):
    path = safe(ws, ws.studio / (name + ".lock"))
    path.parent.mkdir(exist_ok=True)
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise StudioError(E_STATE, "Workspace busy. Retry after the current operation.") from None
        yield


@contextmanager
def cli_job(args):
    from ..paths import Workspace

    if args.cmd not in {
        "new-project",
        "fixtures",
        "ingest",
        "analyze",
        "reference",
        "intake",
        "build",
        "render",
        "review",
        "revise",
        "approve",
        "deliver",
        "learn",
        "stock",
        "analytics",
        "sound",
        "vfx",
        "voice",
        "generate",
        "words",
        "tts",
        "dub",
        "image",
        "upscale",
        "multicam",
        "capture",
    } or getattr(args, "serve", False):
        yield
        return
    try:
        ws = Workspace.resolve(args.workspace)
    except StudioError:
        yield
        return
    with lock(ws):
        path = safe(ws, ws.studio / "cli-job.json")
        job = {
            "name": args.cmd,
            "project": getattr(args, "project", None),
            "start": time.time(),
            "pid": os.getpid(),
            "status": "running",
        }
        write_json(path, job)
        try:
            yield
            job.update(status="complete")
        except BaseException as err:
            job.update(status="failed", error=getattr(err, "code", type(err).__name__))
            raise
        finally:
            job.update(end=time.time())
            write_json(path, job)
            append_jsonl(safe(ws, ws.studio / "cli-jobs.jsonl"), job)
