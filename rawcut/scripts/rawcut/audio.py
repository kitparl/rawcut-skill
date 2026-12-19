"""Audio mixing: per-clip placement, dialogue cleanup, sidechain ducking, two-pass loudness."""
from __future__ import annotations

import json
import math
import re
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import proc, tools
from . import timeline as T
from .errors import E_RENDER, StudioError

CLEANUP = {
    "none": [],
    "light": ["highpass=f=80", "afftdn=nr=8:nf=-42:tn=1", "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=1.5"],
    "strong": ["highpass=f=90", "lowpass=f=14000", "afftdn=nr=16:nf=-40:tn=1", "deesser=i=0.4",
               "acompressor=threshold=-22dB:ratio=3.5:attack=5:release=100:makeup=2"],
}

SPEECH_LUFS, MAX_SPEECH_GAIN_DB = -18.0, 20.0
FOOTAGE_DUCK_RATIO = 2.0
MIN_UNDER_VOICE_LU, MAX_MUSIC_UNDER_LU = 10.0, 26.0


def _atempo_chain(speed: float) -> list[str]:
    if abs(speed - 1.0) < 1e-4:
        return []
    if tools.has_filter("rubberband"):
        return [f"rubberband=tempo={speed:.5f}:pitch=1"]
    out, s = [], speed
    while s > 2.0:
        out.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        out.append("atempo=0.5")
        s /= 0.5
    out.append(f"atempo={s:.5f}")
    return out


def bus_of(a: dict, voiceover: list[dict]) -> str:
    """Mixer bus of an audio clip. Footage sound that plays under a voiceover is not speech: it gets no dialogue
    cleanup and must not trigger the music ducking. Plans can force it with `audio: {as: dialogue | footage}`."""
    if a["role"] in ("music", "sfx"):
        return a["role"]
    if a.get("bus"):
        return a["bus"]
    if a["role"] == "dialogue":
        covered = sum(max(0, min(a["tl_out"], v["tl_out"]) - max(a["tl_in"], v["tl_in"])) for v in voiceover)
        if covered >= 0.5 * (a["tl_out"] - a["tl_in"]):
            return "footage"
    return "speech"


