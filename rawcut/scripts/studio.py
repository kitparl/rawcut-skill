#!/usr/bin/env python3
"""rawcut studio CLI entry point.

Bootstraps the right interpreter (skill .venv) and the text-shaping library path
(Pillow's raqm needs libfribidi, which Homebrew installs outside dyld's default path),
then dispatches to rawcut.cli. Run `studio.py --help` for commands.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
VENV = SKILL / ".venv"
VENV_PY = VENV / "bin" / "python"


def _bootstrap() -> None:
    if os.environ.get("RAWCUT_BOOTSTRAPPED") == "1":
        return
    env = dict(os.environ, RAWCUT_BOOTSTRAPPED="1")
    py, need = sys.executable, False
    if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV.resolve():
        py, need = str(VENV_PY), True
    if sys.platform == "darwin":
        libdirs = [d for d in ("/opt/homebrew/lib", "/usr/local/lib") if Path(d, "libfribidi.0.dylib").exists()]
        cur = [p for p in env.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(":") if p]
        missing = [d for d in libdirs if d not in cur]
        if missing:
            env["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(cur + missing)
            need = True
    if need:
        os.execve(py, [py, str(Path(__file__).resolve()), *sys.argv[1:]], env)


if __name__ == "__main__":
    _bootstrap()
    sys.path.insert(0, str(HERE))
    from rawcut.cli import main
    sys.exit(main(sys.argv[1:]))
