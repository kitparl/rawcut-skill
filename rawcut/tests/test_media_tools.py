"""Multicam, narration and dubbing, local images, upscaling, page recording and 3D scenes."""
import http.server
import json
import threading
import wave

import numpy as np
import pytest
from PIL import Image

from conftest import mark_tested
from rawcut import capture, config, licenses, local_image, multicam, ops, upscale
from rawcut.errors import StudioError
from rawcut.fixtures import _ff
from rawcut.jsonio import read_json, read_yaml, write_yaml
from rawcut.probe import probe
from rawcut.voice import synth

SR = 48000


def _wav(path, x, rate=SR):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def _talk(rng, seconds, spans):
    """Speech-like noise: syllable-sized bursts inside `spans`, silence elsewhere."""
    x = np.zeros(int(seconds * SR))
    for a, b in spans:
        t = a
        while t < b:
            n = rng.uniform(0.08, 0.22)
            i, k = int(t * SR), int(min(n, b - t) * SR)
            x[i:i + k] += (rng.normal(size=k) * np.hanning(k) * rng.uniform(0.5, 1))[: len(x) - i]
            t += n + rng.uniform(0.03, 0.12)
    return x * 0.25


TURNS = [(0.5, 8), (8.6, 16), (16.5, 25), (25.6, 33), (33.5, 41)]
OFFSET = 1.372            # camera B started this much earlier than camera A


@pytest.fixture(scope="module")
def two_mics():
    rng = np.random.default_rng(4)
    a = _talk(rng, 46, TURNS[::2])
    b = _talk(rng, 46, TURNS[1::2])
    hiss = lambda: rng.normal(size=46 * SR) * 0.0008
    return a + b * 0.12 + hiss(), b + a * 0.12 + hiss(), a, b


def _cams(ws, left, right):
    ops.new_project(ws, "P")
    folder = ws.raw_dir("P")
    k = int(OFFSET * SR)
    for name, sound, color in (("A.mp4", left[k:k + 42 * SR], "red"), ("B.mp4", right[:43 * SR], "blue")):
        _wav(folder / "t.wav", sound)
        _ff("-f", "lavfi", "-i", f"color={color}:s=320x180:r=30", "-i", folder / "t.wav", "-shortest", "-c:v", "libx264",
            "-c:a", "aac", "-b:a", "192k", folder / name)
        (folder / "t.wav").unlink()


def test_multicam_follows_the_speaker(ws, two_mics):
    _cams(ws, *two_mics[:2])
    r = multicam.make(ws, "P", ["A.mp4", "B.mp4"], config.load(ws), profile="landscape")
    cam = r["cameras"][1]
    assert abs(cam["offset"] - OFFSET) < 0.02 and abs(cam["rate"] - 1) < 5e-4
    assert r["mode"] == "speaker" and "own microphone" in r["audio"]
    plan = read_yaml(ws.abs(r["plan"]))
    assert [v["id"][:4] for v in plan["video"]] == ["cam1", "cam2", "cam1", "cam2", "cam1"]
    starts = np.cumsum([0] + [v["out"] - v["in"] for v in plan["video"]])[1:-1]
    truth = [t[0] - OFFSET for t in TURNS[1:]]
    assert np.abs(starts - truth).max() < 0.9
    v = ops.build(ws, "P", r["plan"], config.load(ws))["version"]
    _, tl = ops.load_timeline(ws, "P", v)
    clips = tl["tracks"]["video"]
    assert all(x["tl_out"] == y["tl_in"] for x, y in zip(clips, clips[1:]))
    # every angle shows the same instant: source time minus the camera offset equals timeline time
    for c in clips:
        off = cam["offset"] if c["path"].endswith("B.mp4") else 0
        assert abs(c["src_in_us"] / 1e6 - off - c["tl_in"] / 30) < 0.04
    mark_tested("multicam", "two cameras synced by sound, speaker switching")


def test_multicam_shared_sound_uses_one_track(ws, two_mics):
    both = two_mics[2] + two_mics[3]
    _cams(ws, both, both)
    r = multicam.make(ws, "P", ["A.mp4", "B.mp4"], config.load(ws))
    plan = read_yaml(ws.abs(r["plan"]))
    assert r["mode"] == "cadence" and len(plan["audio"]["voiceover"]) == 1
    assert all(v["audio"] == "mute" for v in plan["video"])
    assert all(v["out"] - v["in"] >= 1.9 for v in plan["video"]) and r["shots"] > 4
    with pytest.raises(StudioError):
        multicam.make(ws, "P", ["A.mp4", "A.mp4"], config.load(ws))


