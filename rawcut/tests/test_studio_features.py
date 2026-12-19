"""Regression tests for the feedback, review, visual search, VFX and external service paths."""
import base64
import io
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest
from PIL import Image

from rawcut import analytics, config, generation, licenses, ops, qc, rules, vfx
from rawcut.errors import StudioError
from rawcut.fixtures import _ff
from rawcut.jsonio import read_json, read_jsonl, write_yaml
from rawcut.learn import Knowledge
from rawcut.sound import library
from rawcut.state import Versions
from rawcut.stock import local, pexels


def project(ws, ids=()):
    ops.new_project(ws, "P")
    write_yaml(ws.raw_dir("P") / "project.yaml", {"user": "A"})
    ops.intake(ws, "P", "Test", config.load(ws))
    write_yaml(ws.root / "p.yaml", {"output": {"width": 320, "height": 180},
                                   "video": [{"color": "#ff8822", "duration": 2}], "knowledge_applied": list(ids)})
    return ops.build(ws, "P", "p.yaml", config.load(ws))["version"]


def preference(kn, user="A"):
    return kn.add(kind="explicit_preference", category="motion", rule="Max duration 1s", confirmed=True,
                  scope={"user": user})["id"]


def test_scored_once_per_edit_and_user(ws):
    kn = Knowledge(ws)
    rid, other = preference(kn), preference(kn, "B")
    v = project(ws, [rid, rid, other])
    assert kn.get(other)["metrics"]["applied"] == 0
    assert kn.get(rid)["metrics"]["applied"] == 1
    assert rid in ops.context_pack(ws, "P", config.load(ws))
    assert other not in ops.context_pack(ws, "P", config.load(ws))
    for _ in range(2):
        ops.revise(ws, "P", v, "Text bada karo")
    assert kn.get(rid)["metrics"]["revised_after_apply"] == 1
    for _ in range(2):
        ops.approve(ws, "P", v, "good")
    m = kn.get(rid)["metrics"]
    assert (m["accepted"], m["revised_after_apply"], m["acceptance_rate"]) == (1, 0, 1)
    events = read_jsonl(ws.knowledge_dir / "feedback.jsonl")
    assert len({e["id"] for e in events}) == 4
    assert len({e["proposal_id"] for e in events}) == 2
    r = kn.get(events[0]["proposal_id"])
    assert r["status"] == "candidate" and r["scope"] == {"project": "P", "user": "A"}
    assert len(r["evidence"]) == 2 and "size" in r["rule"]


def test_advisory_qc(ws):
    kn = Knowledge(ws)
    rid = preference(kn)
    project(ws)
    v, tl = ops.load_timeline(ws, "P", 1)
    fb = kn.feedback("P", v, "Text at least 80px")
    ck = qc.Checks()
    report = {"width": 160, "graphics": {"components": [{"text_boxes": [{"size_px": 40}]}]}}
    rules.learned_checks(ck, ws, "P", tl, report, 55)
    assert [(c["id"], c["status"]) for c in ck.items] == [("L-"+rid, "warn")]
    kn.promote(fb["proposal_id"], "keep")
    ck = qc.Checks()
    rules.learned_checks(ck, ws, "P", tl, report, 55)
    assert next(c for c in ck.items if c["name"] == "min_text_px")["status"] == "pass"
    assert ck.passed
    assert kn.edit(rid, rule="Hold titles 2s")["check"]["metric"] == "min_title_s"
    with pytest.raises(StudioError):
        kn.edit(rid, check="min_text_px=NaN")


@pytest.mark.parametrize("metric", rules.UNITS)
def test_typed_checks(metric):
    assert rules.parse_check(metric + "=10") == {"metric": metric, "value": 10}
    assert rules.infer_check("Never hold titles 2s") is None


