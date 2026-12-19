"""Build the "clean voice": denoise (when needed), remove auto + approved cuts with 15 ms crossfades, remap the
transcript and caption corrections onto the new timing, and ingest it as a normal workspace asset.

The original recording is never modified. Decisions (approved repeats, restored cuts) persist per source asset
in .studio/projects/<P>/voice/<asset_id>.json, keyed by cut kind + start time.
"""
from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import numpy as np

from .. import proc
from ..errors import E_NOT_FOUND, E_VALIDATION, StudioError
from ..jsonio import read_json, read_yaml, sha256_obj, write_json, write_yaml
from ..tools import ffmpeg_path
from ..transcribe import load_transcript
from .cuts import HOP_S, active, plan_cuts, snap_pauses
from .noise import denoise

XFADE_S = 0.015
MIN_SEGMENT_S = 0.04


def _state_path(ws, project: str, asset_id: str) -> Path:
    return ws.project_state_dir(project) / "voice" / f"{asset_id}.json"


def remap(t: float, removed: list[tuple[float, float]], xfade: float = XFADE_S) -> float | None:
    """Source time -> clean-voice time; None when `t` was cut out."""
    shift = 0.0
    for a, b in removed:
        if t < a:
            break
        if t < b:
            return None
        shift += (b - a) + xfade
    return round(t - shift, 4)


def _levels(wav: Path) -> np.ndarray:
    """dBFS per HOP_S frame of a 48 kHz mono WAV."""
    x = np.frombuffer(proc.run([ffmpeg_path(), "-v", "error", "-i", str(wav), "-f", "f32le", "-"], timeout=600).stdout,
                      dtype=np.float32)
    n = round(48000 * HOP_S)
    k = len(x) // n
    return 20 * np.log10(np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(axis=1)) + 1e-9)


def _kept(removed: list[tuple[float, float]], duration: float) -> list[tuple[float, float]]:
    segs, cur = [], 0.0
    for a, b in removed:
        if a - cur >= MIN_SEGMENT_S:
            segs.append((cur, a))
        cur = max(cur, b)
    if duration - cur >= MIN_SEGMENT_S:
        segs.append((cur, duration))
    return segs