def test_unrelated_sound_is_refused(two_mics):
    rng = np.random.default_rng(9)
    other = _talk(rng, 46, [(1, 12), (14, 30), (31, 44)])
    with pytest.raises(StudioError, match="recognizable"):
        multicam.align(two_mics[2][::6].astype(np.float32), other[::6].astype(np.float32))


def test_clock_drift_is_measured():
    rng = np.random.default_rng(2)
    x = _talk(rng, 400, [(1, 399)])[::6]
    t = np.arange(len(x)) / multicam.SR
    cam = np.interp(t / 1.0001 - 0.5, t, x, left=0, right=0)   # 0.5 s late, clock 100 ppm fast
    r = multicam.align(x.astype(np.float32), cam.astype(np.float32))
    for at in (20, 380):
        assert abs(r["offset"] + r["rate"] * at - (at + 0.5) * 1.0001) < 0.01


def test_dub_lines_never_overlap():
    cues = [{"start": 0, "end": 1, "text": "ek"}, {"start": 1.1, "end": 2, "text": "do."},
            {"start": 2.1, "end": 3, "text": "teen"}, {"start": 8, "end": 9, "text": "chaar"}]
    lines = synth.sentences(cues)
    assert [x["text"] for x in lines] == ["ek do.", "teen", "chaar"]
    starts = synth.schedule(lines, [3.0, 1.0, 1.0])
    assert starts == [0, 3.0 + synth.GAP_S, 8]


def test_voice_choice_and_money():
    assert synth.pick_voice("यह database है", None) == "hf_alpha"
    assert synth.pick_voice("This is a database", None) == "af_heart"
    for text, voice in (("yeh database hai", "hm_omega"), ("यह है", "af_heart"), ("hi", "nobody")):
        with pytest.raises(StudioError):
            synth.pick_voice(text, voice)
    assert synth.spoken("₹1,000 बचे", "hf_alpha") == "1000 रुपये बचे"


@pytest.mark.skipif(not synth.available(), reason="setup.sh --voice")
def test_narrate_and_dub(ws):
    ops.new_project(ws, "P")
    r = synth.narrate(ws, "P", "नमस्ते दोस्तों, आज हम race condition समझेंगे।")
    info = read_json(ws.abs(r["path"] + ".provenance.json"))
    assert 2 < r["seconds"] < 8 and info["synthetic"] is True
    row = licenses.resolve(ws, r["path"], "voiceover")
    assert row["commercial_use"] is True and row["synthetic"] is True
    srt = ws.misc_dir("P") / "en.srt"
    srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nThe balance is one thousand rupees.\n\n"
                   "2\n00:00:03,200 --> 00:00:04,000\nTwo people try to withdraw eight hundred at exactly the same moment.\n\n"
                   "3\n00:00:12,000 --> 00:00:14,000\nThat is the bug.\n")
    d = synth.dub(ws, "P", ws.rel(srt), voice="am_michael")
    x = synth._read(ws.abs(d["path"]))
    rms = lambda a, b: float(np.sqrt((x[int(a * synth.RATE):int(b * synth.RATE)] ** 2).mean()))
    assert rms(0, 0.95) == 0 and rms(1.0, 2.5) > 0.01 and rms(12, 13) > 0.01
    assert rms(10.5, 11.9) < 1e-4
    with pytest.raises(StudioError):
        synth.narrate(ws, "P", "नमस्ते दोस्तों, आज हम race condition समझेंगे।")
    mark_tested("kokoro", "Hindi narration and an English dub aligned to subtitles")


def test_local_image_validation(ws, monkeypatch):
    ops.new_project(ws, "P")
    with pytest.raises(StudioError):
        local_image.generate(ws, "P", " ")
    monkeypatch.setattr(local_image, "available", lambda: False)
    with pytest.raises(StudioError, match="not installed"):
        local_image.generate(ws, "P", "a bowl")


