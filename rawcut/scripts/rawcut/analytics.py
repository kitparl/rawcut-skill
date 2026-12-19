"""Read-only post metrics. Keep distribution outcomes separate from creative approvals."""
import re
from statistics import median
from urllib.parse import urlencode

from .errors import E_PROCESS, E_VALIDATION, StudioError
from .jsonio import append_jsonl, now_iso, read_jsonl
from .learn import Knowledge
from .ops import load_timeline
from .remote import request_json, secret


def fetch(platform, media_id):
    try:
        if platform == "youtube":
            params = urlencode({"part": "statistics", "id": media_id})
            result = request_json("https://www.googleapis.com/youtube/v3/videos?" + params,
                                  {"X-Goog-Api-Key": secret("YOUTUBE_API_KEY")})
            item = result["items"][0]
            if item["id"] != media_id:
                raise ValueError
            stats = item["statistics"]
            return {key: stats[field] for key, field in (("views", "viewCount"), ("likes", "likeCount"),
                                                        ("comments", "commentCount")) if field in stats}
        url = f"https://graph.instagram.com/v23.0/{media_id}/insights?metric=views,likes,comments,shares,saved"
        data = request_json(url, {"Authorization": "Bearer " + secret("INSTAGRAM_ACCESS_TOKEN")})
        return {row["name"]: row["values"][0]["value"] for row in data["data"] if row.get("values")}
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        raise StudioError(E_PROCESS, "no usable insights returned for that post") from None


def _events(ws):
    return ws.safe_path(ws.knowledge_dir / "analytics.jsonl")


def latest(ws):
    return {(e["platform"], e["media_id"]): e for e in read_jsonl(_events(ws))}


def record(ws, project, version, platform, media_id, metrics=None):
    if (platform not in ("youtube", "instagram") or not isinstance(media_id, str)
            or not re.fullmatch(r"[\w-]{1,64}" if platform == "youtube" else r"[0-9]{1,32}", media_id, re.ASCII)):
        raise StudioError(E_VALIDATION, "provide a platform and post ID")
    v, tl = load_timeline(ws, project, version)
    prior = latest(ws).get((platform, media_id))
    if prior and (prior["project"], prior["version"]) != (project, v):
        raise StudioError(E_VALIDATION, "post already linked to another edit")
    source = "manual" if metrics is not None else "api"
    raw = metrics if metrics is not None else fetch(platform, media_id)
    if not isinstance(raw, dict) or "views" not in raw:
        raise StudioError(E_VALIDATION, "views are required")
    values = {}
    for k in ("views", "likes", "comments", "shares", "saved"):
        if k in raw:
            if not re.fullmatch("[0-9]{1,19}", str(raw[k])):
                raise StudioError(E_VALIDATION, f"{k} must be a nonnegative integer")
            values[k] = int(raw[k])
    kn = Knowledge(ws)
    scope = kn.scope(project)
    ids = {r["id"] for r in kn.retrieve(scope, limit=None)}
    applied = sorted(ids.intersection(tl.get("provenance", {}).get("knowledge_applied", [])))
    video = tl["tracks"]["video"]
    if video and video[0]["type"] == "explainer":
        look = "theme " + video[0]["props"]["theme"]
    else:
        look = "type system " + tl["style"]["type_system"]
    event = dict(look=look, project=project, version=v, platform=platform, media_id=media_id, recorded_at=now_iso(),
                 source=source, metrics=values, rules=prior["rules"] if prior else applied,
                 profile=prior["profile"] if prior else {k: scope.get(k) for k in ("user", "brand", "client")})
    append_jsonl(_events(ws), event)
    return event


def report(ws, project):
    """Compare medians by platform and profile. Repeated snapshots count once, including zero views."""
    kn = Knowledge(ws)
    scope = kn.scope(project)
    profile = {k: scope.get(k) for k in ("user", "brand", "client")}
    posts = [p for p in latest(ws).values() if p["profile"] == profile]
    applicable = {r["id"] for r in kn.retrieve(scope, limit=None)}
    comparisons, looks = [], []
    for platform in ("youtube", "instagram"):
        group = [p for p in posts if p["platform"] == platform]
        for look in sorted({p["look"] for p in group if p.get("look")}):
            views = [p["metrics"]["views"] for p in group if p.get("look") == look]
            looks.append(dict(platform=platform, look=look, posts=len(views), median_views=median(views)))
        for rid in sorted({r for p in group for r in p["rules"]} & applicable):
            used = [p["metrics"]["views"] for p in group if rid in p["rules"]]
            others = [p["metrics"]["views"] for p in group if rid not in p["rules"]]
            comparisons.append(dict(platform=platform, rule=rid, posts=len(used), median_views=median(used),
                                    other_posts=len(others), other_median=median(others) if others else None))
    return dict(posts=[p for p in posts if p["project"] == project], comparisons=comparisons, looks=looks,
                basis="Latest cumulative counts per post. Age, audience and distribution may differ. No causal claim.")
