"""One detached local Studio process per workspace. Never signal a stored PID."""

import http.client
import re
import subprocess
import time
import webbrowser
from urllib.parse import quote

from ..errors import E_STATE, StudioError
from ..jsonio import read_json, write_json
from ..paths import SKILL_DIR, Workspace
from .common import lock, safe


def ping(state, stop=False):
    if not state or not re.fullmatch(r"/[a-zA-Z0-9_-]{32}/", state.get("root", "")):
        return False
    if type(state.get("port")) is not int or not 0 < state["port"] <= 65535:
        return False
    c = http.client.HTTPConnection("127.0.0.1", state["port"], timeout=1)
    try:
        c.request(
            "POST" if stop else "GET",
            state["root"] + ("stop" if stop else "health"),
            headers={"Origin": f"http://127.0.0.1:{state['port']}"},
        )
        return c.getresponse().read(32) == b"Rawcut Studio"
    except (OSError, http.client.HTTPException):
        return False
    finally:
        c.close()


def launch(args):
    ws = Workspace.resolve(args.workspace)
    try:
        statefile = safe(ws, ws.studio / "dashboard.json")
        if args.host:
            from .server import create_server

            with lock(ws, "server", wait=False), create_server(ws, args.port) as server:
                write_json(statefile, {"port": server.server_port, "root": server.root})
                try:
                    server.serve_forever(poll_interval=0.15)
                finally:
                    statefile.unlink(missing_ok=True)
            return
        project = ws.resolve_project(args.project) if args.project else ""
        with lock(ws, "launch"):
            state = read_json(statefile)
            live = ping(state)
            if args.stop:
                if live:
                    check_stop = ping(state, True)
                    for _ in range(100):
                        if not statefile.exists():
                            break
                        time.sleep(0.05)
                    if not check_stop or statefile.exists():
                        raise StudioError(E_STATE, "Studio is busy or still shutting down")
                print("Rawcut Studio stopped" if live else "Rawcut Studio is not running")
                return
            if not live:
                if args.status:
                    print("Rawcut Studio is not running")
                    return
                settings = read_json(safe(ws, ws.studio / "config/dashboard.json"), {})
                port = args.port if args.port is not None else settings.get("port", 8787)
                if not 0 <= port <= 65535:
                    raise StudioError(E_STATE, "Invalid port")
                log = safe(ws, ws.studio / "dashboard.log")
                with log.open("ab") as f:
                    proc = subprocess.Popen(
                        [
                            str(SKILL_DIR / "bin/rawcut"),
                            "--workspace",
                            str(ws.root),
                            "dashboard",
                            "--host",
                            "--port",
                            str(port),
                        ],
                        start_new_session=True,
                        stdin=subprocess.DEVNULL,
                        stdout=f,
                        stderr=f,
                    )
                for _ in range(150):
                    time.sleep(0.08)
                    state = read_json(statefile)
                    if ping(state):
                        break
                    if proc.poll() is not None:
                        raise StudioError(E_STATE, f"Studio failed to start. See {log}")
                else:
                    raise StudioError(E_STATE, f"Studio startup timed out. See {log}")
            url = f"http://127.0.0.1:{state['port']}{state['root']}"
            if project:
                url += "#project/" + quote(project, safe="")
            print(url, flush=True)
        if not args.status and not args.no_open:
            webbrowser.open(url)
    except (ValueError, OSError) as err:
        raise StudioError(E_STATE, str(err)) from None
