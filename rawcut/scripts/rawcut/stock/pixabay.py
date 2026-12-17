"""Pixabay image/video adapter. Only API requests carry credentials. Never log a request URL."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote_plus, urlencode, urlsplit
from urllib.request import Request, urlopen

from ..analyze import contact_sheet
from ..errors import E_EXISTS, E_NOT_FOUND, E_PERMISSION, E_PROCESS, E_VALIDATION, StudioError
from ..jsonio import now_iso, read_json, sha256_obj, write_json
from ..probe import IMAGE_EXT
from . import output_size, record_selection

API = {"image": "https://pixabay.com/api/", "video": "https://pixabay.com/api/videos/"}
TTL = 24 * 3600
LICENSE = "Pixabay Content License"
LICENSE_URL = "https://pixabay.com/service/license-summary/"
RESTRICTIONS = ("Create a new work. No standalone resale or distribution, trademark use, misleading endorsement, "
                "political, offensive or unlawful use. No commercial use of depicted brands/logos in relation "
                "to goods or services. Check people, property and other third-party rights and releases. "
                "See https://pixabay.com/service/terms/.")


def _key() -> str:
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        raise StudioError(E_PERMISSION, "no Pixabay API key configured",
                          "sign in at https://pixabay.com/api/docs/ and set PIXABAY_API_KEY in the environment")
    return key


def _cache(ws) -> Path:
    return ws.safe_path(ws.cache_dir / "stock/pixabay")


def _delay(headers, default: int) -> int:
    values = [str(headers.get(h, "")) for h in ("Retry-After", "X-RateLimit-Reset")]
    seconds = max((int(v) for v in values if v.isdecimal() and len(v) < 10), default=default)
    return max(1, seconds)


def _request(url: str, cache: Path | None = None):
    """Bounded retries. Share exhausted API windows between separate CLI invocations."""
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not (host == "pixabay.com" or host.endswith(".pixabay.com")):
        raise StudioError(E_PROCESS, "unexpected Pixabay media host")
    reset = cache / "reset.json" if cache else None
    for attempt in range(3):
        if reset:
            wait = (read_json(reset) or 0) - time.time()
            if wait > 120:
                raise StudioError(E_PROCESS, "Pixabay rate limit reached", "retry after the rate window resets")
            if wait > 0:
                time.sleep(wait)
        try:
            response = urlopen(Request(url, headers={"User-Agent": "rawcut"}), timeout=60)
            headers = getattr(response, "headers", {})
            if reset and str(headers.get("X-RateLimit-Remaining")) == "0":
                write_json(reset, time.time() + _delay(headers, 60))
            return response
        except HTTPError as exc:
            exc.close()
            if exc.code == 429:
                delay = _delay(exc.headers or {}, 2 ** (attempt + 1))
                if reset:
                    write_json(reset, time.time() + delay)
                elif attempt < 2 and delay <= 120:
                    time.sleep(delay)
                if attempt < 2 and delay <= 120:
                    continue
            raise StudioError(E_PROCESS, f"Pixabay request failed (HTTP {exc.code})",
                              "check the key and request limits, then retry later") from None
        except (OSError, HTTPException, ValueError):
            raise StudioError(E_PROCESS, "Pixabay connection failed", "check connectivity and retry later") from None


def _api(ws, kind: str, params: dict) -> tuple[dict, Path]:
    key = _key()
    if kind not in API:
        raise StudioError(E_VALIDATION, "stock type must be video or image")
    cache = _cache(ws)
    path = cache / (sha256_obj([kind, params]) + ".json")
    if path.is_file() and time.time() - path.stat().st_mtime < TTL:
        return read_json(path), path
    try:
        with _request(API[kind] + "?" + urlencode(dict(params, key=key)), cache) as response:
            data = json.loads(response.read())
        if not isinstance(data, dict) or not isinstance(data.get("hits"), list):
            raise ValueError
        # Refuse echoed credentials, even in unexpected response fields.
        encoded = json.dumps(data, ensure_ascii=False)
        if key in encoded or quote_plus(key) in encoded:
            raise ValueError
    except (ValueError, OSError, HTTPException):
        raise StudioError(E_PROCESS, "invalid or incomplete Pixabay response") from None
    write_json(path, data)
    return data, path


def _orientation(w, h):
    return "vertical" if h > w else "horizontal" if w > h else "any"


def _renditions(hit: dict) -> list[dict]:
    if "videos" in hit:
        return [dict(v, name=name) for name, v in hit["videos"].items()
                if name in ("tiny", "small", "medium", "large") and v.get("url") and v.get("width") and v.get("height")]
    w, h = hit["imageWidth"], hit["imageHeight"]
    variants = []
    for name, limit in (("webformat", 640), ("largeImage", 1280), ("fullHD", 1920), ("image", max(w, h))):
        url = hit.get(name + "URL")
        if url:
            scale = min(1, limit / max(w, h))
            variants.append({"name": name, "url": url, "width": hit.get(name + "Width") or round(w * scale),
                             "height": hit.get(name + "Height") or round(h * scale)})
    return variants


def choose_rendition(hit: dict, width: int, height: int) -> dict:
    variants = sorted(_renditions(hit), key=lambda v: v["width"] * v["height"])
    if not variants:
        raise StudioError(E_NOT_FOUND, "no downloadable Pixabay rendition")
    return next((v for v in variants if v["width"] >= width and v["height"] >= height), variants[-1])


def _poster(hit: dict):
    from PIL import Image, ImageOps
    videos = hit.get("videos", {})
    url = hit.get("previewURL") or next((videos[name]["thumbnail"] for name in ("tiny", "small", "medium", "large")
                                          if videos.get(name, {}).get("thumbnail")), None)
    if not url:
        raise StudioError(E_NOT_FOUND, "no Pixabay thumbnail")
    with _request(url) as response:
        with Image.open(io.BytesIO(response.read())) as im:
            return ImageOps.pad(im.convert("RGB"), (380, 214), color=(24, 24, 27))


def _index(ws, project, kind):
    return _cache(ws) / ("index-" + sha256_obj([project, kind]) + ".json")


def search(ws, query: str, *, project: str | None = None, kind: str = "video",
           orientation: str | None = None, min_duration: float = 0, min_width: int = 0,
           min_height: int = 0, per_page: int = 12) -> dict:
    key = _key()
    query = query.strip()
    if not 1 <= len(query) <= 100 or key in query or quote_plus(key) in query:
        raise StudioError(E_VALIDATION, "provide a 1–100 character search phrase without credentials")
    if not 3 <= per_page <= 200 or min(min_duration, min_width, min_height) < 0:
        raise StudioError(E_VALIDATION, "use per-page 3–200 and nonnegative minimums")
    size = output_size(ws, project)
    orientation = orientation or _orientation(*size)
    if orientation not in ("vertical", "horizontal", "any"):
        raise StudioError(E_VALIDATION, "invalid orientation")
    params = dict(q=query, safesearch="true", per_page=per_page, min_width=min_width, min_height=min_height)
    if kind == "image":
        params["orientation"] = "all" if orientation == "any" else orientation
    data, cached = _api(ws, kind, params)
    candidates, hits, labels = [], [], []
    index = _index(ws, project, kind)
    refs = read_json(index, {})
    for hit in data["hits"]:
        if (kind == "video" and hit["duration"] < min_duration) or not _renditions(hit):
            continue
        v = choose_rendition(hit, max(size[0], min_width), max(size[1], min_height))
        w, h = v["width"], v["height"]
        facing = _orientation(w, h)
        if w < min_width or h < min_height or orientation not in ("any", facing):
            continue
        n = len(candidates) + 1
        hits.append(hit)
        candidates.append(dict(number=n, id=hit["id"], pageURL=hit["pageURL"], tags=hit.get("tags"),
                               author=hit.get("user"), duration=hit.get("duration"), width=w, height=h,
                               orientation=facing))
        duration = f"{hit['duration']}s" if kind == "video" else "still"
        labels.append(f"#{n}   ID {hit['id']}   {duration}   {w}x{h}   {facing if w != h else 'square'}")
        refs[str(hit["id"])] = dict(query=query, cache=cached.name, width=min_width, height=min_height)
    sheet = None
    if hits:
        write_json(index, refs)
        sheet = cached.with_name(sha256_obj([cached.name, labels]) + ".png")
        if not sheet.exists() or sheet.stat().st_mtime_ns < cached.stat().st_mtime_ns:
            from PIL import Image, ImageDraw
            tiles = []
            for hit, candidate in zip(hits, candidates):
                try:
                    tiles.append(_poster(hit))
                except (StudioError, OSError, ValueError, HTTPException):
                    tile = Image.new("RGB", (380, 214), "#202124")
                    ImageDraw.Draw(tile).text((90, 100), "Preview unavailable - skip", fill="white")
                    tiles.append(tile)
                    candidate["preview_missing"] = True
            with tempfile.TemporaryDirectory(dir=sheet.parent) as tmp:
                grid = contact_sheet(tiles, labels, Path(tmp) / "grid.png", cols=min(4, len(tiles)), tile_h=214,
                                     title=f"Pixabay  /  {kind}  /  {len(hits)} results")
                grid.replace(sheet)
            write_json(sheet.with_suffix(".missing.json"), [c["id"] for c in candidates if c.get("preview_missing")])
        else:
            missing = read_json(sheet.with_suffix(".missing.json"), [])
            for candidate in candidates:
                if candidate["id"] in missing:
                    candidate["preview_missing"] = True
    return dict(source="pixabay", query=query, type=kind, count=len(hits), candidates=candidates,
                contact_sheet=ws.rel(sheet) if sheet else None)


def _download(url: str, out: Path, kind: str, rendition: dict):
    """Stream to the destination filesystem. Never publish incomplete responses."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent, prefix=".stock-", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with _request(url) as response, path.open("wb") as stream:
            length = getattr(response, "headers", {}).get("Content-Length")
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
            size = stream.tell()
            if not size or length is not None and size != int(length):
                raise ValueError
        rendition["size"] = size
        if kind == "image":
            from PIL import Image
            with Image.open(path) as im:
                rendition.update(width=im.width, height=im.height)
                im.verify()
        path.replace(out)
    except (OSError, HTTPException, ValueError):
        raise StudioError(E_PROCESS, "incomplete or invalid Pixabay download") from None
    finally:
        path.unlink(missing_ok=True)