def _render(src: Path, segs: list[tuple[float, float]], dst: Path) -> None:
    if len(segs) == 1:
        a, b = segs[0]
        graph = f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS[o]"
    else:
        parts = [f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS[s{k}]" for k, (a, b) in enumerate(segs)]
        prev = "s0"
        for k in range(1, len(segs)):
            out = "o" if k == len(segs) - 1 else f"x{k}"
            parts.append(f"[{prev}][s{k}]acrossfade=d={XFADE_S}:c1=tri:c2=tri[{out}]")
            prev = out
        graph = ";".join(parts)
    proc.run([ffmpeg_path(), "-v", "error", "-y", "-i", str(src), "-filter_complex", graph, "-map", "[o]",
              "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], timeout=1800)


def _derived_transcript(src_tr: dict, removed, derived: dict) -> dict:
    tr = copy.deepcopy(src_tr)
    segs = []
    for s in tr.get("segments", []):
        words = []
        for w in s.get("words", []):
            ns, ne = remap(w["s"], removed), remap(max(w["s"], w["e"] - 1e-3), removed)
            if ns is None:
                continue
            words.append(dict(w, s=ns, e=ne if ne is not None else ns))
        if words:
            segs.append(dict(s, words=words, start=words[0]["s"], end=words[-1]["e"],
                             text=" ".join(w["w"] for w in words)))
    tr.update(segments=segs, asset_id=derived["id"], path=derived["path"], sha256=derived["sha256"],
              derived_from={"asset_id": src_tr.get("asset_id"), "removed": removed})
    return tr


def _copy_corrections(ws, project: str, src_id: str, dst_id: str, removed) -> None:
    from ..explainer.words import _fixes_path
    p = _fixes_path(ws, project)
    fixes = read_yaml(p, []) or []
    keep = [f for f in fixes if f.get("asset") != dst_id]
    for f in fixes:
        if f.get("asset") == src_id and (t := remap(float(f["at"]), removed)) is not None:
            keep.append(dict(f, asset=dst_id, at=round(t, 3)))
    if keep != fixes:
        p.parent.mkdir(parents=True, exist_ok=True)
        write_yaml(p, keep)


def build_clean_voice(ws, project: str, asset_id: str, *, denoise: str = "auto", approve=(), reject=(),
                      restore=()) -> dict:
    from ..explainer.words import word_list
    from ..ingest import ingest, load_inventory
    inv = load_inventory(ws, project)
    src = next((a for a in inv["assets"] if a["id"] == asset_id), None)
    if not src:
        raise StudioError(E_NOT_FOUND, f"asset {asset_id} not in {project}", f"run: rawcut ingest -p {project}")
    src_tr = load_transcript(ws, project, asset_id)
    if not src_tr:
        raise StudioError(E_NOT_FOUND, f"no transcript for {src['path']}",
                          f"run: rawcut analyze -p {project} --transcribe (language hi, model >= small)")
    if src_tr.get("derived_from"):
        raise StudioError(E_VALIDATION, f"{src['path']} is already a clean voice", "run `voice` on the original take")
    duration = float((src.get("probe") or {}).get("duration") or 0)
    cuts = plan_cuts(word_list(ws, project, asset_id), duration)

    sp = _state_path(ws, project, asset_id)
    state = read_json(sp, {}) or {}
    decisions: dict = state.get("decisions", {})
    by_id = {c.id: c for c in cuts}
    for ids, status in ((approve, "approved"), (reject, "rejected"), (restore, "restored")):
        for i in ids:
            if int(i) not in by_id:
                raise StudioError(E_VALIDATION, f"no cut #{i}", f"cuts: {sorted(by_id)}")
            decisions[by_id[int(i)].key] = status
    for c in cuts:
        if c.key in decisions:
            c.status = decisions[c.key]
    state.update(decisions=decisions, denoise_mode=denoise)
    sp.parent.mkdir(parents=True, exist_ok=True)
    write_json(sp, state)

    out_dir = ws.misc_dir(project) / "voice"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rawcut_voice_") as td:
        dn = Path(td) / "den.wav"
        dres = denoise_fn(ws.abs(src["path"]), dn, denoise)
        removed = active(snap_pauses(cuts, _levels(dn)))
        key = sha256_obj({"src": src["sha256"], "removed": removed, "xfade": XFADE_S, "denoised": dres["applied"],
                          "v": 2})[:8]
        dst = out_dir / f"{Path(src['path']).stem}_clean_{key}.wav"
        if not dst.exists():
            tmp = dst.with_name(f".{dst.stem}.tmp.wav")
            try:
                _render(dn, _kept(removed, duration), tmp)
                tmp.replace(dst)
            finally:
                tmp.unlink(missing_ok=True)
    inv = ingest(ws, project)
    derived = next(a for a in inv["assets"] if ws.abs(a["path"]) == dst)
    write_json(ws.project_state_dir(project) / "transcripts" / f"{derived['id']}.{src_tr.get('model', 'small')}.json",
               _derived_transcript(src_tr, removed, derived))
    _copy_corrections(ws, project, asset_id, derived["id"], removed)
    dur = float((derived.get("probe") or {}).get("duration") or 0)
    res = {"source": src["path"], "asset": derived["path"], "asset_id": derived["id"],
           "cuts": [c.to_dict() for c in cuts], "pending": [c.id for c in cuts if c.status == "pending"],
           "removed": removed, "removed_s": round(duration - dur, 2), "duration_s": round(dur, 2),
           "denoise": {k: v for k, v in dres.items()}}
    write_json(sp.with_name(f"{derived['id']}.meta.json"), dict(res, note="derived clean voice; original untouched"))
    return res


denoise_fn = denoise  # indirection so tests can stub the denoiser
