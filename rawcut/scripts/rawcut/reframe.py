"""Subject-aware reframing (e.g. 16:9 -> 9:16).

Focus signal, in order of preference:
  1. faces (OpenCV Haar detection — detection only, no identity recognition)
  2. saliency heuristic: gradient energy weighted by motion
  3. center
The raw signal is median-filtered and passed through a "camera operator" model with a
dead zone and speed limit, so crops move deliberately instead of jittering.
"""
from __future__ import annotations

from .analyze import detect_faces, sample_frames


def _median(xs: list[float], k: int = 5) -> list[float]:
    out = []
    h = k // 2
    for i in range(len(xs)):
        w = sorted(xs[max(0, i - h): i + h + 1])
        out.append(w[len(w) // 2])
    return out


def operator_smooth(ts: list[float], xs: list[float], dead_zone: float = 0.07, max_speed: float = 0.22) -> list[float]:
    if not xs:
        return []
    pos = xs[0]
    out = [pos]
    for i in range(1, len(xs)):
        dt = max(1e-3, ts[i] - ts[i - 1])
        err = xs[i] - pos
        if abs(err) > dead_zone:
            step = max(-max_speed * dt, min(max_speed * dt, err - (dead_zone * 0.5 if err > 0 else -dead_zone * 0.5)))
            pos += step
        out.append(pos)
    return out


def focus_path(src, src_in: float, src_out: float, *, display_w: int, display_h: int, axis: str = "x",
               rate: float = 4.0, max_keyframes: int = 24) -> dict:
    import numpy as np
    sw = 320
    sh = max(2, int(round(sw * display_h / display_w / 2)) * 2)
    dur = max(0.05, src_out - src_in)
    times, frames = sample_frames(src, rate, sw, sh, start=src_in, duration=dur, timeout=600)
    if len(frames) == 0:
        return {"axis": axis, "method": "center", "keyframes": [[0.0, 0.5]], "confidence": 0.0}
    raw, method_counts = [], {"faces": 0, "saliency": 0}
    prev = None
    for fr in frames:
        faces = detect_faces(fr)
        if faces:
            b = max(faces, key=lambda f: f[2] * f[3])
            raw.append(b[0] + b[2] / 2 if axis == "x" else b[1] + b[3] / 2)
            method_counts["faces"] += 1
        else:
            y = fr.astype(np.float32).mean(axis=2)
            g = np.abs(np.diff(y, axis=1 if axis == "x" else 0))
            if prev is not None:
                mo = np.abs(y - prev)
                mo = mo[:, 1:] if axis == "x" else mo[1:, :]
                g = g * (1.0 + 2.0 * mo / (mo.mean() + 1e-6))
            prof = g.sum(axis=0 if axis == "x" else 1)
            prof = np.convolve(prof, np.ones(15) / 15, mode="same")
            c = float((prof * np.arange(prof.size)).sum() / max(prof.sum(), 1e-6) / prof.size)
            raw.append(0.5 + (c - 0.5) * 0.8)  # saliency centroids are biased; pull gently toward center
            method_counts["saliency"] += 1
        prev = fr.astype(np.float32).mean(axis=2)
    rel_t = [t - src_in for t in times]
    sm = operator_smooth(rel_t, _median(raw))
    # decimate to keyframes where the path changes meaningfully
    kf = [[0.0, round(sm[0], 4)]]
    for t, v in zip(rel_t[1:], sm[1:]):
        if abs(v - kf[-1][1]) > 0.01 and t - kf[-1][0] >= 0.25:
            kf.append([round(t, 3), round(v, 4)])
    if rel_t and rel_t[-1] - kf[-1][0] > 0.25:
        kf.append([round(rel_t[-1], 3), round(sm[-1], 4)])
    while len(kf) > max_keyframes:
        kf = kf[::2] + ([kf[-1]] if kf[-1] not in kf[::2] else [])
    method = "faces" if method_counts["faces"] >= method_counts["saliency"] else "saliency"
    return {"axis": axis, "method": method, "keyframes": kf,
            "confidence": round(max(method_counts.values()) / max(1, len(frames)), 2),
            "samples": len(frames), "basis": "heuristic"}


def piecewise_expr(kf: list[list[float]], var: str = "t") -> str:
    """ffmpeg expression for piecewise-linear interpolation of keyframes [(t, v)]."""
    if not kf:
        return "0.5"
    if len(kf) == 1:
        return f"{kf[0][1]:.5f}"
    expr = f"{kf[-1][1]:.5f}"
    for (t0, v0), (t1, v1) in reversed(list(zip(kf, kf[1:]))):
        seg = f"{v0:.5f}+({v1 - v0:.5f})*({var}-{t0:.4f})/{max(1e-4, t1 - t0):.4f}"
        expr = f"if(lt({var},{t1:.4f}),{seg},{expr})"
    return f"if(lt({var},{kf[0][0]:.4f}),{kf[0][1]:.5f},{expr})"