def build_mix_cmd(ws, tl: dict, out_wav: Path, *, speech_gain_db: float = 0.0,
                  stems: dict[str, Path] | None = None) -> tuple[list[str], dict]:
    """`speech_gain_db` brings the recording to the reference voice level (see `speech_gain`). `stems` maps bus
    names to WAV paths; the ones that exist are written as they sit in the mix (after ducking)."""
    from .voice.mono import pick_channel
    fps = T.fps_of(tl)
    total_s = T.frames_to_sec(tl["format"]["duration_frames"], fps)
    settings = tl.get("audio_settings") or {}
    clips = [a for a in tl["tracks"].get("audio", []) if a["tl_in"] < tl["format"]["duration_frames"]]
    sr = int(tl["format"].get("sample_rate", 48000))
    info = {"clips": len(clips), "buses": []}
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y"]
    if not clips or settings.get("silent"):
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r={sr}:cl=stereo", "-t", f"{total_s:.6f}",
                "-c:a", "pcm_s24le", str(out_wav)]
        info["silent"] = True
        return cmd, info
    srcs: dict[str, int] = {}
    for a in clips:
        p = str(ws.abs(a["path"]))
        if p not in srcs:
            srcs[p] = len(srcs)
            cmd += ["-i", p]
    parts, buses = [], {"speech": [], "footage": [], "music": [], "sfx": []}
    vo = [a for a in clips if a["role"] == "voiceover"]
    for k, a in enumerate(clips):
        idx = srcs[str(ws.abs(a["path"]))]
        s0, s1 = T.from_us(a["src_in_us"]), T.from_us(a["src_out_us"])
        tl0 = T.frames_to_sec(a["tl_in"], fps)
        dur_out = T.frames_to_sec(min(a["tl_out"], tl["format"]["duration_frames"]) - a["tl_in"], fps)
        chain = [f"atrim=start={s0:.6f}:end={s1:.6f}", "asetpts=PTS-STARTPTS",
                 f"aformat=sample_fmts=fltp:sample_rates={sr}:channel_layouts=stereo"]
        bus = bus_of(a, vo)
        if bus == "speech" and (ch := pick_channel(ws.abs(a["path"]))) is not None:
            chain.insert(2, f"pan=mono|c0=c{ch}")
        chain += _atempo_chain(float(a.get("speed", 1.0)))
        gain = float(a.get("gain_db", 0.0))
        if a["role"] == "dialogue":
            gain += float(settings.get("dialogue_gain_db", 0.0))
        if bus == "speech":
            gain += speech_gain_db
        if abs(gain) > 1e-3:
            chain.append(f"volume={gain:.2f}dB")
        chain.append(f"atrim=end={dur_out:.6f}")
        fi, fo = float(a.get("fade_in", 0.0)), float(a.get("fade_out", 0.0))
        if fi > 0:
            chain.append(f"afade=t=in:st=0:d={min(fi, dur_out / 2):.4f}")
        if fo > 0:
            chain.append(f"afade=t=out:st={max(0.0, dur_out - fo):.4f}:d={min(fo, dur_out / 2):.4f}")
        ms = int(round(tl0 * 1000))
        if ms > 0:
            chain.append(f"adelay=delays={ms}:all=1")
        # Every clip is padded to the full timeline length so all mixer inputs end together.
        # Without this, ffmpeg 9's threaded graph sometimes ended amix when the FIRST clip hit EOF
        # (non-deterministic truncation to the first clip's length; found by QC T15, 2026-12).
        chain.append(f"apad=whole_dur={total_s:.6f}")
        lab = f"c{k}"
        parts.append(f"[{idx}:a]{','.join(chain)}[{lab}]")
        buses[bus].append(lab)

    def mix(labels: list[str], out: str) -> None:
        if len(labels) == 1:
            parts.append(f"[{labels[0]}]anull[{out}]")
        else:
            parts.append("".join(f"[{l}]" for l in labels) +
                         f"amix=inputs={len(labels)}:duration=longest:normalize=0:dropout_transition=0[{out}]")

    final = []
    speech = buses["speech"]
    # every bus is padded to the full duration: two-input filters (sidechaincompress) stop at the
    # shortest input, which would silently cut the music when dialogue ends (found by QC T14).
    pad = f"apad=whole_dur={total_s:.6f}"
    if speech:
        mix(speech, "spraw")
        clean = CLEANUP.get(settings.get("dialogue_cleanup", "light"), CLEANUP["light"])
        parts.append(f"[spraw]{','.join(clean + [pad])}[speech]")
        info["buses"].append("speech")
    duck = settings.get("ducking") or {}
    ducked = [b for b in ("music", "footage") if buses[b]] if speech and duck.get("enabled", True) else []
    if speech:
        if ducked:
            parts.append(f"[speech]asplit={len(ducked) + 1}[speech_o]" + "".join(f"[sc_{b}]" for b in ducked))
        else:
            parts.append("[speech]anull[speech_o]")
        final.append(("speech", "speech_o"))
    for b in ("music", "footage"):
        if not buses[b]:
            continue
        mix(buses[b], f"{b}_raw0")
        parts.append(f"[{b}_raw0]{pad}[{b}_raw]")
        if b in ducked:
            # footage dips gently under the voice; music follows the plan's ducking
            ratio = duck.get("ratio", 3) if b == "music" else min(FOOTAGE_DUCK_RATIO, float(duck.get("ratio", 3)))
            parts.append(f"[{b}_raw][sc_{b}]sidechaincompress=threshold={duck.get('threshold', 0.05)}:ratio={ratio}:"
                         f"attack={duck.get('attack_ms', 20)}:release={duck.get('release_ms', 450)}:makeup=1[{b}]")
        else:
            parts.append(f"[{b}_raw]anull[{b}]")
        final.append((b, b))
        info["buses"].append(b)
    if ducked:
        info["ducking"] = f"sidechaincompress(speech -> {', '.join(ducked)})"
    if buses["sfx"]:
        mix(buses["sfx"], "sfx_raw")
        parts.append(f"[sfx_raw]{pad}[sfx]")
        final.append(("sfx", "sfx"))
        info["buses"].append("sfx")
    stem_maps = []
    labels = []
    for b, lab in final:
        if stems and b in stems:
            parts.append(f"[{lab}]asplit=2[{lab}_m][{lab}_stem]")
            stem_maps += ["-map", f"[{lab}_stem]", "-c:a", "pcm_s24le", "-t", f"{total_s:.6f}", str(stems[b])]
            lab = f"{lab}_m"
        labels.append(lab)
    mix(labels, "premix")
    parts.append(f"[premix]apad=whole_dur={total_s:.6f},atrim=end={total_s:.6f},"
                 f"aformat=sample_fmts=s32:sample_rates={sr}:channel_layouts=stereo[out]")
    cmd += ["-filter_complex_threads", "1", "-filter_complex", ";".join(parts), "-map", "[out]", "-c:a", "pcm_s24le",
            str(out_wav), *stem_maps]
    return cmd, info