def test_analytics_idempotent_and_scoped(ws, monkeypatch):
    rid = preference(Knowledge(ws))
    project(ws, [rid])
    project(ws)
    monkeypatch.setenv("YOUTUBE_API_KEY", "secretY")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "secretI")

    def api(url, headers):
        if "youtube" in url:
            assert "secretY" in headers.values() and "secretY" not in url
            return {"items": [{"id": "vid", "statistics": {"viewCount": "31", "likeCount": "0"}}]}
        assert "Bearer secretI" in headers.values() and "secretI" not in url
        return {"data": [{"name": "views", "values": [{"value": 55}]}]}

    monkeypatch.setattr(analytics, "request_json", api)
    analytics.record(ws, "P", 1, "youtube", "vid", {"views": 9})
    analytics.record(ws, "P", 1, "youtube", "vid")
    analytics.record(ws, "P", 2, "youtube", "other", {"views": 0})
    analytics.record(ws, "P", 2, "instagram", "987")
    with pytest.raises(StudioError):
        analytics.record(ws, "P", 2, "youtube", "vid", {"views": 100})
    with pytest.raises(StudioError):
        analytics.record(ws, "P", 2, "instagram", "999", {"views": -1})
    r = analytics.report(ws, "P")
    assert len(r["posts"]) == 3
    assert r["comparisons"] == [dict(platform="youtube", rule=rid, posts=1, median_views=31, other_posts=1,
                                     other_median=0)]
    assert "median views 31" in ops.context_pack(ws, "P", config.load(ws))
    assert not Versions(ws, "P").is_protected(1)
    assert "secret" not in (ws.knowledge_dir / "analytics.jsonl").read_text()


def png(size=(768, 1024)):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, format="PNG")
    return out.getvalue()


def test_generation_limits_and_provenance(ws, monkeypatch):
    project(ws)
    calls = []
    monkeypatch.setenv("FAL_KEY", "secretF")
    quote = dict(confidence="exact", status="complete", currency="USD", cost_total="0.03")

    def request(url, headers, body):
        calls.append(url)
        assert headers["Authorization"] == "Key secretF"
        if url == generation.ESTIMATE:
            return quote
        assert body["enable_safety_checker"]
        return {"images": [{"url": "data:image/png;base64," + base64.b64encode(png()).decode()}],
                "has_nsfw_concepts": [False]}

    monkeypatch.setattr(generation, "request_json", request)
    with pytest.raises(StudioError):
        generation.generate(ws, "P", "sun", "1", execute=True)
    assert not calls
    write_yaml(ws.project_state_dir("P") / "intake.yaml",
               dict(permissions=dict(paid_generation=True, cloud_upload=True, generation_budget_usd=0.05)))
    assert not generation.generate(ws, "P", "sun", "0.05")["executed"]
    for value in ("-1", "NaN", "0", "0.02"):
        with pytest.raises(StudioError):
            generation.generate(ws, "P", "sun", value, execute=True)
    quote["confidence"] = "approximate"
    with pytest.raises(StudioError):
        generation.generate(ws, "P", "sun", "1", execute=True)
    quote["confidence"] = "exact"
    output = generation.generate(ws, "P", "sun", "1", execute=True)
    assert output["remaining_usd"] == "0.02" and ws.abs(output["path"]).exists()
    meta = licenses.resolve(ws, output["path"], "image")
    assert meta["synthetic"] and meta["commercial_use"] == "unknown"
    assert "secretF" not in ws.abs(output["path"] + ".provenance.json").read_text()
    with pytest.raises(StudioError):
        generation.generate(ws, "P", "rain", "1", execute=True)
    assert sum(url != generation.ESTIMATE for url in calls) == 1
    # A refreshed intake must not retain an old grant after permission is revoked.
    write_yaml(ws.raw_dir("P") / "project.yaml", {"permissions": {"paid_generation": False}})
    ops.intake(ws, "P", None, config.load(ws))
    calls.clear()
    with pytest.raises(StudioError):
        generation.generate(ws, "P", "sun", "1", execute=True)
    assert not calls


def test_pexels_photo_cache_and_credits(ws, monkeypatch):
    project(ws)
    calls = []
    monkeypatch.setenv("PEXELS_API_KEY", "secretP")
    hit = {"id": 7, "width": 320, "height": 180, "url": "https://www.pexels.com/photo/7",
           "photographer": "Test", "src": {"medium": "https://images.pexels.com/a",
                                          "original": "https://images.pexels.com/b"}}

    def api(url, headers):
        calls.append(url)
        assert headers == {"Authorization": "secretP"} and "secretP" not in url
        return {"photos": [hit]} if "search" in url else hit

    def media(url, timeout):
        data = io.BytesIO(png((320, 180)))
        data.headers = {}
        return data

    monkeypatch.setattr(pexels, "request_json", api)
    monkeypatch.setattr(pexels, "urlopen", media)
    for _ in range(2):
        result = pexels.search(ws, "sun", kind="image", project="P", orientation="horizontal")
        assert result["count"] == 1 and ws.abs(result["contact_sheet"]).is_file()
    assert len(calls) == 1
    photo = pexels.fetch(ws, 7, project="P", kind="image")
    meta = licenses.resolve(ws, photo, "image")
    assert meta["source"] == "pexels" and meta["query"] == "sun" and "Test" in meta["attribution"]
    assert all("secretP" not in f.read_text() for f in ws.root.rglob("*.json"))
    with pytest.raises(StudioError):
        pexels._media("https://example.org/wrong")


