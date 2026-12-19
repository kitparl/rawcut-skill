"""Loopback integration on disposable media, without touching the configured workspace."""

import base64
import io
import json
import os
import socket
import threading
import time
from contextlib import contextmanager
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest
from PIL import Image
from rawcut import config, ops
from rawcut.cli import main
from rawcut.dashboard import feedback, media
from rawcut.dashboard.server import create_server
from rawcut.fixtures import _ff
from rawcut.jsonio import read_json, read_jsonl, write_yaml
from rawcut.learn import Knowledge
from rawcut.state import Versions


def png(color="orange"):
    buf = io.BytesIO()
    Image.new("RGB", (120, 100), color).save(buf, "PNG")
    return buf.getvalue()


@contextmanager
def running(ws):
    with create_server(ws) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert server.ready.wait(15)
            assert not server.error

            def request(path, body=None, **headers):
                data = (
                    body
                    if isinstance(body, bytes)
                    else json.dumps(body).encode()
                    if body is not None
                    else None
                )
                h = {"Origin": server.origin, "Content-Type": "application/json", **headers}
                return urlopen(Request(server.origin + server.root + path, data, h), timeout=20)

            yield server, request
        finally:
            server.shutdown()
            thread.join()


def test_projects_upload_boundaries(ws, tmp_path):
    with running(ws) as (_, req):
        assert b"Rawcut Studio" in req("").read()
        assert json.load(req("state"))["data"]["projects"] == []
        with pytest.raises(HTTPError):
            req("create", {"project": "bad"}, Origin="http://other")
        with pytest.raises(HTTPError):
            req("state", Host="example.org")
        with pytest.raises(HTTPError):
            req("create", {"project": "../unsafe"})
        assert json.load(req("create", {"project": "Project A"})) == "Project A"
        p = "Project A"
        req("project", {"project": p, "notes": "हिन्दी", "pinned": True, "intake": {"title": "Title"}})

        def upload(bucket, name, body):
            return json.load(req("upload?" + urlencode({"bucket": bucket, "project": p, "name": name}), body))

        for bucket in ("Footage", "References", "Global references", "Assets", "Stock_Assets"):
            d = media.destinations(ws, p)[bucket]
            path = d / "हिंदी.png"
            first = upload(bucket, path.name, png())
            assert not first["duplicate"] and path.read_bytes() == png()
            assert upload(bucket, "Duplicate.png", png())["duplicate"]
            assert "(2)" in upload(bucket, path.name, png("blue"))["path"]
            assert path.read_bytes() == png()
        for bucket, name, body in (
            ("Footage", "../escape.png", png()),
            ("Assets", "x.sh", b"bad"),
            ("References", "bad.mp4", b"bad"),
            ("SFX", "x.png", png()),
        ):
            with pytest.raises(HTTPError):
                upload(bucket, name, body)
        assert not list(ws.root.rglob(".upload-*"))
        assert read_json(ws.project_state_dir(p) / "inventory.json")["assets"]
        with pytest.raises(HTTPError):
            req("file?id=../../outside")
        folder = ws.shared_misc_dir("Music")
        folder.rmdir()
        folder.symlink_to(tmp_path, target_is_directory=True)
        with pytest.raises(HTTPError):
            upload("Music", "outside.wav", b"unsafe")
        assert not (tmp_path / "outside.wav").exists()
        folder.unlink()
        folder.mkdir()
    with running(ws) as (_s, req):
        p = json.load(req("state"))["data"]["projects"][0]
        assert p["meta"]["pinned"] and p["meta"]["notes"] == "हिन्दी" and p["intake"]["title"] == "Title"


def test_bounded_stream_and_partial_upload(ws):
    ops.new_project(ws, "P")

    class Stream:
        def __init__(self):
            self.reads = 0

        def read(self, n):
            assert n <= 1024 * 1024
            self.reads += 1
            return b"x" * n if self.reads <= 10 else b""

    with pytest.raises(ValueError, match="Incomplete"):
        media.upload(ws, "P", "Footage", "large.mp4", Stream(), 6 * 1024**3)
    assert not list(ws.raw_dir("P").iterdir())


