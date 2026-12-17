"""Offline Pixabay contracts and a real local render. Only the opt-in test can contact Pixabay."""
from __future__ import annotations

import io
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image

from rawcut import cli, config, ops
from rawcut.errors import StudioError
from rawcut.jsonio import read_json, write_yaml
from rawcut.stock import pixabay as px

KEY = "TEST-ONLY-SECRET-901"
CDN = "https://cdn.pixabay.com/"


def video(i=10, duration=7, vertical=False):
    def variant(name, w, h):
        return dict(url=CDN + name + ".mp4", thumbnail=CDN + name + ".jpg", size=w * h,
                    width=h if vertical else w, height=w if vertical else h)
    return dict(id=i, pageURL=f"https://pixabay.com/videos/id-{i}/", tags="Metro, Delhi",
                duration=duration, user="Asha", user_id=33,
                videos=dict(large=variant("large", 3840, 2160), medium=variant("medium", 1920, 1080),
                            small=variant("small", 1280, 720), tiny=variant("tiny", 640, 360)))


def photo():
    return dict(id=45, pageURL="https://pixabay.com/photos/id-45/", user="Sam", user_id=8, tags="Cat",
                imageWidth=3000, imageHeight=4500, previewURL=CDN+"preview.jpg",
                webformatURL=CDN+"web.jpg", webformatWidth=427, webformatHeight=640, largeImageURL=CDN+"large.jpg")


def jpeg():
    stream = io.BytesIO()
    Image.new("RGB", (853, 1280), "teal").save(stream, "JPEG")
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(self, data, **headers):
        super().__init__(data)
        self.headers = headers