def test_local_image_records_provenance(ws, monkeypatch):
    ops.new_project(ws, "P")
    monkeypatch.setattr(local_image, "available", lambda: True)

    def fake(cmd, env=None, timeout=None, check=True):
        if "sysctl" in str(cmd[0]):
            return local_image.proc.Result(0, b"Apple M1 Pro", b"", 0.0)
        assert env["HF_HUB_OFFLINE"] == "1"
        cmd = [str(c) for c in cmd]
        assert "float16" in cmd
        Image.new("RGB", (1024, 1024), "teal").save(cmd[cmd.index("--output") + 1])
        return local_image.proc.Result(0, b"", b"", 1.0)
    monkeypatch.setattr(local_image.proc, "run", fake)
    r = local_image.generate(ws, "P", "a teal square", size="square", seed=3)
    row = licenses.resolve(ws, r["path"], "image")
    assert row["synthetic"] is True and row["commercial_use"] is True and r["cost_usd"] == 0


@pytest.mark.skipif(not upscale.model_path().is_file(), reason="setup.sh --upscale")
def test_upscale(ws):
    ops.new_project(ws, "P")
    folder = ws.raw_dir("P")
    yy, xx = np.mgrid[0:300, 0:420]
    base = np.stack([xx / 420, yy / 300, 0.5 + 0.4 * np.sin(xx / 9) * np.sin(yy / 9)], -1)
    Image.fromarray((base * 255).astype(np.uint8)).save(folder / "a.png")
    r = upscale.make(ws, "P", "a.png")
    out = np.asarray(Image.open(ws.abs(r["path"])).convert("RGB"), dtype=np.float32)
    assert out.shape == (600, 840, 3)
    small = np.asarray(Image.open(ws.abs(r["path"])).resize((420, 300), Image.Resampling.BOX), dtype=np.float32)
    assert np.abs(small - base * 255).mean() < 6
    # a seam would show as a jump at the 232 px tile boundary (464 px in the output) that its neighbours lack
    step = np.abs(np.diff(out[..., 0], axis=1)).mean(axis=0)
    assert step[463] < step[440:490].max() * 1.5 + 1
    _ff("-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1", "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", folder / "v.mp4")
    v = upscale.make(ws, "P", "v.mp4", scale=4, end=0.5)
    info = probe(ws.abs(v["path"]))
    assert (info["video"]["display_width"], v["frames"], bool(info["audio"])) == (640, 5, True)
    with pytest.raises(StudioError):
        upscale.make(ws, "P", "v.mp4", max_seconds=0.2)
    mark_tested("upscaler", "seam-free still and a short clip with sound")


PAGE = b"""<!doctype html><meta name=viewport content="width=device-width"><style>body{margin:0;font:20px sans-serif}
div{height:700px;padding:40px}#b{font-size:30px;padding:20px}@keyframes m{to{transform:translateX(200px)}}
i{display:block;width:40px;height:40px;background:#f0f;animation:m 2s linear infinite}</style>
<div style="background:#fff"><i></i><button id=b onclick="document.body.style.filter='invert(1)';this.textContent='Done'">Start now</button>
<input id=q></div><div id=end style="background:#0a0">End</div>"""


@pytest.fixture
def site():
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/app?token=secret"
    srv.shutdown()


@pytest.mark.remotion
@pytest.mark.skipif(not capture.available(), reason="setup.sh --remotion")
def test_capture(ws, site, tmp_path):
    ops.new_project(ws, "P")
    steps = ws.project_state_dir("P") / "steps.yaml"
    write_yaml(steps, [{"wait": 0.5}, {"click": "Start now"}, {"type": {"into": "#q", "text": "hi"}},
                       {"zoom": {"to": "#b", "scale": 2, "duration": 0.5}}, {"zoom": {"duration": 0.3}},
                       {"scroll": {"to": "#end", "duration": 0.6}}, {"wait": 0.3}])
    r = capture.make(ws, "P", site, steps_file=ws.rel(steps), own=True)
    info = probe(ws.abs(r["path"]))
    assert r["size"] == "1080x1920" and info["video"]["display_width"] == 1080
    assert abs(info["duration"] - r["seconds"]) < 0.1
    side = ws.abs(r["path"] + ".provenance.json").read_text()
    assert "secret" not in side and json.loads(side)["commercial_use"] is True
    for name, at in (("first", 0.1), ("last", r["seconds"] - 0.1)):
        _ff("-ss", at, "-i", ws.abs(r["path"]), "-frames:v", 1, tmp_path / f"{name}.png")
    first, last = (np.asarray(Image.open(tmp_path / f"{n}.png").convert("RGB"), dtype=float) for n in ("first", "last"))
    assert first[1200:1400].mean() > 240                        # white page
    assert last[..., 0].mean() > 180 and last[..., 1].mean() < 160   # clicked (inverted) and scrolled to the green block
    write_yaml(steps, [{"click": "No such button"}])
    with pytest.raises(StudioError, match="step 1"):
        capture.make(ws, "P", site, steps_file=ws.rel(steps))
    mark_tested("page_capture", "click, type, zoom and scroll on a local page")


