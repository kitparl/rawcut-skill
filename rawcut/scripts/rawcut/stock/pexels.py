"""Pexels photo and video search with local preview sheets and per-download credits."""
import io
import json
import re
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

from PIL import Image, ImageOps

from ..analyze import contact_sheet
from ..errors import E_EXISTS, E_NOT_FOUND, E_PROCESS, E_VALIDATION, StudioError
from ..jsonio import now_iso, read_json, sha256_file, sha256_obj, write_json
from ..probe import probe
from ..remote import request_json, secret
from . import output_size, record_selection

ROOT = "https://api.pexels.com/v1/"
CREDIT = "Media provided by Pexels · https://www.pexels.com/"


def _api(ws, endpoint):
    key = secret("PEXELS_API_KEY")
    cache = ws.safe_path(ws.cache_dir / "stock/pexels" / (sha256_obj(endpoint) + ".json"))
    if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
        return read_json(cache)
    result = request_json(ROOT + endpoint, {"Authorization": key})
    if key in json.dumps(result):
        raise StudioError(E_PROCESS, "invalid Pexels response")
    write_json(cache, result)
    return result


def _media(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".pexels.com"):
        raise StudioError(E_PROCESS, "unexpected Pexels media host")
    return urlopen(url, timeout=60)


def _variant(hit, kind, w, h):
    if kind == "image":
        return hit["src"]["original"], hit["width"], hit["height"]
    variants = sorted((v for v in hit["video_files"] if v["file_type"] == "video/mp4"
                       and v.get("width") and v.get("height")), key=lambda v: v["width"] * v["height"])
    if not variants:
        return None
    choice = next((v for v in variants if v["width"] >= w and v["height"] >= h), variants[-1])
    return choice["link"], choice["width"], choice["height"]


def _index(ws, project, kind, aid):
    return ws.safe_path(ws.cache_dir / "stock/pexels" / (sha256_obj([project, kind, aid]) + ".json"))


def search(ws, query, *, project=None, kind="video", orientation=None, min_duration=0, min_width=0,
           min_height=0, per_page=12):
    if (kind not in ("image", "video") or not 1 <= per_page <= 80 or not 1 <= len(query.strip()) <= 100
            or min(min_width, min_height, min_duration) < 0 or secret("PEXELS_API_KEY") in query):
        raise StudioError(E_VALIDATION, "use 1–100 characters, 1–80 results and nonnegative minimums")
    w, h = output_size(ws, project)
    orientation = orientation or ("vertical" if h > w else "horizontal" if w > h else "any")
    params = dict(query=query, per_page=per_page)
    if orientation != "any":
        params["orientation"] = "portrait" if orientation == "vertical" else "landscape"
    video = kind == "video"
    data = _api(ws, ("videos/search?" if video else "search?") + urlencode(params))
    candidates, tiles, labels = [], [], []
    try:
        for hit in data["videos" if video else "photos"]:
            size = _variant(hit, kind, max(w, min_width), max(h, min_height))
            if not size or (video and hit["duration"] < min_duration):
                continue
            _, width, height = size
            facing = "vertical" if height > width else "horizontal" if width > height else "square"
            if orientation not in ("any", facing) or width < min_width or height < min_height:
                continue
            n = len(candidates) + 1
            c = dict(number=n, id=hit["id"], pageURL=hit["url"], tags=hit.get("alt") or query,
                     author=hit["user"]["name"] if video else hit["photographer"], duration=hit.get("duration"),
                     width=width, height=height, orientation=facing)
            candidates.append(c)
            labels.append(f"#{n}  ID {hit['id']}  {width}x{height}")
            try:
                with _media(hit["image"] if video else hit["src"]["medium"]) as stream:
                    with Image.open(io.BytesIO(stream.read(8000000))) as im:
                        tiles.append(ImageOps.pad(im.convert("RGB"), (380, 214)))
            except (StudioError, OSError, ValueError, HTTPException):
                tiles.append(Image.new("RGB", (380, 214)))
                c["preview_missing"] = True
            write_json(_index(ws, project, kind, hit["id"]), dict(query=query, width=width, height=height))
    except (KeyError, TypeError, ValueError):
        raise StudioError(E_PROCESS, "invalid Pexels search results") from None
    sheet = None
    if tiles:
        sheet = ws.safe_path(ws.cache_dir / "stock/pexels" / (sha256_obj(candidates) + ".png"))
        contact_sheet(tiles, labels, sheet, cols=min(4, len(tiles)), tile_h=214, title=CREDIT)
    return dict(source="pexels", credit=CREDIT, query=query, type=kind, count=len(candidates),
                candidates=candidates, contact_sheet=ws.rel(sheet) if sheet else None)


def fetch(ws, asset_id, *, project=None, kind="video"):
    if kind not in ("video", "image") or not re.fullmatch("[0-9]{1,18}", str(asset_id)):
        raise StudioError(E_VALIDATION, "provide a numeric Pexels ID and media type")
    aid = int(asset_id)
    video = kind == "video"
    hit = _api(ws, ("videos/videos/" if video else "photos/") + str(aid))
    w, h = output_size(ws, project)
    ref = read_json(_index(ws, project, kind, aid), {})
    try:
        if hit["id"] != aid:
            raise ValueError
        author = hit["user"]["name"] if video else hit["photographer"]
        page = hit["url"]
        variant = _variant(hit, kind, ref.get("width", w), ref.get("height", h))
    except (KeyError, ValueError, TypeError):
        raise StudioError(E_PROCESS, "invalid Pexels media response") from None
    if not variant:
        raise StudioError(E_NOT_FOUND, "no downloadable MP4")
    url, width, height = variant
    ext = ".mp4" if video else ".jpg"
    folder = ws.safe_path(ws.shared_misc_dir("Stock_Assets") / "pexels")
    folder.mkdir(parents=True, exist_ok=True)
    path = ws.safe_path(folder / f"{aid}_{width}x{height}{ext}")
    side = ws.safe_path(str(path) + ".provenance.json")
    if path.exists() or side.exists():
        old = read_json(side, {})
        if not path.exists() or old.get("id") != aid or old.get("sha256") != sha256_file(path):
            raise StudioError(E_EXISTS, "Pexels destination already occupied")
    else:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            part = Path(tmp) / path.name
            try:
                with _media(url) as response, part.open("wb") as dest:
                    while chunk := response.read(1024 * 1024):
                        dest.write(chunk)
                    if not dest.tell() or int(response.headers.get("Content-Length", dest.tell())) != dest.tell():
                        raise ValueError
                if video:
                    if not probe(part).get("video"):
                        raise ValueError
                else:
                    with Image.open(part) as im:
                        im.verify()
            except (OSError, ValueError, HTTPException):
                raise StudioError(E_PROCESS, "invalid or incomplete Pexels download") from None
            part.replace(path)
        write_json(side, dict(source="pexels", id=aid, author=author, pageURL=page, query=ref.get("query"),
                              license="Pexels License", license_url="https://www.pexels.com/license/",
                              commercial_use=True, attribution_required=False, fetched_at=now_iso(),
                              attribution=f"{author} via Pexels · {page}", sha256=sha256_file(path),
                              restrictions="Check releases, trademarks and endorsements. No standalone redistribution."))
    if project and ref:
        record_selection(ws, project, path, ref["query"])
    return path
