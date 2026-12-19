"""Small bounded JSON transport for optional APIs. Never expose provider response bodies or tokens."""
import json
import os
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .errors import E_PERMISSION, E_PROCESS, StudioError


def secret(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise StudioError(E_PERMISSION, f"set {name} in the environment")
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_json(url, headers, body=None):
    try:
        req = Request(url, headers=headers, data=None if body is None else json.dumps(body).encode())
        if body is not None:
            req.add_header("Content-Type", "application/json")
        with build_opener(NoRedirect).open(req, timeout=120) as response:
            raw = response.read(16777217)
        if len(raw) > 16777216:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        return data
    except HTTPError as exc:
        exc.close()
        raise StudioError(E_PROCESS, f"provider returned HTTP {exc.code}", "check access and rate limits") from None
    except (OSError, ValueError, HTTPException):
        raise StudioError(E_PROCESS, "provider connection or JSON response failed") from None