def speech_gain(ws, tl: dict, tmp: Path) -> float:
    """Gain that puts the recorded voice at SPEECH_LUFS before cleanup and mixing. Every other level in a plan
    (music, sfx, the explainer's beds) and the compressor/ducking thresholds are written relative to the voice; without
    this they silently depend on how loud the take was recorded. Plan gains are left out so they keep their effect."""
    audio = tl["tracks"].get("audio", [])
    vo = [a for a in audio if a["role"] == "voiceover"]
    speech = [dict(a, gain_db=0.0) for a in audio if bus_of(a, vo) == "speech"]
    if not speech:
        return 0.0
    probe_tl = dict(tl, tracks=dict(tl["tracks"], audio=speech),
                    audio_settings={"dialogue_cleanup": "none", "dialogue_gain_db": 0.0})
    cmd, info = build_mix_cmd(ws, probe_tl, tmp)
    if info.get("silent"):
        return 0.0
    proc.run(cmd, timeout=1800)
    lufs = measure(tmp)["integrated_lufs"]
    if lufs is None or lufs < -50:              # nothing but noise: don't lift it
        return 0.0
    return round(max(-MAX_SPEECH_GAIN_DB, min(MAX_SPEECH_GAIN_DB, SPEECH_LUFS - lufs)), 2)


def mix_timeline(ws, tl: dict, out_wav: Path, *, timeout: float = 1800) -> dict:
    """Render the pre-loudness mix and report what each layer measures in it."""
    if (tl.get("audio_settings") or {}).get("silent") or not tl["tracks"].get("audio"):
        cmd, info = build_mix_cmd(ws, tl, out_wav)
        proc.run(cmd, timeout=timeout)
        return info
    with tempfile.TemporaryDirectory(prefix="rawcut_mix_") as td:
        gain = speech_gain(ws, tl, Path(td) / "voice.wav")
        stems = {b: Path(td) / f"{b}.wav" for b in ("speech", "footage", "music", "sfx")}
        cmd, info = build_mix_cmd(ws, tl, out_wav, speech_gain_db=gain, stems=stems)
        proc.run(cmd, timeout=timeout)
        info["speech_gain_db"] = gain
        bal: dict = {}
        voice = _levels(stems["speech"]) if stems["speech"].exists() else None
        for b, p in stems.items():
            if p.exists():
                m = measure(p)
                bal[b] = {"lufs": m["integrated_lufs"], "tp": m["true_peak_dbfs"]}
                if voice is not None and b in ("music", "footage"):
                    bal[b]["under_voice"] = _under_voice(voice, _levels(p))
    vo = [a for a in tl["tracks"]["audio"] if a["role"] == "voiceover"]
    frames = sum(a["tl_out"] - a["tl_in"] for a in tl["tracks"]["audio"] if bus_of(a, vo) == "speech")
    bal["speech_coverage"] = round(min(1.0, frames / max(1, tl["format"]["duration_frames"])), 2)
    info["balance"] = bal
    return info


def _levels(path: Path, win_s: float = 0.1) -> np.ndarray:
    """dB per 100 ms frame, roughly weighted like loudness (low bass counts less, presence more)."""
    r = proc.run([tools.ffmpeg_path(), "-v", "error", "-i", str(path), "-af", "highpass=f=60,treble=g=4:f=1700",
                  "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], timeout=1800)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    n = round(48000 * win_s)
    k = len(x) // n
    return 20 * np.log10(np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(axis=1)) + 1e-9)


def _under_voice(voice: np.ndarray, layer: np.ndarray) -> float | None:
    """Median distance of a layer below the voice while someone speaks and the layer plays. A median, so one
    intentional loud moment (a hook blast) does not stand for the whole mix."""
    n = min(len(voice), len(layer))
    v, y = voice[:n], layer[:n]
    if not n:
        return None
    on = (v > np.percentile(v, 95) - 20) & (y > -80)
    return round(float(np.median(v[on] - y[on])), 1) if on.sum() >= 10 else None


def balance_findings(bal: dict) -> list[str]:
    """Plain-language balance problems of a voice-led mix (empty for music-led pieces)."""
    v = bal.get("speech") or {}
    if v.get("lufs") is None or bal.get("speech_coverage", 0) < 0.4:
        return []
    out = []
    for b in ("music", "footage"):
        under = (bal.get(b) or {}).get("under_voice")
        if under is None:
            continue
        if under < MIN_UNDER_VOICE_LU:
            out.append(f"{b} is only {under:.0f} LU under the voice: it competes with the words")
        elif b == "music" and under > MAX_MUSIC_UNDER_LU:
            out.append(f"music is {under:.0f} LU under the voice: inaudible on a phone; raise it or drop it")
    tp = (bal.get("sfx") or {}).get("tp")
    if tp is not None and v.get("tp") is not None and tp > v["tp"]:
        out.append(f"sfx peaks are {tp - v['tp']:.0f} dB louder than the voice peaks")
    return out


_LN_JSON = re.compile(r"\{\s*\"input_i\".*?\}", re.S)


def loudnorm_measure(path: Path, I: float, TP: float, LRA: float) -> dict:
    r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-nostats", "-v", "info", "-i", str(path), "-af",
                  f"loudnorm=I={I}:TP={TP}:LRA={LRA}:print_format=json", "-f", "null", "-"], timeout=1800, check=False)
    m = _LN_JSON.search(r.err)
    if not m:
        raise StudioError(E_RENDER, "loudnorm measurement failed", details={"stderr_tail": r.err.splitlines()[-10:]})
    return json.loads(m.group(0))