@pytest.fixture
def stub(monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", KEY)
    calls = []

    def install(hits, media=b"test-media"):
        def fake(req, timeout):
            url = req.full_url
            calls.append(url)
            if "/api/" in url:
                return Response(json.dumps({"hits": hits}).encode())
            return Response(jpeg() if url.endswith(".jpg") else media)
        monkeypatch.setattr(px, "urlopen", fake)
        return calls
    return install


def test_no_key(ws, monkeypatch):
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    for fn, arg in ((px.search, "train"), (px.fetch, 22)):
        with pytest.raises(StudioError) as err:
            fn(ws, arg)
        assert err.value.code == "E_PERMISSION" and "PIXABAY_API_KEY" in err.value.hint


def test_key_never_written(ws, stub, monkeypatch, capsys):
    calls = stub([video()])
    px.search(ws, "train", orientation="any")
    px.fetch(ws, 10)
    assert KEY in calls[0] and all(KEY not in u for u in calls[1:])

    def fail(req, timeout):
        raise URLError(req.full_url)
    monkeypatch.setattr(px, "urlopen", fail)
    assert cli.main(["--workspace", str(ws.root), "stock", "search", "rain", "--json"]) == 2
    captured = capsys.readouterr()
    assert KEY not in captured.out + captured.err
    stub([dict(video(), user=KEY)])
    with pytest.raises(StudioError):
        px.search(ws, "bad response")
    for p in ws.root.rglob("*"):
        assert KEY not in str(p)
        if p.is_file():
            assert KEY.encode() not in p.read_bytes()


def test_search_cache_and_numbered_sheet(ws, stub, monkeypatch):
    ops.new_project(ws, "Film")
    write_yaml(ws.project_state_dir("Film") / "intake.yaml", {"aspect": "16:9"})
    calls = stub([video(), video(11, 2), video(12, vertical=True), video(13)])
    def search():
        return px.search(ws, "Delhi metro", project="Film", per_page=5, min_duration=3, min_width=1000)
    result = search()
    assert result["count"] == 2
    assert [(x["number"], x["id"]) for x in result["candidates"]] == [(1, 10), (2, 13)]
    with Image.open(ws.abs(result["contact_sheet"])) as sheet:
        assert sheet.format == "PNG" and sheet.width == 2 * (380 + 8) + 8
    params = parse_qs(urlsplit(calls[0]).query)
    assert params["safesearch"] == ["true"] and params["min_width"] == ["1000"]
    assert "orientation" not in params and "min_duration" not in params
    monkeypatch.setenv("PIXABAY_API_KEY", "changed-key-321")
    now = px.time.time()
    monkeypatch.setattr(px.time, "time", lambda: now + 86399)
    assert search() == result and len(calls) == 3
    monkeypatch.setattr(px.time, "time", lambda: now + 86401)
    search()
    assert sum("/api/videos/" in u for u in calls) == 2


def test_video_rendition():
    h = video()
    assert px.choose_rendition(h, 1000, 700)["name"] == "small"
    assert px.choose_rendition(h, 1000, 900)["name"] == "medium"
    assert px.choose_rendition(h, 8000, 4000)["name"] == "large"
    h["videos"]["large"]["url"] = ""
    assert px.choose_rendition(h, 8000, 4000)["name"] == "medium"


def test_image_search_and_provenance(ws, stub):
    calls = stub([photo()])
    result = px.search(ws, "cat", kind="image", orientation="vertical")
    assert len(result["candidates"]) == 1 and "orientation=vertical" in calls[0]
    path = px.fetch(ws, 45, kind="image")
    assert path.name == "45_cat.jpg" and calls[-1].endswith("/large.jpg")
    prov = read_json(str(path) + ".provenance.json")
    assert prov["rendition"]["width"] == 853 and prov["rendition"]["size"] == path.stat().st_size
    assert prov["query"] == "cat" and prov["user_id"] == 8
    assert px.search(ws, "cat", kind="image", min_height=1920)["count"] == 0
    assert px.choose_rendition(dict(photo(), fullHDURL=CDN+"hd.jpg"), 1080, 1920)["name"] == "fullHD"


def test_429_and_exhausted_window(ws, monkeypatch, stub):
    sleeps, attempts = [], []
    monkeypatch.setattr(px.time, "sleep", sleeps.append)

    def fake(req, timeout):
        attempts.append(req)
        if len(attempts) == 1:
            raise HTTPError(req.full_url, 429, KEY, {"X-RateLimit-Reset": "4", "Retry-After": "2"}, None)
        return Response(b'{"hits":[]}', **{"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "7"})
    monkeypatch.setattr(px, "urlopen", fake)
    assert px.search(ws, "a")["count"] == 0
    assert px.search(ws, "b")["count"] == 0
    assert sleeps == pytest.approx([4, 7], abs=0.1) and len(attempts) == 3


def test_429_stops(ws, monkeypatch, stub):
    waits = []
    monkeypatch.setattr(px.time, "sleep", waits.append)
    def limited(req, timeout):
        raise HTTPError(req.full_url, 429, KEY, {}, None)
    monkeypatch.setattr(px, "urlopen", limited)
    with pytest.raises(StudioError) as exc:
        px.search(ws, "rain")
    assert KEY not in str(exc.value) and len(waits) == 2 and min(waits) > 1


def test_fetch_id_atomic_reuse(ws, stub, monkeypatch):
    calls = stub([video()])
    out = px.fetch(ws, 10)
    assert "id=10" in calls[0]
    assert out == ws.shared_misc_dir("Stock_Assets") / "pixabay/10_metro-delhi.mp4"
    assert out.read_bytes() == b"test-media"
    stamp = out.stat().st_mtime_ns
    assert px.fetch(ws, 10) == out and out.stat().st_mtime_ns == stamp and len(calls) == 2
    prov = read_json(str(out) + ".provenance.json")
    assert prov["source"] == "pixabay" and prov["author"] == "Asha" and prov["id"] == 10
    assert prov["pageURL"] == video()["pageURL"] and prov["tags"] == video()["tags"]
    assert prov["fetched_at"] and prov["restrictions"] and prov["license_url"] == px.LICENSE_URL
    assert prov["commercial_use"] is True and prov["attribution_required"] is False
    assert prov["rendition"]["name"] == px.choose_rendition(video(), *px.output_size(ws, None))["name"]
    stub([video(11)], media=b"")
    with pytest.raises(StudioError):
        px.fetch(ws, 11)
    assert not list(out.parent.glob("11*")) and not list(out.parent.glob(".stock-*"))


@pytest.mark.integration
def test_cli_overlay_word_render_deliver(ws, stub, capsys):
    from explainer_fixtures import P, make_vo_project
    from rawcut.fixtures import _ff
    from rawcut.ingest import find_asset, load_inventory
    ws, _ = make_vo_project(ws)
    clip = ws.raw_dir(P) / "identical.mp4"
    _ff("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=2", "-c:v", "libx264", clip)
    stub([video()], clip.read_bytes())
    pf = ws.project_state_dir(P) / "plans/draft.yaml"
    plan = dict(output=dict(width=320, height=180), video=[dict(id="base", color="#345678", duration=2)],
                audio=dict(voiceover=[dict(asset="vo.wav", **{"in": 0.5})]))
    write_yaml(pf, plan)
    args = ["--workspace", str(ws.root), "stock"]
    assert cli.main(args + ["search", "Delhi metro", "-p", P, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1
    assert cli.main(args + ["fetch", "10", "-p", P, "--json"]) == 0
    rel = json.loads(capsys.readouterr().out)["path"]
    assert find_asset(ws, P, load_inventory(ws, P), rel)["path"] == rel
    plan["overlays"] = [dict(asset=rel, at="word:race", duration=1, note="Match the commute")]
    write_yaml(pf, plan)
    cfg = config.load(ws)
    built = ops.build(ws, P, ws.rel(pf), cfg)
    tl = read_json(ws.abs(built["timeline"]))
    assert tl["rights"] == "commercial" and tl["tracks"]["overlay"][0]["tl_in"] == 15
    rendered = ops.render(ws, P, 1, cfg, quality="draft")
    frame = ws.root / "test.png"
    _ff("-ss", "1", "-i", ws.abs(rendered["output"]), "-frames:v", "1", frame)
    with Image.open(frame) as im:
        assert im.getpixel((160, 90))[0] > 220
    qc = ops.review(ws, P, 1, cfg)
    assert qc["technical_pass"], qc["failures"]
    shots = read_json(ws.abs(qc["review_packet"]["stock_shots"]))
    assert shots[0]["query"] == "Delhi metro" and shots[0]["why"] == "Match the commute"
    assert shots[0]["id"] == 10 and shots[0]["number"] == 1
    delivery = ops.deliver(ws, P, 1, cfg, editable=False)
    paths = {item["kind"]: ws.abs(item["path"]) for item in delivery["files"]}
    folder = paths["video"].parent
    assert folder.name == "v001"
    report = read_json(folder / "License_Report.json")
    assert {row["source"] for row in report["assets"]} == {"own", "pixabay"}
    assert "Asha via Pixabay" in (folder / "Credits.txt").read_text()
    assert rel in (folder / "Asset_Sources.csv").read_text()
    original = paths["license_report"].read_bytes()
    plan["overlays"] = []
    plan["rights"] = "personal"
    write_yaml(pf, plan)
    ops.build(ws, P, ws.rel(pf), cfg)
    ops.render(ws, P, 2, cfg, quality="draft")
    ops.deliver(ws, P, 2, cfg, editable=False, force=True)
    assert paths["license_report"].read_bytes() == original
    second = read_json(folder.parent / "v002/License_Report.json")
    assert second["rights"] == "personal" and all(x["source"] != "pixabay" for x in second["assets"])


@pytest.mark.skipif(not os.environ.get("PIXABAY_API_KEY", "").strip(), reason="live Pixabay needs PIXABAY_API_KEY")
def test_live_pixabay(ws):
    from conftest import mark_tested
    result = px.search(ws, "mountain", per_page=3, orientation="any")
    assert result["count"] and ws.abs(result["contact_sheet"]).is_file()
    assert any(not c.get("preview_missing") for c in result["candidates"])
    mark_tested("pixabay", "live video search and thumbnail sheet")


def test_shared_media_project_queries_and_duplicate_guard(ws, stub):
    from rawcut import stock
    calls = stub([video()])
    for project, query in (("P1", "city traffic"), ("P2", "Delhi metro")):
        ops.new_project(ws, project)
        px.search(ws, query, project=project, orientation="any")
        path = px.fetch(ws, 10, project=project)
    assert sum(u.endswith(".mp4") for u in calls) == 1
    assert read_json(str(path) + ".provenance.json")["query"] == "city traffic"
    clip = {"id": "frame", "tl_in": 30, "path": ws.rel(path)}
    tl = {"project": "P2", "format": {"fps": "30/1"}, "tracks": {"overlay": [clip]}}
    assert stock.shots(ws, tl)[0]["query"] == "Delhi metro"
    tl["tracks"]["video"] = [dict(clip, tl_in=0)]
    with pytest.raises(StudioError, match="appears more than once"):
        stock.shots(ws, tl)


def test_doctor_key_and_live_evidence_are_independent(monkeypatch):
    from rawcut.tools import capability_report
    monkeypatch.setenv("PIXABAY_API_KEY", KEY)
    evidence = capability_report()["capabilities"]["pixabay"]
    assert evidence["available"] and evidence["key_present"] and not evidence["live_api_tested"]
    assert KEY not in json.dumps(evidence)
    monkeypatch.delenv("PIXABAY_API_KEY")
    evidence = capability_report({"pixabay": "live video search"})["capabilities"]["pixabay"]
    assert not evidence["available"] and evidence["live_api_tested"]