@pytest.mark.parametrize("bad", ["file:///etc/passwd", "ftp://x.y", "https://me:pw@x.y", "x.y"])
def test_capture_addresses(ws, bad):
    ops.new_project(ws, "P")
    with pytest.raises(StudioError):
        capture.make(ws, "P", bad)


@pytest.mark.parametrize("bad", [[], [{"run": "x"}], [{"wait": 99}], [{"wait": True}], [{"scroll": {"to": "", "duration": 1}}],
                                 [{"type": {"into": "#a"}}], [{"zoom": {"to": "#a", "scale": 9}}], [{"wait": 1, "click": "a"}]])
def test_capture_steps(bad):
    with pytest.raises(StudioError):
        capture.check_steps(bad)


SCENES = {"text": {"text": "RACE\nCONDITION"},
          "phone": {"title": "नमस्ते", "lines": ["Balance ₹1,000", "Withdraw ₹800"]},
          "layers": {"highlight": 2, "items": [{"label": "API"}, {"label": "Database", "sub": "shared"}]},
          "globe": {"arcs": [{"from": {"lat": 28.6, "lon": 77.2}, "to": {"lat": 51.5, "lon": 0}}]}}


def _section(**props):
    return {"scenes": [{"id": "s", "elements": [{"id": "e", "type": "scene3d", "props": props}]}]}


def test_scene3d_schema():
    from rawcut.explainer.compile import validate_section
    base = len(validate_section(_section(kind="globe")))
    for kind, props in SCENES.items():
        assert len(validate_section(_section(kind=kind, **props))) == base
    for bad in ({"kind": "text"}, {"kind": "text", "text": "नमस्ते"}, {"kind": "layers", "items": [{"label": "one"}]},
                {"kind": "cube"}, {"kind": "globe", "arcs": [{"from": {"lat": 99, "lon": 0}, "to": {"lat": 0, "lon": 0}}]}):
        assert len(validate_section(_section(**bad))) > base


def test_webgl_only_when_needed():
    from rawcut.explainer.remotion import uses_webgl
    assert uses_webgl({"scenes": [{"elements": [{"type": "scene3d"}]}]})
    assert not uses_webgl({"scenes": [{"elements": [{"type": "phone", "props": {}}]}]})


@pytest.mark.remotion
def test_scene3d_renders(tmp_path):
    from rawcut.explainer.remotion import remotion_available, render_still
    if not remotion_available():
        pytest.skip("setup.sh --remotion")
    items = [{"id": k, "type": "scene3d", "props": dict(p, kind=k)} for k, p in SCENES.items()]
    props = {"theme": "neon-hud", "fps": 30, "width": 1080, "height": 1920, "durationInFrames": 240, "block": 60, "items": items}
    shots = []
    for i in range(len(items)):
        f = render_still(props, tmp_path / f"{i}.png", frame=i * 60 + 45, composition="Gallery", scale=0.4)
        a = np.asarray(Image.open(f).convert("L"), dtype=float)
        box = a[int(0.24 * 768):int(0.68 * 768)]
        assert (box > 90).mean() > 0.03, items[i]["id"]        # something bright was really drawn in the box
        shots.append(a)
    again = np.asarray(Image.open(render_still(props, tmp_path / "again.png", frame=45, composition="Gallery", scale=0.4))
                       .convert("L"), dtype=float)
    assert np.abs(again - shots[0]).max() <= 2                  # same frame, same picture
