"""Original synthetic test media (no third-party content): procedural video, tones,
synthesized beat music, local-TTS speech (clearly synthetic), images, logo, broken files.
"""
from __future__ import annotations

import platform
import shutil
from pathlib import Path

from . import proc, tools


def _ff(*args, timeout=300):
    return proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", *map(str, args)], timeout=timeout)


def _enc(out: Path, extra=()):
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", *extra, str(out)]


def speech(out: Path, text: str, voice: str = "Samantha") -> Path | None:
    """Synthetic speech via macOS `say` (placeholder quality). Returns None if unavailable."""
    if platform.system() != "Darwin" or not shutil.which("say"):
        return None
    aiff = out.with_suffix(".aiff")
    r = proc.run(["say", "-v", voice, "-o", str(aiff), text], timeout=120, check=False)
    if r.returncode != 0 or not aiff.exists():
        return None
    _ff("-i", aiff, "-ar", "48000", "-ac", "1", str(out))
    aiff.unlink(missing_ok=True)
    return out


def make_all(root: Path, project: str = "Demo_Reel", with_speech: bool = True) -> dict:
    """Populate a workspace with a synthetic project. Returns a manifest of created files."""
    raw = root / "01_RAW_CLIPS" / project / "footage"
    imgs = root / "01_RAW_CLIPS" / project / "images"
    refs = root / "02_REFERENCE_VIDEOS" / project
    music = root / "03_MISC_ASSETS" / "Music"
    sfx = root / "03_MISC_ASSETS" / "SFX"
    logos = root / "03_MISC_ASSETS" / "Logos"
    for d in (raw, imgs, refs, music, sfx, logos):
        d.mkdir(parents=True, exist_ok=True)
    made: dict[str, str] = {}

    # 1. landscape "talking/ambient" clips with tone audio (1920x1080 30p)
    a = raw / "clip_A_testsrc.mp4"
    _ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=8", "-f", "lavfi", "-i", "sine=f=330:d=8:sample_rate=48000",
        "-shortest", *_enc(a, ["-c:a", "aac", "-b:a", "128k"]))
    made["clip_A"] = str(a)
    b = raw / "clip_B_mandelbrot.mp4"
    _ff("-f", "lavfi", "-i", "mandelbrot=s=1920x1080:r=30", "-f", "lavfi", "-i", "anoisesrc=d=7:c=pink:a=0.05",
        "-t", "7", *_enc(b, ["-c:a", "aac", "-b:a", "128k"]))
    made["clip_B"] = str(b)
    c = raw / "clip_C_life.mp4"
    _ff("-f", "lavfi", "-i", "life=s=1920x1080:mold=10:r=30:ratio=0.08:death_color=#1b2a3a:life_color=#f4c27a",
        "-t", "6", "-an", *_enc(c))
    made["clip_C_noaudio"] = str(c)
    # 2. clip with internal hard cut + black gap (for scene/black detection)
    d = raw / "clip_D_cuts_black.mp4"
    _ff("-f", "lavfi", "-i", "smptehdbars=s=1920x1080:r=30:d=2", "-f", "lavfi", "-i", "color=c=black:s=1920x1080:r=30:d=1",
        "-f", "lavfi", "-i", "gradients=s=1920x1080:r=30:d=3:speed=0.03", "-f", "lavfi", "-i", "sine=f=220:d=6",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]", "-map", "3:a",
        *_enc(d, ["-c:a", "aac"]))
    made["clip_D_cuts"] = str(d)
    # 3. phone-style vertical clip via display rotation metadata (stored 1920x1080, displays 1080x1920)
    e = raw / "clip_E_rotated_phone.mov"
    tmp = raw / ".tmp_e.mp4"
    _ff("-f", "lavfi", "-i", "testsrc=s=1920x1080:r=30:d=4", "-an", *_enc(tmp))
    _ff("-display_rotation", "90", "-i", tmp, "-c", "copy", e)
    tmp.unlink(missing_ok=True)
    made["clip_E_rotated"] = str(e)
    # 4. variable frame rate clip
    f = raw / "clip_F_vfr.mkv"
    _ff("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=4", "-vf",
        "select='not(mod(n\\,3))+lt(mod(n\\,7)\\,2)',setpts=N/(40*TB)+0.003*mod(N\\,5)/TB", "-fps_mode", "vfr", "-an",
        *_enc(f))
    made["clip_F_vfr"] = str(f)
    # 5. speech clips (synthetic, local TTS)
    if with_speech:
        en = raw / ".tts_en.wav"
        if speech(en, "This is a short synthetic test of the editing system. Every morning starts with one small ritual. "
                      "We slow down, we breathe, and then we make something.", "Samantha"):
            g = raw / "clip_G_speech_en.mp4"
            _ff("-f", "lavfi", "-i", "color=c=#2b3a4a:s=1920x1080:r=30", "-i", en, "-shortest", "-vf",
                "drawbox=x=760:y=300:w=400:h=480:color=#d9a066@1:t=fill", *_enc(g, ["-c:a", "aac", "-b:a", "128k"]))
            en.unlink(missing_ok=True)
            made["clip_G_speech_en"] = str(g)
        hi = raw / ".tts_hi.wav"
        if speech(hi, "नमस्ते। यह एक छोटा सा परीक्षण है। हर सुबह एक नई शुरुआत है।", "Lekha"):
            h = raw / "clip_H_speech_hi.mp4"
            _ff("-f", "lavfi", "-i", "color=c=#3a2b2b:s=1920x1080:r=30", "-i", hi, "-shortest", *_enc(h, ["-c:a", "aac"]))
            hi.unlink(missing_ok=True)
            made["clip_H_speech_hi"] = str(h)
    # 6. image + logo (PIL)
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (3000, 2000), (30, 34, 40))
        dr = ImageDraw.Draw(im)
        for i in range(12):
            dr.ellipse((200 + i * 210, 500 + (i % 3) * 300, 500 + i * 210, 800 + (i % 3) * 300),
                       fill=(200 - i * 10, 120 + i * 8, 90 + i * 12))
        p = imgs / "photo_shapes.jpg"
        im.save(p, quality=92)
        made["image"] = str(p)
        lg = Image.new("RGBA", (800, 300), (0, 0, 0, 0))
        dl = ImageDraw.Draw(lg)
        dl.rounded_rectangle((0, 40, 220, 260), radius=50, fill=(217, 160, 102, 255))
        dl.rectangle((280, 110, 780, 190), fill=(244, 239, 230, 255))
        lp = logos / "demo_logo.png"
        lg.save(lp)
        made["logo"] = str(lp)
    except Exception:
        pass
    # 7. music: synthesized 120 BPM beat + pad (original), 40 s
    m = music / "synth_120bpm.wav"
    kick = "0.9*sin(2*PI*(50+110*exp(-35*mod(t,0.5)))*t)*exp(-9*mod(t,0.5))"
    hat = "0.05*(random(0)*2-1)*exp(-60*mod(t+0.25,0.5))"
    pad = "0.06*(sin(2*PI*220*t)+sin(2*PI*277.18*t)+sin(2*PI*329.63*t))"
    _ff("-f", "lavfi", "-i", f"aevalsrc='{kick}+{hat}+{pad}':s=48000:d=40", "-ac", "2", m)
    made["music"] = str(m)
    lic = music / "LICENSES.md"
    if not lic.exists():
        lic.write_text("synth_120bpm.wav — generated procedurally by rawcut fixtures; original, no third-party rights.\n")
    # 8. SFX whoosh
    w = sfx / "whoosh.wav"
    _ff("-f", "lavfi", "-i", "anoisesrc=d=0.6:c=pink:a=0.6", "-af",
        "bandpass=f=1800:w=1500,afade=t=in:d=0.25,afade=t=out:st=0.3:d=0.3", "-ar", "48000", w)
    made["sfx"] = str(w)
    # 9. reference video: fast-cut montage, 12 x 0.8 s (known cut rate)
    r = refs / "reference_fastcuts.mp4"
    cols = ["#e63946", "#f1faee", "#a8dadc", "#457b9d", "#1d3557", "#ffb703", "#fb8500", "#023047", "#8ecae6",
            "#219ebc", "#606c38", "#283618"]
    args, labels = [], []
    for i, col in enumerate(cols):
        args += ["-f", "lavfi", "-i", f"color=c={col}:s=1080x1920:r=30:d=0.8"]
        labels.append(f"[{i}:v]")
    args += ["-f", "lavfi", "-i", "sine=f=440:d=9.6"]
    _ff(*args, "-filter_complex", "".join(labels) + f"concat=n={len(cols)}:v=1:a=0[v]", "-map", "[v]", "-map",
        f"{len(cols)}:a", *_enc(r, ["-c:a", "aac"]))
    made["reference"] = str(r)
    # 10. broken media
    bad = raw / "broken_file.mp4"
    bad.write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 20)
    made["broken"] = str(bad)
    brief = root / "01_RAW_CLIPS" / project / "brief.md"
    if not brief.exists():
        brief.write_text("# Brief (synthetic test project)\n\nMake a premium ~20 second vertical reel from the clips. "
                         "Editorial typography, calm but confident pacing, captions on.\n", encoding="utf-8")
    return made