@pytest.fixture
def render(ws):
    ops.new_project(ws, "P")
    write_yaml(
        ws.root / "test.yaml",
        {"output": {"width": 320, "height": 180}, "video": [{"color": "#cc7788", "duration": 2}]},
    )
    ops.build(ws, "P", "test.yaml", config.load(ws))
    path = ws.out_dir("P", "Drafts") / "P_v001_preview.mp4"
    _ff(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=320x180:r=24:d=2",
        "-f",
        "lavfi",
        "-i",
        "sine=d=2",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        path,
    )
    Versions(ws, "P").add_render(1, {"path": ws.rel(path), "quality": "premium", "preview": True})
    return path


def test_feedback_and_learning(ws, render):
    old = Knowledge(ws).feedback("P", 1, "Legacy", "comment", seconds=0.1, render=ws.rel(render))
    with running(ws) as (s, req):
        f = next(x for x in s.files.values() if x["render"])
        body = {"project": "P", "file": f["id"]}
        new = dict(**body, text="बड़ा करो", category="Typography", priority="High", seconds=0.5, end=1.5)
        cid = json.load(
            req(
                "comment",
                dict(
                    **new,
                    image="data:image/png;base64," + base64.b64encode(png()).decode(),
                    drawing=[{"points": [[0.5, 0.5]]}],
                ),
            )
        )
        assert req("frame?id=" + cid).read() == png()

        def note():
            return next(x for x in feedback.comments(ws) if x["id"] == cid)

        def change(action, **extra):
            req("comment", dict(body, action=action, id=cid, revision=len(note()["history"]), **extra))

        kn = Knowledge(ws)
        rid = note()["proposal_id"]
        change("save", **dict(new, text="Hold titles 2s"))
        assert kn.get(rid)["check"]["value"] == 2
        assert len(kn.get(rid)["evidence"]) == 1
        change("delete")
        assert not kn.get(rid)["evidence"]
        assert "Hold titles 2s" not in ops.context_pack(ws, "P", config.load(ws))
        change("restore")
        assert len(kn.get(rid)["evidence"]) == 1
        change("reply", text="Reply")
        change("resolved")
        assert "Reply" not in json.load(req("brief", dict(body, pending=False)))["markdown"]
        change("open")
        md = json.load(req("brief", dict(body, pending=True)))["markdown"]
        assert all(x in md for x in ("Reply", "00:00.50–00:01.50", "Legacy", note()["annotation"]))
        assert "Pending revision" in ops.context_pack(ws, "P", config.load(ws))
        req("rule", {"id": rid, "action": "approve"})
        approved = kn.get(rid)["rule"]
        change("save", **dict(new, text="Shorten this title"))
        assert kn.get(rid)["rule"] == approved and kn.get(rid)["status"] == "needs_review"
        assert not kn.get(rid)["evidence"] and note()["proposal_id"] != rid
        assert len(kn.get(note()["proposal_id"])["evidence"]) == 1
        assert read_jsonl(ws.knowledge_dir / "feedback.jsonl")[0] == old
        with pytest.raises(HTTPError):
            req("comment", dict(body, id=cid, action="delete", revision=0))
        assert not Versions(ws, "P").is_protected(1)
        req("approve", dict(body, confirm="Approve v001"))
        assert Versions(ws, "P").is_protected(1)
    with running(ws) as (_, req):
        assert json.load(req("state"))["data"]["comments"][-1]["text"] == "Shorten this title"


def test_stream_proxy_external_discovery(ws, render):
    raw = render.read_bytes()
    with running(ws) as (s, req):
        f = next(x for x in s.files.values() if x["render"])
        key = "?id=" + f["id"]
        for header, part in [("bytes=4-11", raw[4:12]), ("bytes=-7", raw[-7:]), ("bytes=100-", raw[100:])]:
            r = req("file" + key, Range=header)
            assert r.status == 206 and r.read() == part
        with pytest.raises(HTTPError) as e:
            req("file" + key, Range="bytes=9999999999-")
        assert e.value.code == 416
        for mode in ("thumb", "strip", "wave", "proxy"):
            assert len(req(mode + key).read()) > 100
        assert render.read_bytes() == raw
        for name in ("valid_v002.mp4", "invalid_v003.mp4"):
            p = render.with_name(name)
            p.write_bytes(raw if name.startswith("valid") else b"unfinished")
            os.utime(p, (time.time() - 10,) * 2)
        ops.new_project(ws, "Second")
        s.dirty.set()
        for _ in range(100):
            if len(s.data["projects"]) == 2:
                break
            time.sleep(0.05)
        assert len(s.data["projects"]) == 2
        assert {f["version"] for f in s.files.values() if f["render"]} == {1, 2}


