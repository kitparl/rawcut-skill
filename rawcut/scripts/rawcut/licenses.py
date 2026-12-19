"""Resolve rights only for assets used by this timeline. Unknown is never implicit permission."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from .jsonio import atomic_write_text, read_json, sha256_file, write_json
from .paths import MISC, RAW, SKILL_DIR

UNKNOWN = "unknown"
ICONS = "remotion/src/icons/icons.json"
MAP = "remotion/src/data/worldDots.json"
COLUMNS = ("path", "kind", "source", "author", "license", "license_url", "commercial_use",
           "attribution_required", "attribution", "pageURL", "id", "query", "api_terms", "restrictions")
TABLE = ("license", "author", "license_url", "commercial_use", "attribution_required", "attribution")


def _local_license(ws, path: Path) -> dict | None:
    table = ws.safe_path(path.parent / "LICENSES.md")
    if not table.is_file():
        return None
    for line in table.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [s.strip().strip("`") for s in line.strip().strip("|").split("|")]
        if len(parts) >= 2 and parts[0] == path.name:
            return dict(zip(TABLE, parts[1:]), source="LICENSES.md")
    return None


def _flag(value):
    return {"true": True, "false": False, "yes": True, "no": False}.get(str(value).lower(), UNKNOWN)


def _metadata(ws, path: str, kind: str) -> dict:
    p = Path(path)
    if path == "system-emoji-font":
        return dict(source="system", restrictions="Browser emoji fallback. Exact system face unverified.")
    if path == ICONS:
        return dict(source="Lucide", license="ISC / MIT (Feather-derived icons)",
                    license_url="https://lucide.dev/license", author="Lucide Icons and Contributors / Cole Bemis",
                    commercial_use=True, attribution_required=True,
                    attribution="Lucide icons © 2026 Lucide Icons and Contributors (ISC) · "
                                "Feather © 2013–present Cole Bemis (MIT) · https://lucide.dev/license")
    if path == MAP:
        return dict(source="Natural Earth", author="Natural Earth", license="Public domain",
                    license_url="https://www.naturalearthdata.com/about/terms-of-use/",
                    commercial_use=True, attribution_required=False, attribution="Made with Natural Earth")
    if path.startswith("assets/fonts/") and ".." not in p.parts and kind == "font":
        font = SKILL_DIR / p
        ofl = font.parent / "OFL.txt"
        if font.is_file() and ofl.is_file():
            author = ofl.read_text(encoding="utf-8-sig").splitlines()[0]
            return dict(source="bundled", author=author, license="SIL Open Font License 1.1",
                        license_url="https://openfontlicense.org/open-font-license-official-text/",
                        commercial_use=True, attribution_required=False, attribution=f"{p.parent.name} · {author}")
        return {}
    if p.is_absolute() and not p.is_relative_to(ws.root):
        return {}  # system font, never look up arbitrary external sidecars
    fp = ws.safe_path(path)
    for side in (fp.with_name(fp.name + ".provenance.json"), fp.with_suffix(".provenance.json")):
        if ws.safe_path(side).is_file():
            try:
                info = read_json(side)
            except (OSError, ValueError):
                return {}
            if not isinstance(info, dict):
                return {}
            if info.get("synthetic"):
                info.setdefault("source", info.get("engine", "synthetic"))
            return info
    if p.parts[:1] == (MISC,):
        local = _local_license(ws, fp)
        if local:
            return local
        if p.parts[:3] == (MISC, "SFX", "_generated") and kind in ("music", "sfx", "audio"):
            return dict(source="rawcut", author="rawcut", license="Original synthesized sound (license-free)",
                        commercial_use=True, attribution_required=False)
        if p.parts[:3] == (MISC, "SFX", "_cc0"):
            return dict(source="freesound.org", api_terms="non-commercial")
    if p.parts[:1] == (RAW,) or kind == "voiceover" or p.parts[:2] == (MISC, "Voiceovers"):
        return dict(source="own", author="Creator", license="Own work", commercial_use=True,
                    attribution_required=False)
    return {}


def resolve(ws, path: str | Path, kind: str) -> dict:
    p = Path(path)
    if p.is_relative_to(ws.root):
        p = p.relative_to(ws.root)
    elif p.is_relative_to(SKILL_DIR):
        p = p.relative_to(SKILL_DIR)
    path = str(p)
    data = _metadata(ws, path, kind)
    row = {k: data.get(k) for k in COLUMNS}
    row.update(path=path, kind=kind, source=data.get("source") or UNKNOWN, license=data.get("license") or UNKNOWN,
               pageURL=data.get("pageURL") or data.get("url"))
    for key in ("user_id", "tags", "rendition", "fetched_at", "synthetic", "vfx", "font", "model", "estimated_usd"):
        if key in data:
            row[key] = data[key]
    if str(row["source"]).lower() in ("freesound", "freesound.org"):
        row["api_terms"] = "non-commercial"
        row["api_terms_url"] = "https://freesound.org/help/tos_api/"
        row["restrictions"] = "Commercial API use needs a separate license from UPF."
    if str(row["license"]).startswith(("http://", "https://")):
        row["license_url"] = row["license"]
    terms = f"{row['license']} {row['license_url']}".lower()
    commercial, required = _flag(row["commercial_use"]), _flag(row["attribution_required"])
    if "publicdomain/zero" in terms or re.search(r"\bcc[ -]?0\b", terms):
        row["license"] = "CC0 1.0"
        row["license_url"] = row["license_url"] or "https://creativecommons.org/publicdomain/zero/1.0/"
        commercial, required = True, False
    elif re.search(r"\bby[- ]nc\b|non[- ]?commercial|\bnc\b", terms):
        commercial = False
        if "by" in terms:
            required = True
    elif re.search(r"\bcc[ -]by\b|creativecommons.org/licenses/by/", terms):
        required = True
        if commercial == UNKNOWN and not re.search(r"\bnd\b", terms):
            commercial = True
    if _flag(data.get("commercial_use")) is False:
        commercial = False
    row.update(commercial_use=commercial, attribution_required=required)
    if not row["attribution"]:
        if row["source"] == "pixabay":
            row["attribution"] = f"{row['author']} via Pixabay · {row['pageURL']}"
        elif required is True or row["source"] not in (UNKNOWN, "own", "rawcut", "system"):
            row["attribution"] = " · ".join(str(x) for x in (p.name, row["author"], row["license"],
                                                             row["license_url"], row["pageURL"]) if x)
        else:
            row["attribution"] = ""
    return row


def _elements(value):
    if isinstance(value, dict):
        if "type" in value:
            yield value["type"], value.get("props") or {}
        for child in value.values():
            yield from _elements(child)
    elif isinstance(value, list):
        for child in value:
            yield from _elements(child)


def _explainer(props):
    from .explainer.qc import FONT_FILES, glyph_issues
    from .explainer.typepacks import PACKS, DEFAULT_PACK
    fonts = PACKS[props.get("typePack") or DEFAULT_PACK]["fonts"]
    for font in fonts + FONT_FILES[props.get("theme", "mono-dot")]:
        yield "assets/fonts/" + font, "font"
    if glyph_issues(props)[1]:
        yield "system-emoji-font", "font"
    for name, args in _elements(props.get("scenes", [])):
        if name == "map" or (name == "scene3d" and args.get("kind") == "globe"):
            yield MAP, "map"
        if name == "scene3d" and args.get("kind") == "text":
            yield "assets/fonts/Poppins/Poppins-Black.ttf", "font"
        if (name in ("icon", "mover", "crowd") or (name == "place" and args.get("kind", "city") != "city")
                or name == "diagram" and any(n.get("icon") for n in args.get("nodes", []))):
            yield ICONS, "icon"
        if args.get("path") and isinstance(args["path"], str):
            yield args["path"], "graphic"


def _assets(tl, render_report):
    tracks = tl["tracks"]
    for track in ("video", "overlay", "graphics", "audio"):
        for clip in tracks.get(track, []):
            props = clip.get("props") or {}
            if clip.get("type") == "explainer":
                yield from _explainer(props)
            path = clip.get("path") or props.get("path")
            if path:
                kind = clip.get("role") or clip.get("type") or "graphic"
                yield path, "video" if clip.get("freeze_of") else kind
    cap = tl.get("captions") or {}
    if cap.get("path"):
        yield cap["path"], "caption"
    graphics = (render_report or {}).get("graphics") or {}
    for path in graphics.get("font_paths", []):
        yield path, "font"


def manifest(ws, tl: dict, render_report: dict | None = None) -> dict:
    rows = {}
    for path, kind in _assets(tl, render_report):
        if path not in rows:
            rows[path] = resolve(ws, path, kind)
            font = rows[path].get("font")
            if rows[path].get("vfx") and font == "assets/fonts/Poppins/Poppins-Black.ttf":
                rows[font] = resolve(ws, font, "font")
    for shot in tl.get("provenance", {}).get("stock_shots", []):
        if shot["path"] in rows:
            rows[shot["path"]]["query"] = shot["query"]
    return dict(schema="rawcut.licenses/1", project=tl.get("project"), version=tl.get("version"),
                rights=tl.get("rights", "commercial"), assets=list(rows.values()))


def issues(report):
    blocked, unknown = [], []
    for row in report["assets"]:
        if row["commercial_use"] is False or row["api_terms"] == "non-commercial":
            blocked.append(row["path"])
        elif row["commercial_use"] == UNKNOWN:
            unknown.append(row["path"])
    return {"non_commercial": blocked, "unknown": unknown}


def write_reports(ws, folder: Path, report: dict) -> list[dict]:
    rows = report["assets"]
    credits = []
    for row in sorted(rows, key=lambda x: x["attribution_required"] is not True):
        line = row["attribution"]
        if line and line not in credits:
            credits.append(line)
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        # Prevent spreadsheet applications interpreting contributor names as formulas.
        writer.writerow({k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                         else v for k, v in row.items()})
    files = {"license_report": folder / "License_Report.json", "credits": folder / "Credits.txt",
             "asset_sources": folder / "Asset_Sources.csv"}
    write_json(files["license_report"], report)
    atomic_write_text(files["credits"], "\n".join(credits) + "\n")
    atomic_write_text(files["asset_sources"], buf.getvalue())
    return [{"kind": k, "path": ws.rel(p), "sha256": sha256_file(p)} for k, p in files.items()]