def fetch(ws, asset_id: int, *, project: str | None = None, kind: str = "video") -> Path:
    _key()
    if kind not in API or not re.fullmatch(r"[0-9]{1,18}", str(asset_id)):
        raise StudioError(E_VALIDATION, "provide a numeric Pixabay id and type video or image")
    asset_id = int(asset_id)
    ref = read_json(_index(ws, project, kind), {}).get(str(asset_id), {})
    cached = ws.safe_path(_cache(ws) / ref["cache"]) if ref else None
    if cached and cached.is_file() and time.time() - cached.stat().st_mtime < TTL:
        data = read_json(cached)
    else:
        data, _ = _api(ws, kind, {"id": asset_id, "safesearch": "true"})
    hit = next((h for h in data["hits"] if h["id"] == asset_id), None)
    if not hit:
        raise StudioError(E_NOT_FOUND, "Pixabay id unavailable for this media type")
    w, h = output_size(ws, project)
    v = choose_rendition(hit, max(w, ref.get("width", 0)), max(h, ref.get("height", 0)))
    ext = Path(urlsplit(v["url"]).path).suffix.lower()
    ext = ".mp4" if kind == "video" else ext if ext in IMAGE_EXT else ".jpg"
    slug = re.sub("[^a-z0-9]+", "-", hit.get("tags", "").lower()).strip("-")[:45] or kind
    folder = ws.safe_path(ws.shared_misc_dir("Stock_Assets") / "pixabay")
    rendition = {k: v[k] for k in ("name", "width", "height")}
    out = folder / f"{asset_id}_{slug}{ext}"
    reused = False
    # Another project may have fetched a different size. Keep old timelines usable.
    for candidate in (out, folder / f"{asset_id}_{slug}-{v['name']}{ext}"):
        out = ws.safe_path(candidate)
        sidecar = out.with_name(out.name + ".provenance.json")
        if not out.exists():
            break
        old = read_json(ws.safe_path(sidecar), {})
        previous = old.get("rendition", {})
        if (old.get("id") == asset_id and previous.get("name") == v["name"]
                and previous.get("size") == out.stat().st_size):
            reused = True
            break
    else:
        raise StudioError(E_EXISTS, "Pixabay destination already occupied by different media")
    if not reused:
        _download(v["url"], out, kind, rendition)
        write_json(sidecar, dict(source="pixabay", id=asset_id, pageURL=hit["pageURL"], author=hit["user"],
                                 user_id=hit["user_id"], tags=hit["tags"], query=ref.get("query"),
                                 rendition=rendition, license=LICENSE, license_url=LICENSE_URL, fetched_at=now_iso(),
                                 commercial_use=True, attribution_required=False, restrictions=RESTRICTIONS))
    if project and ref.get("query"):
        record_selection(ws, project, out, ref["query"])
    return out
