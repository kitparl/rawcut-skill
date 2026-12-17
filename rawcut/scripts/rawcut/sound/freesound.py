"""Optional: fetch a named sound from Freesound, CC0 (public domain) only.

The API key comes from the FREESOUND_API_KEY environment variable and is never written to files or logs.
Downloads the HQ mp3 preview (no OAuth needed) into 03_MISC_ASSETS/SFX/_cc0/ with a provenance JSON.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..errors import E_NOT_FOUND, E_PERMISSION, StudioError
from ..jsonio import now_iso, write_json

API = "https://freesound.org/apiv2/search/text/"
CC0_MARK = "publicdomain/zero"


def _key() -> str:
    k = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not k:
        raise StudioError(E_PERMISSION, "no Freesound API key configured",
                          "set FREESOUND_API_KEY (free account + API key at freesound.org/apiv2/apply); "
                          "until then rawcut uses its synthesized sounds")
    return k


def search(query: str, key: str, max_duration: float = 20) -> list[dict]:
    q = urlencode({"query": query, "filter": f'license:"Creative Commons 0" duration:[0 TO {max_duration:g}]',
                   "fields": "id,name,username,license,previews,duration,url", "page_size": 15, "token": key})
    with urlopen(Request(f"{API}?{q}", headers={"User-Agent": "rawcut"}), timeout=30) as r:
        res = json.loads(r.read().decode())
    # defence in depth: trust only results whose license really is CC0
    return [x for x in res.get("results", []) if CC0_MARK in str(x.get("license", ""))]


def fetch(ws, query: str, max_duration: float = 20) -> Path:
    key = _key()
    hits = search(query, key, max_duration)
    if not hits:
        raise StudioError(E_NOT_FOUND, f"no CC0 sound on Freesound for {query!r}",
                          "try other words, or use a synthesized sound (rawcut sound list)")
    h = hits[0]
    slug = re.sub(r"[^a-z0-9]+", "-", str(h.get("name", "sound")).lower()).strip("-")[:40] or "sound"
    out = ws.shared_misc_dir("SFX") / "_cc0" / f"{h['id']}_{slug}.mp3"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(Request(h["previews"]["preview-hq-mp3"], headers={"User-Agent": "rawcut"}), timeout=60) as r:
            data = r.read()
        tmp = out.with_name(f".{out.name}.tmp")
        tmp.write_bytes(data)
        tmp.replace(out)
    write_json(out.with_suffix(".provenance.json"),
               {"source": "freesound.org", "api_terms": "non-commercial", "id": h["id"], "name": h.get("name"), "author": h.get("username"),
                "url": h.get("url"), "license": h.get("license"), "duration": h.get("duration"), "query": query,
                "fetched_at": now_iso(), "note": "CC0 1.0 public domain: no attribution required"})
    return out
