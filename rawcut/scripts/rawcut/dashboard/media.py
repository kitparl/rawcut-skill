"""Stream imports to a hidden sibling and publish without replacing existing files."""

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

from ..ingest import HashCache, ingest
from ..paths import validate_project_name
from ..probe import FORMATS, classify_ext, probe, verify_decodable
from ..tools import ffmpeg_path
from .common import check, lock, safe


def destinations(ws, p):
    validate_project_name(p)
    return {
        "Footage": ws.raw_dir(p),
        "References": ws.ref_dir(p),
        "Assets": ws.misc_dir(p),
        "Global references": ws.global_ref_dir(),
        **{k: ws.shared_misc_dir(k) for k in ("Music", "SFX", "Stock_Assets")},
    }


def validate(path, kind):
    if kind == "font":
        from fontTools.ttLib import TTFont

        try:
            with TTFont(path, fontNumber=0) as font:
                check(font.getBestCmap())
        except Exception:  # noqa: BLE001 - font parsers use multiple exception types
            raise ValueError("Invalid font file") from None
        return
    details = probe(path, restricted=True)
    check(
        details["video"] if kind == "image" else details["duration"] and details["duration"] > 0,
        "No valid media stream",
    )
    check(not verify_decodable(path, seconds=0.2), "Cannot decode file")


def upload(ws, project, bucket, name, stream, length):
    check(project in ws.list_projects() and length > 0, "Select a project and nonempty file")
    check(0 < len(name.encode()) <= 230 and not re.search(r"^[.]|[/\\\x00-\x1f]", name), "Invalid filename")
    folder = safe(ws, destinations(ws, project)[bucket])
    target = folder / name
    kind = classify_ext(target)
    allowed = {
        "Music": {"audio"},
        "SFX": {"audio"},
        "References": {"video", "image"},
        "Global references": {"video", "image"},
        "Assets": {"image", "video", "audio", "font"},
    }
    check(kind in allowed.get(bucket, {"video", "image", "audio"}), "Unsupported media for this destination")
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".upload-", suffix=target.suffix) as out:
        while length:
            chunk = stream.read(min(length, 1024 * 1024))
            check(chunk, "Incomplete upload")
            out.write(chunk)
            digest.update(chunk)
            length -= len(chunk)
        out.flush()
        os.fsync(out.fileno())
        validate(Path(out.name), kind)
        with lock(ws):
            safe(ws, folder)
            safe(ws, ws.cache_dir / "hashes.json")
            cache = HashCache(ws)
            for old in ws.walk_files(folder)[0]:
                if old.is_symlink() or old.stat().st_size != out.tell():
                    continue
                if cache.get(old, ws.rel(old)) == digest.hexdigest():
                    return {"path": ws.rel(old), "duplicate": True}
            for i in range(1, 10001):
                candidate = target if i == 1 else target.with_stem(f"{target.stem} ({i})")
                try:
                    os.link(out.name, candidate)
                except FileExistsError:
                    continue
                break
            else:
                raise ValueError("Too many name conflicts")
            stat = candidate.stat()
            rel = ws.rel(candidate)
            cache.data[f"{rel}|{stat.st_size}|{stat.st_mtime_ns}"] = digest.hexdigest()
            cache.dirty = True
            cache.save()
            return {"path": rel, "duplicate": False}


def refresh(ws, p, shared):
    for project in ws.list_projects() if shared else [p]:
        ingest(ws, project)


def derivative(ws, file, mode, settings):
    """Independent, content-versioned preview cache. No in-place conversion."""
    path = safe(ws, ws.root / file["path"])
    width = int(settings.get("thumbnail", 480))
    quality = int(settings.get("proxy", 720))
    check(width in (320, 480, 720) and quality in (480, 720, 1080))
    key = file["id"] + f"-{mode}-{width}-{quality}"
    audio = file["kind"] == "audio"
    ext = {"thumb": ".jpg", "wave": ".png", "strip": ".jpg", "proxy": ".m4a" if audio else ".mp4"}[mode]
    dest = safe(ws, ws.cache_dir / "dashboard" / (key + ext))
    if dest.is_file():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    duration = file.get("duration") or 0
    args = [
        ffmpeg_path(),
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        FORMATS,
    ]
    if mode == "thumb" and duration:
        args += ["-ss", str(min(duration * 0.22, 8))]
    args += ["-i", str(path), "-threads", "2", "-filter_threads", "1"]
    if mode == "thumb":
        args += ["-vf", f"scale={width}:{width}:force_original_aspect_ratio=decrease", "-frames:v", "1"]
    elif mode == "strip":
        check(duration > 0)
        args += [
            "-vf",
            (
                f"fps={16 / duration}:round=up,scale=144:90:force_original_aspect_ratio=decrease,"
                "pad=144:90:(ow-iw)/2:(oh-ih)/2,tile=16x1"
            ),
            "-frames:v",
            "1",
        ]
    elif mode == "wave":
        args += [
            "-filter_complex",
            "aformat=channel_layouts=mono,aresample=4000,showwavespic=s=1600x96:colors=0x9cc7ab:scale=sqrt",
            "-frames:v",
            "1",
        ]
    else:
        args += (
            ["-vn"]
            if audio
            else [
                "-vf",
                (
                    f"scale={quality}:{quality}:force_original_aspect_ratio=decrease:"
                    "force_divisible_by=2,setsar=1"
                ),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "22",
            ]
        )
        args += ["-c:a", "aac", "-movflags", "+faststart"]
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / dest.name
        subprocess.run([*args, str(tmp)], timeout=3600, check=True, stderr=subprocess.DEVNULL)
        check(tmp.is_file() and tmp.stat().st_size, "Preview unavailable")
        tmp.replace(dest)
    return dest
