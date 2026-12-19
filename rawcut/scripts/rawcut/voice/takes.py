"""Join several voice takes into one recording: safe mono per take, matched loudness, merged transcript.

Transcripts are merged from the per-take ones: Whisper on a joined file has dropped whole endings.
"""
from __future__ import annotations

import copy
import tempfile
from pathlib import Path

from .. import proc
from ..audio import measure
from ..errors import E_NOT_FOUND, E_VALIDATION, StudioError
from ..jsonio import read_yaml, sha256_obj, write_json, write_yaml
from ..probe import probe
from ..tools import ffmpeg_path
from ..transcribe import load_transcript
from .mono import pick_channel
from .noise import to_wav48

TAKE_LUFS, TAKE_PEAK_DB = -20.0, -1.0


def join_takes(ws, project: str, asset_ids: list[str]) -> dict:
    from ..explainer.words import _fixes_path
    from ..ingest import ingest, load_inventory
    if len(asset_ids) < 2:
        raise StudioError(E_VALIDATION, "joining needs at least two takes", "pass --take once per take, in order")
    by_id = {a["id"]: a for a in load_inventory(ws, project)["assets"]}
    takes = []
    for i in asset_ids:
        tr = load_transcript(ws, project, i)
        if i not in by_id or not tr:
            raise StudioError(E_NOT_FOUND, f"take {i} is not an ingested, transcribed asset of {project}",
                              f"run: rawcut analyze -p {project} --transcribe")
        takes.append((by_id[i], tr))
    out_dir = ws.misc_dir(project) / "voice"
    out_dir.mkdir(parents=True, exist_ok=True)
    key = sha256_obj({"takes": [a["sha256"] for a, _ in takes], "lufs": TAKE_LUFS, "v": 1})[:8]
    dst = out_dir / f"joined_{key}.wav"
    offsets, channels, t = [], [], 0.0
    with tempfile.TemporaryDirectory(prefix="rawcut_takes_") as td:
        cmd, graph = [ffmpeg_path(), "-v", "error", "-y"], []
        for k, (a, _) in enumerate(takes):
            src = ws.abs(a["path"])
            w = to_wav48(src, Path(td) / f"{k}.wav")
            channels.append(pick_channel(src))
            m = measure(w)
            gain = 0.0
            if (m["integrated_lufs"] or -99) > -50:
                gain = min(TAKE_LUFS - m["integrated_lufs"], TAKE_PEAK_DB - m["true_peak_dbfs"])
            cmd += ["-i", str(w)]
            graph.append(f"[{k}:a]volume={gain:.2f}dB[t{k}]")
            offsets.append(t)
            t += float(probe(w)["duration"])
        if not dst.exists():
            graph.append("".join(f"[t{k}]" for k in range(len(takes))) + f"concat=n={len(takes)}:v=0:a=1[o]")
            tmp = dst.with_name(f".{dst.stem}.tmp.wav")
            try:
                proc.run(cmd + ["-filter_complex", ";".join(graph), "-map", "[o]", "-c:a", "pcm_s24le", str(tmp)],
                         timeout=1800)
                tmp.replace(dst)
            finally:
                tmp.unlink(missing_ok=True)
    asset = next(a for a in ingest(ws, project)["assets"] if ws.abs(a["path"]) == dst)
    segs = []
    for (_, tr), off in zip(takes, offsets):
        for s in copy.deepcopy(tr.get("segments", [])):
            s.update(id=len(segs), start=round(s["start"] + off, 3), end=round(s["end"] + off, 3))
            for w in s.get("words", []):
                w["s"], w["e"] = round(w["s"] + off, 3), round(w["e"] + off, 3)
            segs.append(s)
    first = takes[0][1]
    write_json(ws.project_state_dir(project) / "transcripts" / f"{asset['id']}.{first.get('model', 'small')}.json",
               dict(copy.deepcopy(first), asset_id=asset["id"], path=asset["path"], sha256=asset["sha256"], segments=segs,
                    joined_from=list(asset_ids)))
    p = _fixes_path(ws, project)
    fixes = read_yaml(p, []) or []
    off_by = dict(zip(asset_ids, offsets))
    have = {(f.get("asset"), f.get("old_norm"), f.get("at")) for f in fixes}
    new = [dict(f, asset=asset["id"], at=round(float(f["at"]) + off_by[f["asset"]], 3)) for f in fixes
           if f.get("asset") in off_by]
    new = [f for f in new if (f["asset"], f["old_norm"], f["at"]) not in have]
    if new:
        write_yaml(p, fixes + new)
    return {"asset": asset["path"], "asset_id": asset["id"], "duration_s": round(t, 2),
            "takes": [{"path": a["path"], "at": round(o, 3), "channel": "both" if c is None else "LR"[c]}
                      for (a, _), o, c in zip(takes, offsets, channels)]}