def test_launcher_reuse_and_browser(ws, monkeypatch):
    import webbrowser

    calls = []
    monkeypatch.setattr(webbrowser, "open", calls.append)
    args = ["--workspace", str(ws.root), "dashboard"]
    ops.new_project(ws, "Motion Study")
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        port = occupied.getsockname()[1]
        try:
            assert main(args + ["--port", str(port)]) == 0
            assert main(args + ["Motion Study"]) == 0
            assert main(args + ["--status"]) == 0
            assert len(calls) == 2 and calls[1] == calls[0] + "#project/Motion%20Study"
            assert f":{port}/" not in calls[0]
        finally:
            assert main(args + ["--stop"]) == 0
    assert not (ws.studio / "dashboard.json").exists()


def test_reference_context_and_shared_audio(ws, render):
    import wave

    with running(ws) as (server, req):
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", ""))
            wav.writeframes(b"\x00" * 16000)
        for bucket in ("Music", "SFX"):
            result = json.load(req(f"upload?project=P&bucket={bucket}&name=tone.wav", audio.getvalue()))
            assert result["path"] == ws.rel(ws.shared_misc_dir(bucket) / "tone.wav")
        req("upload?project=P&bucket=References&name=study.mp4", render.read_bytes())
        server.scan()
        ref = next(x for x in server.files.values() if x["bucket"] == "References")
        req("media", {"file": ref["id"], "note": "Keep the pause", "seconds": 0.5, "selected": ["P"]})
        assert "Keep the pause" in ops.context_pack(ws, "P", config.load(ws))
        result = json.load(req("analyze", {"project": "P"}))
        assert result["references"][0]["path"] == ref["path"]
        assert not list(ws.raw_dir("P").glob("*.mp4"))


def test_evidence_merge_and_split(ws, render):
    with running(ws) as (server, req):
        f = next(x for x in server.files.values() if x["render"])
        common = {
            "project": "P",
            "file": f["id"],
            "category": "General",
            "priority": "Normal",
            "seconds": None,
        }
        a, b, c = [json.load(req("comment", dict(common, text=t))) for t in ("One", "One", "Two")]

        def rid(cid):
            return next(x["proposal_id"] for x in feedback.comments(ws) if x["id"] == cid)

        assert rid(a) == rid(b) != rid(c)
        req("comment", dict(common, id=a, text="Two", revision=0))
        assert rid(a) == rid(c) != rid(b)
        kn = Knowledge(ws)
        assert len(kn.get(rid(a))["evidence"]) == 2 and len(kn.get(rid(b))["evidence"]) == 1
        req("comment", dict(common, id=b, text="Two", revision=0))
        assert len(kn.get(rid(a))["evidence"]) == 3
        assert len([r for r in kn.all() if r["status"] == "candidate"]) == 1


def test_settings_analytics_and_sound(ws, render, monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "never-send-this-key")
    prefs = {"theme": "Midnight", "aspect": "square", "port": 9876, "thumbnail": 320, "proxy": 480}
    with running(ws) as (_, req):
        assert b"never-send-this-key" not in req("doctor", {}).read()
        req("settings", prefs)
        req("create", {"project": "Square"})
        req(
            "record",
            {
                "project": "P",
                "version": 1,
                "platform": "youtube",
                "media_id": "test",
                "metrics": {"views": 12},
            },
        )
        assert json.load(req("analytics", {"project": "P"}))["looks"][0]["median_views"] == 12
        req("sound", {"name": "hit"})
        req("sound", {"name": "rain", "synth": True, "duration": 2})
        assert len(list(ws.shared_misc_dir("SFX").rglob("*.wav"))) == 1
    with running(ws) as (server, _):
        assert server.data["settings"] == prefs
        assert (
            next(p for p in server.data["projects"] if p["name"] == "Square")["intake"]["aspect"] == "square"
        )


def test_theme_is_optional_and_preserves_workspace_default(ws):
    prefs = {"aspect": "vertical", "port": 8787, "thumbnail": 480, "proxy": 720}
    with running(ws) as (_, req):
        path = ws.studio / "config/dashboard.json"
        req("settings", prefs)
        assert read_json(path)["theme"] == "Light"
        for theme in ("Charcoal", "Midnight", "Light"):
            req("settings", {**prefs, "theme": theme})
            req("settings", prefs)
            assert read_json(path)["theme"] == theme
        with pytest.raises(HTTPError):
            req("settings", {**prefs, "theme": "invalid"})


