import csv
import json

import pytest

from rawcut import licenses as lic
from rawcut.jsonio import write_json
from rawcut.plan import validate_plan_schema
from rawcut.qc import Checks, check_rights


@pytest.mark.parametrize("path,kind,source", [
    ("01_RAW_CLIPS/Proj/camera.mp4", "video", "own"),
    ("01_RAW_CLIPS/Proj/still.png", "image", "own"),
    ("03_MISC_ASSETS/Proj/voice/clean.wav", "voiceover", "own"),
    ("03_MISC_ASSETS/SFX/_generated/boom.wav", "sfx", "rawcut"),
    ("03_MISC_ASSETS/SFX/_generated/mood.wav", "music", "rawcut"),
    ("assets/fonts/Inter/Inter[opsz,wght].ttf", "font", "bundled"),
    (lic.ICONS, "icon", "Lucide"), (lic.MAP, "map", "Natural Earth"),
    ("03_MISC_ASSETS/Music/tune.wav", "music", "unknown"),
    ("03_MISC_ASSETS/Fonts/test.ttf", "font", "unknown"),
    ("03_MISC_ASSETS/Logos/logo.png", "graphic", "unknown"),
])
def test_resolve(ws, path, kind, source):
    row = lic.resolve(ws, path, kind)
    assert row["path"] == path and row["kind"] == kind and row["source"] == source
    assert row["commercial_use"] == ("unknown" if source == "unknown" else True)
    if source == "bundled":
        assert "OFL" in row["license"] or "Open Font License" in row["license"]
        assert row["author"] and row["license_url"]


def test_explainer_bundles_and_dedup(ws):
    props = {"theme": "neon-hud", "typePack": "hype", "scenes": [{"elements": [
        {"type": "map"}, {"type": "phone", "props": {"screen": {"type": "icon"}}}, {"type": "mover"}]}]}
    path = "01_RAW_CLIPS/P/a.mp4"
    tl = {"tracks": {"video": [{"type": "explainer", "props": props}, {"type": "video", "path": path}],
                     "graphics": [{"component": "logo", "props": {"path": "03_MISC_ASSETS/Logos/a.png"}}],
                     "audio": [{"role": "dialogue", "path": path}]}}
    rows = lic.manifest(ws, tl)["assets"]
    names = [x["path"] for x in rows]
    assert names.count(lic.ICONS) == names.count(lic.MAP) == names.count(path) == 1
    assert "03_MISC_ASSETS/Logos/a.png" in names
    assert any("Anton" in p for p in names) and any("JetBrains" in p for p in names)
    assert all(x["commercial_use"] is True for x in rows if x["kind"] == "font")
    props["scenes"] = [{"title": "Train 🚆", "elements": []}]
    emojis = [x for x in lic.manifest(ws, tl)["assets"] if x["source"] == "system"]
    assert emojis and emojis[0]["commercial_use"] == "unknown"
    assert not {lic.ICONS, lic.MAP} & {x["path"] for x in lic.manifest(ws, tl)["assets"]}


def test_motion_report_includes_actual_fonts(ws):
    from rawcut.motion.engine import GraphicsEngine
    tl = {"format": {"fps": "30", "duration_frames": 60}, "tracks": {"graphics": [
        {"component": "title", "tl_in": 0, "tl_out": 60, "props": {"text": "Hello दुनिया"}}]}}
    eng = GraphicsEngine(tl, W=1080, H=1920)
    eng.frame(15)
    report = lic.manifest(ws, tl, {"graphics": eng.report()})
    fonts = report["assets"]
    assert len(fonts) >= 2 and all(f["source"] == "bundled" for f in fonts)


def test_metadata_precedence_and_freesound(ws):
    sound = ws.shared_misc_dir("SFX") / "bell.mp3"
    write_json(sound.with_suffix(".provenance.json"), {"source": "freesound.org", "author": "Music",
               "license": "http://creativecommons.org/publicdomain/zero/1.0/", "url": "https://freesound.org/s/2/"})
    row = lic.resolve(ws, sound, "sfx")
    assert row["commercial_use"] is True and row["attribution_required"] is False
    assert row["api_terms"] == "non-commercial" and "UPF" in row["restrictions"]
    assert row["license"] == "CC0 1.0" and row["pageURL"].endswith("/2/")
    write_json(str(sound) + ".provenance.json", {"license": "CC BY-NC 4.0", "source": "user"})
    assert lic.resolve(ws, sound, "sfx")["commercial_use"] is False
    write_json(str(sound) + ".provenance.json", {"synthetic": True, "engine": "macOS say"})
    assert lic.resolve(ws, sound, "voiceover")["commercial_use"] == "unknown"


def test_local_table_and_required_credits_first(ws):
    folder = ws.shared_misc_dir("Music")
    (folder / "LICENSES.md").write_text(
        "| File | License | Author | URL | Commercial | Required | Attribution |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| `a.wav` | CC BY 4.0 | A, B | https://creativecommons.org/licenses/by/4.0/ | yes | yes | Song by A, B |\n"
        "| b.wav | Custom | B | https://example.org | false | no | Music by B |\n"
        "| nc.wav | CC BY-NC 4.0 | C | | | | |\n")
    rows = [lic.resolve(ws, folder / name, "music") for name in ("b.wav", "a.wav", "nc.wav", "other.wav")]
    assert [r["commercial_use"] for r in rows] == [False, True, False, "unknown"]
    assert rows[1]["attribution_required"] and rows[2]["attribution_required"]
    assert rows[1]["source"] == "LICENSES.md"
    out = ws.out_dir("P", "Final") / "v001"
    files = lic.write_reports(ws, out, {"assets": rows})
    assert len(files) == 3 and all(f["sha256"] for f in files)
    assert json.loads((out / "License_Report.json").read_text())["assets"] == rows
    credits = (out / "Credits.txt").read_text().splitlines()
    assert credits[0] == "Song by A, B" and credits[-1] == "Music by B"
    with (out / "Asset_Sources.csv").open() as stream:
        assert list(csv.DictReader(stream))[1]["author"] == "A, B"


@pytest.mark.parametrize("license_name,source,rights,expected", [
    ("CC0", "artist", "commercial", "pass"),
    ("unverified", "artist", "commercial", "warn"),
    ("CC BY-NC", "artist", "commercial", "fail"),
    ("CC0", "freesound.org", "commercial", "fail"),
    ("CC BY-NC", "artist", "personal", "pass"),
    ("CC0", "freesound.org", "personal", "pass"),
    ("unverified", "artist", "personal", "pass"),
])
def test_rights_qc(ws, license_name, source, rights, expected):
    p = ws.shared_misc_dir("Music") / "track.wav"
    write_json(str(p) + ".provenance.json", {"source": source, "license": license_name})
    tl = {"rights": rights, "tracks": {"audio": [{"role": "music", "path": ws.rel(p)}]}}
    checks = Checks()
    check_rights(checks, lic.manifest(ws, tl))
    assert checks.items[0]["id"] == "T16" and checks.items[0]["status"] == expected
    assert checks.passed == (expected != "fail")


def test_rights_schema():
    plan = {"video": [{"color": "#eeeeee", "duration": 1}]}
    assert not validate_plan_schema(dict(plan, rights="personal"))
    assert validate_plan_schema(dict(plan, rights="other"))
