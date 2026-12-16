"""Remotion adapter: renders explainer compositions with headless Chrome (frame-exact, deterministic).

The Node project lives in `rawcut/remotion/` and is installed by `setup.sh --remotion`.
License note: Remotion is free for individuals and companies of up to 3 people; larger orgs need a license.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from .. import proc
from ..errors import E_RENDER, E_TOOL_MISSING, StudioError

REMOTION_DIR = Path(__file__).resolve().parents[3] / "remotion"
ENTRY = "src/index.ts"
FONT_PROBE = REMOTION_DIR / "public" / "fonts" / "Mukta" / "Mukta-Bold.ttf"   # copied by setup.sh --remotion
SETUP_HINT = "run `rawcut/setup.sh --remotion` (installs Remotion + headless Chrome, copies fonts into remotion/public)"


def _node() -> str | None:
    return shutil.which("node")


def _cli() -> Path:
    return REMOTION_DIR / "node_modules" / ".bin" / "remotion"


def _node_major() -> int | None:
    n = _node()
    if not n:
        return None
    try:
        r = proc.run([n, "--version"], timeout=20, check=False)
        return int(r.out.strip().lstrip("v").split(".")[0])
    except (StudioError, ValueError):
        return None


def remotion_available() -> bool:
    major = _node_major()
    return bool(major and major >= 20 and _cli().exists())


def remotion_version() -> str | None:
    pj = REMOTION_DIR / "node_modules" / "remotion" / "package.json"
    try:
        return json.loads(pj.read_text())["version"]
    except (OSError, ValueError, KeyError):
        return None


def _require() -> None:
    if not remotion_available():
        raise StudioError(E_TOOL_MISSING, "Remotion is not installed or Node >= 20 is missing",
                          SETUP_HINT + " — needs Node 20+", {"remotion_dir": str(REMOTION_DIR)})
    if not FONT_PROBE.exists():
        raise StudioError(E_TOOL_MISSING, "explainer fonts are missing from remotion/public/fonts", SETUP_HINT,
                          {"missing": str(FONT_PROBE)})


def hint_for(stderr_tail: list[str] | None) -> str:
    """Turn common Remotion failures into an actionable hint."""
    text = "\n".join(stderr_tail or []).lower()
    if any(k in text for k in ("launch the browser", "chrome", "headless shell", "browser executable")):
        return "headless Chrome is missing or broken: " + SETUP_HINT
    if "fonts/" in text or ("networkerror" in text and "font" in text) or "fontface" in text:
        return "a bundled font failed to load: " + SETUP_HINT
    return "see details.log (Remotion stderr tail)"


def lock_sha() -> str:
    """Identity of the Remotion code + dependencies (cache key part): lockfile + src tree."""
    import hashlib
    h = hashlib.sha256()
    for f in [REMOTION_DIR / "package-lock.json", REMOTION_DIR / "remotion.config.ts",
              *sorted((REMOTION_DIR / "src").rglob("*")), *sorted((REMOTION_DIR / "public" / "fonts").rglob("*.ttf"))]:
        if f.is_file():
            h.update(str(f.relative_to(REMOTION_DIR)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _props_file(props: dict, tmpdir: Path) -> Path:
    f = tmpdir / "props.json"
    f.write_text(json.dumps(props, ensure_ascii=False))
    return f


def _run(args: list[str], timeout: float) -> proc.Result:
    env = dict(os.environ, REMOTION_DISABLE_TELEMETRY="1")  # no network chatter during renders
    try:
        return proc.run([str(_cli()), *args], cwd=REMOTION_DIR, timeout=timeout, env=env)
    except StudioError as e:
        if e.code == E_TOOL_MISSING:
            raise
        raise StudioError(E_RENDER, f"remotion {args[0]} failed", hint_for(e.details.get("stderr_tail")),
                          {"log": e.details.get("stderr_tail"), "cmd": e.details.get("cmd")}) from e


def render_video(props: dict, out: Path, *, fps: Fraction, frames: int, width: int, height: int,
                 scale: float = 1.0, codec: str = "h264", crf: int = 16, timeout: float = 3600,
                 concurrency: int | None = None) -> dict:
    """Render the `Explainer` composition to `out`. Duration/size/fps come from props via calculateMetadata;
    the explicit arguments are asserted against the props so a mismatch fails loudly."""
    _require()
    expect = {"fps": float(fps), "durationInFrames": frames, "width": width, "height": height}
    for k, v in expect.items():
        if float(props.get(k, -1)) != float(v):
            raise StudioError(E_RENDER, f"props.{k}={props.get(k)!r} does not match render argument {v!r}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="rawcut_remotion_") as td:
        pf = _props_file(props, Path(td))
        args = ["render", ENTRY, "Explainer", str(out), f"--props={pf}", f"--scale={scale}",
                f"--codec={codec}", "--log=error", "--overwrite"]
        if codec == "h264":
            args.append(f"--crf={crf}")
        if concurrency:
            args.append(f"--concurrency={concurrency}")
        _run(args, timeout)
    if not out.exists() or out.stat().st_size == 0:
        raise StudioError(E_RENDER, "remotion produced no output", details={"out": str(out)})
    return {"file": str(out), "frames": frames, "seconds": round(time.monotonic() - t0, 2),
            "remotion_version": remotion_version()}


def render_still(props: dict, out: Path, *, frame: int, composition: str = "Explainer", scale: float = 1.0,
                 timeout: float = 600) -> Path:
    _require()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rawcut_remotion_") as td:
        pf = _props_file(props, Path(td))
        _run(["still", ENTRY, composition, str(out), f"--props={pf}", f"--frame={frame}", f"--scale={scale}",
              "--log=error", "--overwrite"], timeout)
    return out


def studio_command(props_file: Path) -> list[str]:
    return [str(_cli()), "studio", ENTRY, f"--props={Path(props_file).resolve()}"]
