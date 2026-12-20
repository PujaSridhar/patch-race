"""Local web view of a race: live lanes over Server-Sent Events. Standard library only."""
from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import workspace
from .cli import config_from, make_client
from .llm import LLMError
from .race import Race

STATIC = os.path.join(os.path.dirname(__file__), "static")


class Hub:
    """Holds the events of the current race and wakes up every open event stream."""

    def __init__(self):
        self.cond = threading.Condition()
        self.events: list[dict] = []
        self.run_id = 0
        self.running = False
        self.race: Race | None = None
        self.applied = False

    def reset(self):
        with self.cond:
            self.run_id += 1
            self.events = []
            self.applied = False
            self.cond.notify_all()

    def push(self, ev: dict):
        with self.cond:
            ev["run"] = self.run_id
            self.events.append(ev)
            self.cond.notify_all()


def serve(args) -> int:
    hub = Hub()
    repo = os.path.abspath(args.repo)
    try:
        client = make_client(args)
    except LLMError as e:
        print(e)
        return 2

    def start_race():
        if hub.running:
            return False
        old = hub.race
        if old is not None and getattr(old, "winner_copy", None):
            workspace.remove_copy(old.winner_copy)
        hub.reset()
        cfg = config_from(args)
        cfg.keep_winner = True
        hub.race = Race(cfg, client, hub.push)
        hub.running = True

        def worker():
            try:
                hub.race.run()
            except Exception as e:  # surface setup errors in the page
                hub.push({"type": "fatal", "message": f"{type(e).__name__}: {e}"})
            finally:
                hub.running = False
                hub.push({"type": "idle"})

        threading.Thread(target=worker, daemon=True).start()
        return True

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                with open(os.path.join(STATIC, "index.html"), "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/info":
                self._json(200, {
                    "repo": repo, "name": os.path.basename(repo), "command": args.test_command,
                    "lanes": config_from(args).lanes, "models": args.models, "rounds": args.rounds,
                    "provider": getattr(client, "label", ""), "mock": bool(args.mock),
                    "running": hub.running,
                })
            elif self.path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                seen_run, idx = hub.run_id, 0
                try:
                    while True:
                        with hub.cond:
                            if hub.run_id == seen_run and idx >= len(hub.events):
                                hub.cond.wait(timeout=15)
                            if hub.run_id != seen_run:
                                seen_run, idx = hub.run_id, 0
                            batch = hub.events[idx:]
                            idx += len(batch)
                        if not batch:
                            self.wfile.write(b": keep-alive\n\n")
                        for ev in batch:
                            self.wfile.write(b"data: " + json.dumps(ev, ensure_ascii=False).encode() + b"\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if self.path == "/api/race":
                ok = start_race()
                self._json(200 if ok else 409, {"started": ok})
            elif self.path == "/api/apply":
                race = hub.race
                if not race or not race.winner or not getattr(race, "winner_copy", None):
                    self._json(409, {"error": "no winning fix to apply"})
                    return
                if hub.applied:
                    self._json(200, {"applied": race.winner["files"]})
                    return
                workspace.copy_back(race.winner_copy, repo, race.winner["files"])
                hub.applied = True
                hub.push({"type": "applied", "files": race.winner["files"]})
                self._json(200, {"applied": race.winner["files"]})
            else:
                self._json(404, {"error": "not found"})

    class QuietServer(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            # A browser closing a tab or reloading drops its connections; that's normal, not an error.
            if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
                return
            super().handle_error(request, client_address)

    server, port = None, args.port
    for port in range(args.port, args.port + 20):   # another race view may already use the port
        try:
            server = QuietServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        print(f"Ports {args.port}-{args.port + 19} are all in use. Stop an old `patchrace serve` (Ctrl+C) "
              "or pass --port.")
        return 2
    if port != args.port:
        print(f"Port {args.port} is busy (probably another race view is still running), using {port}.")
    url = f"http://127.0.0.1:{port}/"
    print(f"Patch Race is running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