def normalize(src: Path, dst: Path, loud: dict, sr: int = 48000) -> dict:
    I, TP, LRA = float(loud["integrated_lufs"]), float(loud["true_peak_db"]), float(loud.get("lra", 11))
    m = loudnorm_measure(src, I, TP, LRA)
    try:
        if float(m["input_i"]) < -70:  # effectively silent: don't amplify noise floor
            proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-i", str(src), "-c:a", "pcm_s24le",
                      str(dst)], timeout=600)
            return {"pass1": m, "applied": False, "reason": "near-silent mix"}
    except ValueError:
        pass
    # One constant gain, plus a true-peak limiter that only touches the peaks. loudnorm's second pass falls back to
    # "dynamic" mode when the peaks leave no headroom and then rides the gain over the whole mix (measured: 3 dB of
    # pumping on real projects).
    gain, res = I - float(m["input_i"]), {}
    for _ in range(4):
        limited = float(m["input_tp"]) + gain > TP
        af = f"volume={gain:.3f}dB"
        if limited:
            af += (f",aresample={sr * 4},alimiter=limit={10 ** ((TP - 0.2) / 20):.5f}:attack=5:release=80:level=false:"
                   f"latency=true,aresample={sr}")
        r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-i", str(src), "-af", af,
                      "-c:a", "pcm_s24le", "-ar", str(sr), str(dst)], timeout=1800, check=False)
        if r.returncode != 0:
            raise StudioError(E_RENDER, "loudness normalization failed", details={"stderr_tail": r.err.splitlines()[-10:]})
        res = measure(dst)
        miss = I - res["integrated_lufs"] if res["integrated_lufs"] is not None else math.nan
        if not limited or not abs(miss) > 0.2:
            break
        gain += miss
    return {"pass1": m, "pass2": {"output_i": res["integrated_lufs"], "output_tp": res["true_peak_dbfs"]},
            "applied": True, "mode": "linear+limiter" if limited else "linear", "gain_db": round(gain, 2),
            "target": {"I": I, "TP": TP, "LRA": LRA}}


_RE_I = re.compile(r"I:\s*(-?[\d.]+|-inf)\s*LUFS")
_RE_LRA = re.compile(r"LRA:\s*([\d.]+)\s*LU")
_RE_TP = re.compile(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS")


def measure(path: Path) -> dict:
    """EBU R128 integrated loudness, LRA and true peak of a rendered file + sample peak/clipping."""
    r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-nostats", "-v", "info", "-i", str(path), "-vn", "-af",
                  "ebur128=peak=true:framelog=verbose,astats=metadata=0:measure_overall=Peak_level+Number_of_samples:measure_perchannel=none",
                  "-f", "null", "-"], timeout=1800, check=False)
    log = r.err
    f = lambda xs: (float(xs[-1]) if xs and xs[-1] != "-inf" else None)  # noqa: E731
    peak = re.findall(r"Peak level dB:\s*(-?[\d.]+|-inf)", log)
    return {"integrated_lufs": f(_RE_I.findall(log)), "lra_lu": f(_RE_LRA.findall(log)),
            "true_peak_dbfs": f(_RE_TP.findall(log)), "sample_peak_dbfs": f(peak)}
