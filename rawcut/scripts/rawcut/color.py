"""Color: technical normalization (kept separate) + creative grade presets/adjustments.

Rules: never apply a LUT to unknown camera log profiles; HDR (PQ/HLG) is tone-mapped to SDR
BT.709 only through zscale with known transfer metadata; everything is tagged BT.709 on output.
"""
from __future__ import annotations

from . import tools

PRESETS: dict[str, list[str]] = {
    "none": [],
    "neutral_clean": ["eq=contrast=1.03:saturation=1.04"],
    "warm_film": ["colorbalance=rs=0.03:bs=-0.03:rm=0.02:bm=-0.025:rh=0.01:bh=-0.02",
                  "curves=all='0/0.035 0.25/0.24 0.75/0.765 1/0.965'", "eq=saturation=0.93:contrast=1.04"],
    "teal_orange": ["colorbalance=rs=-0.06:gs=-0.01:bs=0.06:rh=0.06:gh=0.01:bh=-0.05",
                    "eq=saturation=1.05:contrast=1.06"],
    "moody": ["eq=contrast=1.1:brightness=-0.03:saturation=0.84", "curves=all='0/0 0.3/0.26 0.7/0.71 1/0.95'"],
    "luxury_matte": ["curves=all='0/0.05 0.5/0.5 1/0.95'", "eq=saturation=0.87:contrast=1.02",
                     "colorbalance=rm=0.015:bm=-0.012"],
    "mono_contrast": ["hue=s=0", "eq=contrast=1.14:gamma=0.96"],
    "vivid_social": ["eq=saturation=1.17:contrast=1.06", "unsharp=5:5:0.3"],
    "cool_clean": ["colorbalance=rs=-0.02:bs=0.03:rm=-0.01:bm=0.02", "eq=contrast=1.04:saturation=1.02"],
    "golden_hour": ["colorbalance=rs=0.05:gs=0.01:bs=-0.05:rm=0.04:bm=-0.04:rh=0.03:bh=-0.03",
                    "eq=saturation=1.06:contrast=1.03"],
}


def preset_names() -> list[str]:
    return sorted(PRESETS)


def grade_filters(preset: str | None, adjust: dict | None, *, exposure_offset: float = 0.0) -> tuple[list[str], list[str]]:
    """Return (filters, warnings)."""
    warns: list[str] = []
    out: list[str] = []
    adjust = dict(adjust or {})
    if isinstance(preset, dict):  # per-clip grade dict may carry its own preset
        adjust = {**preset, **adjust}
        preset = adjust.pop("preset", None)
    if adjust.get("preset"):
        preset = adjust.pop("preset")
    if preset:
        if preset not in PRESETS:
            warns.append(f"unknown grade preset {preset!r}; ignored")
        else:
            out += PRESETS[preset]
    br = float(adjust.get("exposure", 0.0)) + exposure_offset
    ct = float(adjust.get("contrast", 1.0))
    sa = float(adjust.get("saturation", 1.0))
    ga = float(adjust.get("gamma", 1.0))
    if abs(br) > 1e-4 or abs(ct - 1) > 1e-4 or abs(sa - 1) > 1e-4 or abs(ga - 1) > 1e-4:
        out.append(f"eq=brightness={br:.4f}:contrast={ct:.4f}:saturation={sa:.4f}:gamma={ga:.4f}")
    temp = float(adjust.get("temperature", 0.0))  # -1 cool .. +1 warm
    tint = float(adjust.get("tint", 0.0))         # -1 green .. +1 magenta
    if abs(temp) > 1e-4 or abs(tint) > 1e-4:
        k = 0.08
        out.append(f"colorbalance=rm={temp * k:.4f}:bm={-temp * k:.4f}:gm={-tint * k:.4f}:"
                   f"rs={temp * k * 0.6:.4f}:bs={-temp * k * 0.6:.4f}")
    if adjust.get("vignette"):
        v = float(adjust["vignette"])
        out.append(f"vignette=angle={0.25 + 0.5 * min(1.0, v):.3f}")
    if adjust.get("sharpen"):
        out.append(f"unsharp=5:5:{min(1.5, float(adjust['sharpen'])):.2f}")
    if adjust.get("grain"):
        out.append(f"noise=alls={int(min(30, float(adjust['grain']) * 100))}:allf=t")
    if adjust.get("lut"):
        warns.append("LUT requested: apply only for a known camera profile; use lut via color.lut_filter()")
    return out, warns


def normalize_filters(source: dict, W: int, H: int) -> tuple[list[str], list[str], str]:
    """Technical normalization to SDR BT.709. Returns (pre-scale filters, warnings, in_color_matrix)."""
    warns: list[str] = []
    pre: list[str] = []
    transfer = (source or {}).get("transfer")
    space = (source or {}).get("space")
    if (source or {}).get("hdr"):
        if tools.has_filter("zscale") and tools.has_filter("tonemap"):
            pre += ["zscale=t=linear:npl=100", "format=gbrpf32le", "zscale=p=bt709",
                    "tonemap=tonemap=hable:desat=0", "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p"]
            warns.append(f"HDR source ({transfer}) tone-mapped to SDR BT.709 (hable); verify skin tones")
            return pre, warns, "bt709"
        warns.append("HDR source but zscale/tonemap unavailable: colors will be wrong (install ffmpeg-full)")
    if transfer and "log" in str(transfer).lower():
        warns.append(f"log transfer {transfer}: no verified camera LUT; left ungraded technically")
    matrix = {"bt709": "bt709", "smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020"}.get(space or "", "auto")
    return pre, warns, matrix
