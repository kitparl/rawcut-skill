"""Loopback-only review of one registered render. No general file serving or approval endpoints."""
from __future__ import annotations

import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .errors import E_STATE, E_VALIDATION, StudioError
from .dashboard.feedback import comments
from .dashboard.common import lock as workspace_lock
from .learn import Knowledge
from .probe import probe
from .state import Versions


def create_server(ws, project, version="latest", render=None, port=0):
    vs = Versions(ws, project)
    v = vs.resolve(version)
    renders = [r for r in vs.get(v)["renders"] if not render or render == r["path"]]
    if not renders:
        raise StudioError(E_STATE, "no matching render", "render this version first")
    path = ws.safe_path(renders[-1]["path"], must_exist=True)
    if not path.is_relative_to(ws.out_dir(project, "Drafts")) or path.suffix != ".mp4":
        raise StudioError(E_VALIDATION, "only registered draft MP4s can be reviewed")
    duration = probe(path)["duration"]
    if not duration or duration <= 0 or not 0 <= port <= 65535:
        raise StudioError(E_VALIDATION, "invalid video duration or port")
    rel = ws.rel(path)
    root = f"/{secrets.token_urlsafe(24)}/"
    lock = threading.Lock()
    html = Path(__file__).with_name("review.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep session URLs private

        def route(self):
            if self.headers.get("Host") != host or not self.path.startswith(root):
                self.send_error(404)
                return None
            return self.path[len(root):]

        def reply(self, data, mime="application/json", status=200):
            payload = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def do_GET(self):
            route = self.route()
            if route is None:
                return
            if route == "":
                return self.reply(html, "text/html; charset=utf-8")
            if route == "video":
                return self.video()
            if route == "comments":
                with lock:
                    notes = [{k:x.get(k) for k in ("id","at","project","version","type","text","seconds",
                                                        "render","proposal_id","scored")} for x in comments(ws) if x["status"] != "deleted" and x.get("seconds") is not None
                             if (x.get("project"), x.get("version"), x.get("render"), x.get("type"))
                             == (project, v, rel, "comment")]
                return self.reply(dict(project=project, version=v, video=path.name, duration=duration, comments=notes))
            self.send_error(404)

        do_HEAD = do_GET

        def video(self):
            size = path.stat().st_size
            start, end = 0, size - 1
            requested = self.headers.get("Range")
            if requested:
                m = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", requested)
                if m and m[1]:
                    start = int(m[1])
                    end = min(end, int(m[2])) if m[2] else end
                elif m and m[2]:
                    start = max(0, size - int(m[2]))
                else:
                    start = size
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            remaining = end - start + 1
            self.send_header("Content-Length", str(remaining))
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with path.open("rb") as stream:
                    stream.seek(start)
                    while remaining and (chunk := stream.read(min(remaining, 262144))):
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser sought elsewhere

        def do_POST(self):
            route = self.route()
            if route is None:
                return
            if (route != "comments" or self.headers.get("Origin") != "http://" + host
                    or self.headers.get_content_type() != "application/json"):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    raise ValueError
                obj = json.loads(self.rfile.read(size))
                text, seconds = obj["text"].strip(), obj["seconds"]
                if not 0 < len(text) <= 2000 or type(seconds) not in (int, float) or not 0 <= seconds <= duration:
                    raise ValueError
                text.encode("utf8")
            except (ValueError, KeyError, AttributeError, TypeError, OverflowError, RecursionError):
                return self.reply({"error": "Invalid comment or time"}, status=400)
            with lock, workspace_lock(ws):
                rec = Knowledge(ws).feedback(project, v, text, "comment", seconds=round(seconds, 3), render=rel)
            self.reply(rec, status=201)

    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as exc:
        raise StudioError(E_STATE, f"cannot start local review server: {exc}") from None
    host = f"127.0.0.1:{server.server_port}"
    return server, "http://" + host + root


def serve(ws, project, version, render, port):
    server, url = create_server(ws, project, version, render, port)
    with server:
        print(f"Review in a browser at {url}\nPress Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