def test_licensed_library(ws):
    for name in library.CATALOG:
        path = library.install(ws, name)
        assert path == library.install(ws, name)
        assert licenses.resolve(ws, path, library.CATALOG[name][0])["commercial_use"] is True
    assert licenses.resolve(ws, library.install(ws, "carefree"), "music")["attribution_required"]
    with pytest.raises(StudioError):
        library.install(ws, "../invalid")


@pytest.mark.integration
def test_review_server_and_frame_check(ws):
    from rawcut.review_server import create_server
    project(ws)
    path = ws.out_dir("P", "Drafts") / "preview.mp4"
    _ff("-f", "lavfi", "-i", "color=c=orange:s=320x180:r=24:d=2", "-c:v", "libx264", path)
    assert qc.frame_coverage(path, 2)["ranges"][0]["end"] == 2
    banner = path.with_name("banner.mp4")
    _ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2", "-vf",
        "drawbox=color=black:x=0:y=30:w=320:h=120:t=fill", "-c:v", "libx264", banner)
    assert not qc.frame_coverage(banner, 2)["ranges"]
    assert qc.frame_coverage(banner, 2, explainer=True)["ranges"]
    Versions(ws, "P").add_render(1, {"path": ws.rel(path), "preview": True})
    server, url = create_server(ws, "P")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert b"<video" in urlopen(url).read()
        req = Request(url+"video", headers={"Range": "bytes=5-25"})
        with urlopen(req) as r:
            assert r.status == 206 and r.read() == path.read_bytes()[5:26]
        headers = {"Content-Type": "application/json", "Origin": url.split("/", 3)[0]+"//"+url.split("/")[2]}
        for at in (-1, 100, float("nan"), True):
            with pytest.raises(HTTPError) as exc:
                urlopen(Request(url+"comments", json.dumps(dict(text="a", seconds=at)).encode(), headers))
            assert exc.value.code == 400
        data = json.dumps(dict(text="text bada karo", seconds=1.25)).encode()
        with pytest.raises(HTTPError):
            urlopen(Request(url+"comments", data, dict(headers, Origin="https://example.org")))
        response = json.load(urlopen(Request(url+"comments", data, headers)))
        assert json.load(urlopen(url+"comments"))["comments"] == [response]
        assert "1.25s" in ops.context_pack(ws, "P", config.load(ws))
        assert Knowledge(ws).get(response["proposal_id"])["source"]["render"] == ws.rel(path)
        assert not Versions(ws, "P").is_protected(1)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_tracking_and_occlusion():
    pytest.importorskip("cv2")
    rng = np.random.default_rng(5)
    patch = rng.integers(0, 255, size=(10, 10, 3), dtype=np.uint8)
    tracker = vfx.Tracker((10, 10, 10, 10))
    for x in (10, 18, 23):
        rgb = np.zeros((60, 80, 3), np.uint8)
        rgb[10:20, x:x+10] = patch
        assert tracker.update(rgb)[0][0] == x
    assert tracker.update(np.zeros_like(rgb))[0] is None
    alpha = np.zeros(rgb.shape[:2])
    alpha[:, :40] = 1
    result = vfx.composite(rgb, alpha, np.ones_like(alpha))
    assert np.array_equal(result[:, :40], rgb[:, :40]) and (result[:, 40:] == 255).all()
    assert (vfx.composite(rgb, alpha)[:, :40, 3] == 255).all()


@pytest.mark.integration
def test_local_search_and_mask(ws):
    from rawcut.config import skill_path
    if not all((local.MODEL / name).exists() for name in local.FILES) or not skill_path("vendor", "human.onnx").exists():
        pytest.skip("setup.sh --vision")
    project(ws)
    for i, color in enumerate(("red", "blue")):
        _ff("-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=12:d=1", "-c:v", "libx264", ws.raw_dir("P")/f"{i}.mp4")
    result = local.search(ws, "a solid blue background", project="P")
    assert result["candidates"][0]["path"].endswith("1.mp4")
    assert ws.abs(result["contact_sheet"]).is_file()
    out = vfx.make(ws, "P", "cutout", "1.mp4")
    assert out["frames"] == 12
    assert vfx.probe(ws.abs(out["asset"]))["video"]["pix_fmt"].startswith("yuva")
    assert vfx.make(ws, "P", "behind", "1.mp4", text="HELLO")["frames"] == 12
    write_yaml(ws.root / "overlay.yaml", dict(output=dict(width=320, height=180, fps=12),
               video=[dict(color="#ff0000", duration=1)],
               overlays=[dict(asset=out["asset"], at=0, duration=1)]))
    v = ops.build(ws, "P", "overlay.yaml", config.load(ws))["version"]
    path = ops.render(ws, "P", v, config.load(ws), quality="draft")["output"]
    result = local._sample(ws.abs(path), 0.25)
    assert np.asarray(result)[:, :, 0].mean() > 230  # transparent overlay preserves red background


