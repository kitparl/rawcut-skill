"""Test fixtures. Integration tests generate ORIGINAL synthetic media (no third-party content)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

# Pillow's raqm needs libfribidi on macOS/Homebrew (studio.py does this for the CLI)
if sys.platform == "darwin" and "/opt/homebrew/lib" not in os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", ""):
    pass  # run tests via `bin/rawcut-test` or `make test`, which set it before Python starts


@pytest.fixture(autouse=True)
def _isolate_user_config(tmp_path_factory, monkeypatch):
    cfg = tmp_path_factory.getbasetemp() / "rawcut_user_config.json"
    monkeypatch.setenv("RAWCUT_USER_CONFIG", str(cfg))
    import rawcut.paths as P
    monkeypatch.setattr(P, "USER_CONFIG", cfg)


@pytest.fixture
def ws(tmp_path):
    from rawcut.paths import Workspace
    return Workspace.init(tmp_path / "Video_Editing_Workspace", remember=False)


@pytest.fixture(scope="session")
def media_ws(tmp_path_factory):
    """A workspace with synthetic fixtures (no TTS speech — fast), ingested and quick-analyzed."""
    from rawcut import config as C
    from rawcut.analyze import analyze_project
    from rawcut.fixtures import make_all
    from rawcut.ingest import ingest
    from rawcut.ops import new_project
    from rawcut.paths import Workspace
    root = tmp_path_factory.mktemp("media") / "WS"
    w = Workspace.init(root, remember=False)
    new_project(w, "Fixture")
    make_all(w.root, "Fixture", with_speech=False)
    ingest(w, "Fixture")
    analyze_project(w, "Fixture", level="quick", cfg=C.load(w), log=lambda *a: None)
    return w


TESTED: dict[str, str] = {}


def mark_tested(adapter: str, evidence: str) -> None:
    TESTED[adapter] = evidence


def pytest_sessionfinish(session, exitstatus):
    if not TESTED:
        return
    out = SKILL / "tests" / "last_run.json"
    data = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "exitstatus": int(exitstatus),
            "passed": session.testscollected - session.testsfailed, "failed": session.testsfailed,
            "adapters": {k: f"{v} ({time.strftime('%Y-%m-%d')})" for k, v in TESTED.items()}}
    out.write_text(json.dumps(data, indent=2))