def test_editor_pipeline(ws, monkeypatch):
    from rawcut.dashboard import editor

    ops.new_project(ws, "P")
    ops.new_project(ws, "Other")
    models = ws.cache_dir / "models"
    models.mkdir(exist_ok=True)
    (models / "blob").write_bytes(b"fixture")
    (models / "model.bin").symlink_to("blob")
    clip = ws.raw_dir("P") / "test.mp4"
    _ff(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=320x240:r=24:d=3",
        "-f",
        "lavfi",
        "-i",
        "sine=d=3",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        clip,
    )
    calls = []

    def fake(payload, cancel):
        calls.append(payload)
        plan = {
            "project": "P",
            "output": {"profile": "landscape", "fps": 24},
            "video": [{"asset": ws.rel(clip), "in": 0, "out": 2}],
        }
        if payload["mode"] == "feedback":
            return {"reply": "Shorter", "changes": [{"path": ["video", 0, "out"], "value": 1.5}]}, {}, 0
        return {"reply": "OK", "plan": plan}, {}, 0

    monkeypatch.setattr(editor, "ask", fake)
    with running(ws) as (s, req):

        def call(action="status", **options):
            return json.load(req("editor", dict(project="P", action=action, **options)))

        def run(mode, **options):
            call("start", mode=mode, message="cut", **options)
            for _ in range(900):
                status = call()
                if not status["active"]:
                    return status["history"][-1]
                time.sleep(0.1)
            pytest.fail("timeout")

        with pytest.raises(HTTPError):
            call("start", mode="shell")
        with pytest.raises(HTTPError):
            call("start", mode="feedback")
        assert run("chat")["reply"] == "OK"
        assert Versions(ws, "P").latest() is None
        first = run("edit")
        assert "error" not in first, first
        assert first["version"] == 1 and (ws.root / first["output"]).is_file()
        s.scan()
        f = next(f for f in s.files.values() if f["render"])
        req(
            "comment",
            {
                "project": "P",
                "file": f["id"],
                "text": "Shorten it",
                "category": "General",
                "priority": "Normal",
                "seconds": 0.2,
            },
        )
        second = run("feedback", version=1, file=f["id"])
        assert "error" not in second, second
        assert calls[-1]["open_comments"][0]["text"] == "Shorten it"
        assert Versions(ws, "P").get(2)["parent"] == 1
        assert "Approve" in run("export", version=2)["error"]
        assert json.load(req("editor", {"action": "status", "project": "Other"}))["history"] == []
        assert len(calls) == 3
        Versions(ws, "P").approve(2, "fixture approval")
        final = run("export", version=2)
        assert final.get("delivered") and (ws.root / final["output"]).is_file(), final


def test_editor_reject_unsafe_plan():
    from rawcut.dashboard.editor import validate

    for plan in [
        {"project": "Other", "video": [{}]},
        {"video": [{"asset": "../../outside.mp4"}]},
        {"video": [{"image": "02_REFERENCE_VIDEOS/P/study.png"}]},
        {"video": [{}], "captions": {"source": "file", "file": ".studio/dashboard.json"}},
        {"video": [{}], "rights": "personal"},
    ]:
        with pytest.raises(ValueError):
            validate(plan, "P", [])


def test_editor_stop(ws, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace

    from rawcut.dashboard import editor

    ops.new_project(ws, "P")
    waiting = threading.Event()

    def pause(payload, cancel):
        waiting.set()
        assert cancel.wait(5)
        return {"reply": "stale"}, {}, 0

    monkeypatch.setattr(editor, "ask", pause)
    with ThreadPoolExecutor(1) as pool:
        studio = SimpleNamespace(
            ws=ws,
            data={"projects": [{"name": "P", "intake": {}, "meta": {}, "style": None}]},
            stopping=threading.Event(),
            dirty=threading.Event(),
            files={},
            log=lambda line: None,
            submit=lambda name, p, fn: pool.submit(fn),
        )
        worker = editor.Editor(studio)
        body = {"project": "P", "action": "start", "mode": "edit", "message": "trim"}
        worker.request(body)
        assert waiting.wait(3)
        with pytest.raises(ValueError):
            worker.request(body)
        worker.request(dict(body, action="stop"))
    result = worker.request(dict(body, action="status"))
    assert not result["active"]
    assert result["history"][-1]["error"] == "Stopped"
    assert Versions(ws, "P").latest() is None