def test_cli_user_scope_and_rule_edit(ws, capsys):
    from rawcut.cli import main
    project(ws)
    args = ["--json", "--workspace", str(ws.root)]
    assert main(args + ["intake", "-p", "P", "--user", "studio-user"]) == 0
    assert json.loads(capsys.readouterr().out)["data"]["user"] == "studio-user"
    assert main(args + ["learn", "feedback", "--project", "P", "--text", "title too short"]) == 0
    rid = json.loads(capsys.readouterr().out)["proposal_id"]
    assert main(args + ["learn", "edit", rid, "--scope-user", "studio-user", "--check", "min_title_s=2"]) == 0
    rule = json.loads(capsys.readouterr().out)
    assert rule["check"]["metric"] == "min_title_s" and rule["scope"] == {"user": "studio-user"}


@pytest.mark.integration
def test_pexels_video_fetch_and_credit(ws, monkeypatch):
    project(ws)
    monkeypatch.setenv("PEXELS_API_KEY", "secretP")
    clip = ws.root / "test.mp4"
    _ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2", "-c:v", "libx264", clip)
    hit = dict(id=5, url="https://www.pexels.com/video/5", duration=2, user={"name": "Studio"},
               image="https://images.pexels.com/image.jpg",
               video_files=[dict(width=320, height=180, file_type="video/mp4", link="https://videos.pexels.com/5.mp4")])

    def media(url, timeout):
        data = io.BytesIO(clip.read_bytes() if url.endswith("mp4") else png((320, 180)))
        data.headers = {}
        return data

    monkeypatch.setattr(pexels, "urlopen", media)
    monkeypatch.setattr(pexels, "request_json", lambda url, h: {"videos": [hit]} if "search" in url else hit)
    assert not pexels.search(ws, "sun", project="P", min_duration=3, orientation="any")["count"]
    assert pexels.search(ws, "sun", project="P", orientation="any")["count"] == 1
    path = pexels.fetch(ws, 5, project="P")
    assert pexels.fetch(ws, 5, project="P") == path
    write_yaml(ws.root / "use.yaml", dict(video=[dict(asset=ws.rel(path), note="Sunset establishing shot")]))
    version = ops.build(ws, "P", "use.yaml", config.load(ws))["version"]
    tl = ops.load_timeline(ws, "P", version)[1]
    assert tl["provenance"]["stock_shots"][0]["source"] == "pexels"
    assert licenses.manifest(ws, tl)["assets"][0]["query"] == "sun"


@pytest.mark.integration
def test_licensed_explainer_build_and_mix(ws):
    from explainer_fixtures import P, make_vo_project
    from rawcut.jsonio import read_yaml
    from rawcut.render import Renderer
    ws, pf = make_vo_project(ws)
    plan = read_yaml(pf)
    plan["explainer"].update(theme="sunset", sound={"library": "licensed"})
    write_yaml(pf, plan)
    cfg = config.load(ws)
    version = ops.build(ws, P, ws.rel(pf), cfg)["version"]
    tl = ops.load_timeline(ws, P, version)[1]
    manifest = licenses.manifest(ws, tl)
    assert not licenses.issues(manifest)["non_commercial"]
    assert {"Kenney", "incompetech", "OpenGameArt"} <= {r["source"] for r in manifest["assets"]}
    licenses.write_reports(ws, ws.out_dir(P, "Reports"), manifest)
    assert "Kevin MacLeod" in (ws.out_dir(P, "Reports") / "Credits.txt").read_text()
    audio, info = Renderer(ws, P, tl, cfg=cfg).audio_mix()
    assert audio.exists() and info["loudnorm"]["applied"]


def test_reservation_serializes_concurrent_spending(ws):
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal
    project(ws)

    def reserve(i):
        try:
            generation._reserve(ws, "P", Decimal("0.035"), Decimal("0.1"), str(i))
            return True
        except StudioError as e:
            assert e.code == "E_PERMISSION"
            return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(reserve, range(8))) == 2
    assert len(read_json(ws.project_state_dir("P") / "generation.json")) == 2
