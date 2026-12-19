"""Record a website or local app as a clean product-demo clip: smooth scrolling, cursor, clicks, typing and zooms."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .errors import E_EXISTS, E_RENDER, E_TOOL_MISSING, E_VALIDATION, StudioError
from .explainer.remotion import REMOTION_DIR, SETUP_HINT
from .jsonio import now_iso, read_yaml, sha256_obj, write_json
from .probe import probe
from .tools import ffmpeg_path

# CSS viewport, pixel ratio, phone layout. Output is viewport x ratio.
VIEWS = {"phone": (360, 640, 3, True), "desktop": (1280, 720, 1.5, False), "desktop-vertical": (720, 1280, 1.5, False)}
FPS = 30
MAX_SECONDS = 180
DEFAULT_STEPS = [{"wait": 1.2}, {"scroll": {"to": 900, "duration": 2.5}}, {"wait": 1.0}]


def chrome_path() -> Path | None:
    root = REMOTION_DIR / "node_modules" / ".remotion" / "chrome-headless-shell"
    found = sorted(p for p in root.glob("*/*/*/chrome-headless-shell") if p.is_file())
    return found[-1] if found else None


def available() -> bool:
    return bool(shutil.which("node") and chrome_path())


def _num(v, lo: float, hi: float) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def _text(v, n: int = 300) -> bool:
    return isinstance(v, str) and 0 < len(v) <= n


def check_steps(steps) -> list[dict]:
    if not isinstance(steps, list) or not 1 <= len(steps) <= 60:
        raise StudioError(E_VALIDATION, "steps must be a list of 1 to 60 actions")
    rules = {
        "wait": lambda v: _num(v, 0.1, 30),
        "click": _text,
        "scroll": lambda v: isinstance(v, dict) and v.keys() <= {"to", "duration"} and
        (_num(v.get("to"), 0, 1e6) or _text(v.get("to"))) and _num(v.get("duration", 1), 0.2, 20),
        "type": lambda v: isinstance(v, dict) and v.keys() <= {"into", "text", "cps"} and _text(v.get("into")) and
        _text(v.get("text"), 500) and _num(v.get("cps", 12), 2, 30),
        "zoom": lambda v: isinstance(v, dict) and v.keys() <= {"to", "scale", "duration"} and
        (v.get("to") is None or _text(v["to"])) and _num(v.get("scale", 1.8), 1.05, 4) and _num(v.get("duration", 1), 0.2, 10),
    }
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict) or len(s) != 1 or next(iter(s)) not in rules:
            raise StudioError(E_VALIDATION, f"step {i}: use one of {', '.join(sorted(rules))}")
        name, value = next(iter(s.items()))
        if not rules[name](value):
            raise StudioError(E_VALIDATION, f"step {i}: bad values for {name}", "see workflows/studio.md#record-a-product-demo")
    return steps


def make(ws, project: str, url: str, *, steps_file: str | None = None, view: str = "phone", own: bool = False) -> dict:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise StudioError(E_VALIDATION, "use an http or https address without a user name or password")
    if view not in VIEWS:
        raise StudioError(E_VALIDATION, f"view must be one of {sorted(VIEWS)}")
    steps = check_steps(read_yaml(ws.safe_path(steps_file, must_exist=True)) if steps_file else DEFAULT_STEPS)
    chrome, node = chrome_path(), shutil.which("node")
    if not chrome or not node:
        raise StudioError(E_TOOL_MISSING, "page recording needs Node and headless Chrome", SETUP_HINT)
    w, h, ratio, mobile = VIEWS[view]
    public = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))     # queries can carry tokens: never stored
    stamp = now_iso()
    folder = ws.safe_path(ws.misc_dir(project) / "Captures")
    folder.mkdir(parents=True, exist_ok=True)
    out = ws.safe_path(folder / f"{parts.hostname}-{view}-{sha256_obj([url, steps, view, stamp])[:10]}.mp4")
    if out.exists():
        raise StudioError(E_EXISTS, f"already exists: {ws.rel(out)}")
    with tempfile.TemporaryDirectory(dir=folder) as td:
        temp = Path(td)
        tmp, log, spec = temp / "capture.mp4", temp / "report.log", temp / "spec.json"
        spec.write_text(json.dumps({"chrome": str(chrome), "url": url, "width": w, "height": h, "scale": ratio, "fps": FPS,
                                    "mobile": mobile, "steps": steps, "profile": str(temp / "profile")}))
        encoder = [ffmpeg_path(), "-v", "error", "-nostdin", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS),
                   "-i", "-", "-vf", f"scale={int(w * ratio)}:{int(h * ratio)}:flags=lanczos:in_range=pc:out_range=tv:"
                   "in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p", "-frames:v", str(MAX_SECONDS * FPS),
                   "-c:v", "libx264", "-crf", "14", "-colorspace", "bt709", "-color_primaries", "bt709",
                   "-color_trc", "bt709", str(tmp)]
        with spec.open("rb") as given, log.open("wb") as err, \
                subprocess.Popen([node, str(REMOTION_DIR / "scripts" / "capture.mjs")], stdin=given,
                                 stdout=subprocess.PIPE, stderr=err) as page, \
                subprocess.Popen(encoder, stdin=page.stdout, stderr=subprocess.PIPE) as enc:
            page.stdout.close()
            try:
                enc_err = enc.communicate(timeout=3600)[1]
                page.wait(timeout=60)
            except subprocess.TimeoutExpired:
                raise StudioError(E_RENDER, "page recording timed out") from None
            finally:
                for child in (page, enc):
                    if child.poll() is None:
                        child.terminate()
        lines = [x for x in log.read_text(errors="replace").splitlines() if x.startswith("{")]
        report = json.loads(lines[-1]) if lines else {"error": log.read_text(errors="replace")[-400:] or "no report"}
        if report.get("error"):
            raise StudioError(E_RENDER, report["error"], "check the address and the steps. Text or CSS selectors must be visible")
        if enc.returncode or not probe(tmp).get("video"):
            raise StudioError(E_RENDER, "recording could not be encoded", enc_err.decode(errors="replace")[-400:])
        tmp.replace(out)
    rights = dict(license="Own product or site", commercial_use=True, attribution_required=False, author="Creator") if own \
        else dict(license="unknown", commercial_use="unknown")
    write_json(Path(str(out) + ".provenance.json"), dict(
        rights, source="own" if own else "screen-recording", pageURL=public, fetched_at=stamp,
        restrictions=None if own else "Third-party page. Check that you may show it, its logos and any people on it."))
    return {"path": ws.rel(out), "seconds": round(report["frames"] / FPS, 2), "size": f"{int(w * ratio)}x{int(h * ratio)}",
            "rights": rights["license"]}
