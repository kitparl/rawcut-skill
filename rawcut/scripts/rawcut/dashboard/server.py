"""Loopback-only HTTP API. Media is addressed by IDs from a server-owned snapshot."""

import json
import mimetypes
import os
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

from ..errors import StudioError
from ..jsonio import dumps, read_json, read_jsonl
from ..paths import SKILL_DIR
from . import actions, index, media
from .common import DIST, check, lock, safe
from .editor import Editor

READ = {
    "qc",
    "diff",
    "fileText",
    "rights",
    "rules",
    "analytics",
    "history",
    "sounds",
    "briefRead",
    "doctor",
    "workspace",
    "folder",
    "reveal",
}
HEAVY = {"analyze", "search", "fetch", "record", "doctor"}
LOCAL = threading.local()


def message(err):
    if isinstance(err, StudioError):
        return err.message
    if type(err) is ValueError:
        return str(err)[:200]
    if isinstance(err, OSError):
        return err.strerror or "File unavailable"
    return "Operation failed · " + type(err).__name__


class Studio(ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = True

    def __init__(self, ws, port):
        self.ws = ws
        self.root = "/" + secrets.token_urlsafe(24) + "/"
        self.pool = ThreadPoolExecutor(2, "studio")
        self.guard = threading.Lock()
        self.scanner = threading.Lock()
        self.ready = threading.Event()
        self.stopping = threading.Event()
        self.dirty = threading.Event()
        self.jobs, self.pending, self.sheets = [], {}, {}
        self.editor = Editor(self)
        self.data, self.files, self.payload, self.error = {}, {}, None, None
        self.active = time.time()
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except OSError:
            if not port:
                raise
            super().__init__(("127.0.0.1", 0), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while not self.stopping.is_set():
            self.dirty.clear()
            if time.time() - self.active < 45:
                self.scan()
            self.dirty.wait(5)

    def scan(self):
        with self.scanner:
            try:
                data = index.snapshot(self.ws)
                payload = json.dumps(data, ensure_ascii=False, default=str, allow_nan=False).encode()
                if payload != self.payload:
                    self.files = {x["id"]: x for x in data["files"] if not x.get("missing")}
                    self.data, self.payload = data, payload
                self.error = None
            except Exception as err:  # noqa: BLE001 - keep the monitor alive after removable drive failures
                self.error = message(err)
            self.ready.set()

    def file(self, key):
        check(key in self.files, "File unavailable. Refresh and retry.")
        f = self.files[key]
        path = safe(self.ws, self.ws.root / f["path"])
        check(index.fingerprint(f["path"], path.stat()) == key, "File changed. Refresh and retry.")
        return f

    def log(self, line):
        LOCAL.job["log"] = (LOCAL.job.get("log", []) + [str(line)])[-12:]

    def submit(self, name, project, fn, key=None):
        with self.guard:
            if key and key in self.pending:
                return self.pending[key]
            job = {"name": name, "project": project, "start": time.time(), "status": "queued"}
            self.jobs.append(job)
            self.jobs = self.jobs[-80:]

            def work():
                job.update(status="running", start=time.time())
                LOCAL.job = job
                try:
                    answer = fn()
                    job.update(status="complete")
                    return answer
                except Exception as err:
                    job.update(status="failed", error=message(err))
                    raise
                finally:
                    job.update(end=time.time())
                    if key:
                        with self.guard:
                            self.pending.pop(key, None)

            future = self.pool.submit(work)
            if key:
                self.pending[key] = future
            return future

    def activity(self):
        ws = self.ws
        cli = read_json(safe(ws, ws.studio / "cli-job.json"), {})
        jobs = read_jsonl(safe(ws, ws.studio / "cli-jobs.jsonl"))[-20:]
        if cli.get("status") == "running":
            try:
                os.kill(cli["pid"], 0)
            except ProcessLookupError:
                cli.update(status="interrupted")
            jobs.append(cli)
        return sorted(jobs + self.jobs, key=lambda x: -x["start"])

    def server_close(self):
        self.stopping.set()
        self.dirty.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
        super().server_close()


def create_server(ws, port=0):
    return Studio(ws, port or 0)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        super().end_headers()

    def reply(self, data=None, status=200, mime="application/json"):
        body = data if isinstance(data, bytes) else dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def stream(self, path, download=False, cache=False):
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size - 1
            req = self.headers.get("Range")
            if req:
                match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", req)
                if match and match[1]:
                    start = int(match[1])
                    end = min(end, int(match[2])) if match[2] else end
                elif match and match[2]:
                    start = max(0, size - int(match[2]))
                else:
                    start = size
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if req else 200)
            self.send_header("Accept-Ranges", "bytes")
            if req:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            if download:
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(path.name))
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Cache-Control", "private, max-age=3600" if cache else "no-cache")
            left = end - start + 1
            self.send_header("Content-Length", str(left))
            self.end_headers()
            if self.command == "HEAD":
                return
            stream.seek(start)
            while left and (chunk := stream.read(min(left, 262144))):
                self.wfile.write(chunk)
                left -= len(chunk)

    def dispatch(self):
        s = self.server
        org = self.headers.get("Origin")
        if (
            self.headers.get("Host") != s.origin[7:]
            or not self.path.startswith(s.root)
            or org
            and org != s.origin
            or self.command == "POST"
            and org != s.origin
        ):
            return self.reply({"error": "Forbidden"}, 403)
        parts = urlsplit(self.path[len(s.root) :])
        route = parts.path
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        s.active = time.time()
        if self.command == "POST":
            if route == "stop":
                check(
                    not any(j["name"] == "Import & ingest" and not j.get("end") for j in s.jobs),
                    "An upload is active",
                )
                with s.editor.guard, lock(s.ws, wait=False):
                    check(not s.editor.project, "An editor job is active")
                    s.stopping.set()
                    self.reply(b"Rawcut Studio")
                    threading.Thread(target=s.shutdown, daemon=True).start()
                return
            size = int(self.headers.get("Content-Length", "0"))
            check("Transfer-Encoding" not in self.headers)
            if route == "upload":
                check(s.ws.root.is_dir() and 0 < size <= 2**43)

                def import_media():
                    result = media.upload(s.ws, q["project"], q["bucket"], q["name"], self.rfile, size)
                    s.dirty.set()
                    shared = q["bucket"] not in ("Footage", "References", "Assets")
                    with lock(s.ws):
                        actions.audit(s.ws, s.ws.studio / "projects")
                        for name in s.ws.list_projects() if shared else [q["project"]]:
                            for path in (*media.destinations(s.ws, name).values(), s.ws.out_dir(name)):
                                safe(s.ws, path)
                        media.refresh(s.ws, q["project"], shared)
                    s.dirty.set()
                    return result

                self.connection.settimeout(120)
                return self.reply(s.submit("Import & ingest", q["project"], import_media).result())
            check(0 < size <= 12000000 and self.headers.get_content_type() == "application/json")
            raw = self.rfile.read(size)
            check(len(raw) == size)
            b = json.loads(raw)
            json.dumps(b, allow_nan=False, ensure_ascii=False).encode()
            check(isinstance(b, dict))
            if route == "editor":
                return self.reply(s.editor.request(b))

            def call():
                with nullcontext() if route in READ else lock(s.ws, wait=route in HEAVY):
                    data = actions.run(s, route, b)
                if route == "comment":
                    # Publish read-your-writes for sequential comment actions without rescanning media.
                    from .feedback import comments

                    with s.scanner:
                        s.data = dict(s.data, comments=comments(s.ws))
                        s.payload = json.dumps(
                            s.data, ensure_ascii=False, default=str, allow_nan=False
                        ).encode()
                elif route == "create":
                    s.scan()
                elif route not in READ:
                    s.dirty.set()
                return data

            return self.reply(s.submit(route, b.get("project"), call).result() if route in HEAVY else call())
        if route == "health":
            return self.reply(b"Rawcut Studio")
        if route in ("", "style.css", "app.js"):
            return self.stream(DIST / (route or "index.html"))
        if route == "inter.ttf":
            return self.stream(SKILL_DIR / "assets/fonts/Inter/Inter[opsz,wght].ttf", cache=True)
        if route == "jobs":
            return self.reply(s.activity())
        if route == "state":
            if not s.ready.wait(1):
                return self.reply({"loading": True}, 202)
            if s.error:
                return self.reply({"error": s.error}, 503)
            etag = str(hash(s.payload))
            if q.get("v") == etag:
                return self.reply(None)
            return self.reply(b'{"v":"' + etag.encode() + b'","data":' + s.payload + b"}")
        if route == "sheet":
            return self.stream(safe(s.ws, s.sheets[q["id"]]))
        if route == "frame":
            c = next(c for c in s.data["comments"] if c["id"] == q["id"])
            path = s.ws.root / c["annotation"]
            check(
                path.parent == s.ws.project_state_dir(c["project"]) / "annotations" and path.suffix == ".png"
            )
            return self.stream(safe(s.ws, path))
        if route in ("file", "thumb", "strip", "wave", "proxy"):
            f = s.file(q["id"])
            if route == "file":
                return self.stream(s.ws.root / f["path"], "download" in q or f["kind"] not in index.MEDIA)
            check(f["kind"] in ("audio", "video", "image"))
            path = s.submit(
                route,
                f["project"],
                lambda: media.derivative(s.ws, f, route, s.data["settings"]),
                (route, f["id"]),
            ).result()
            return self.stream(path, cache=True)
        self.reply({"error": "Not found"}, 404)

    def do_GET(self):
        try:
            self.dispatch()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as err:  # noqa: BLE001 - never expose traceback or subprocess output over HTTP
            self.reply({"error": message(err)}, 400)

    do_HEAD = do_POST = do_GET
