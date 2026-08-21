"""Serve the live page and accept reward slider updates."""

from __future__ import annotations

import json
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from rl.live_io import HUD_HTML, LIVE_HTML, LIVE_SRC, RUNS, SNAPSHOT_MARK, ensure_live_files, open_live_browser
from rl.rewards import REWARDS_PATH, ensure_file, load_rewards, save_rewards

PORT = 8766
_started = False

_HOT = {
    "/live.json": ("application/json", b"{}"),
    "/rewards.json": ("application/json", b"{}"),
    "/losses.json": ("application/json", b"{}"),
    "/learn.csv": ("text/csv; charset=utf-8", b""),
    "/ladder.csv": ("text/csv; charset=utf-8", b""),
    "/eod.csv": ("text/csv; charset=utf-8", b""),
}


def _read_hot(name: str, missing: bytes) -> bytes:
    path = RUNS / name
    for _ in range(4):
        try:
            if path.exists():
                return path.read_bytes()
            return missing
        except OSError:
            time.sleep(0.02)
    return missing


def _file_bytes(path) -> bytes | None:
    try:
        if path.exists():
            return path.read_bytes()
    except OSError:
        return None
    return None


def _live_html_bytes() -> bytes:
    snap = _file_bytes(LIVE_HTML)
    if snap and SNAPSHOT_MARK.encode("ascii") in snap:
        return snap
    for path in (LIVE_SRC, HUD_HTML, LIVE_HTML):
        data = _file_bytes(path)
        if data:
            return data
    return (
        b"<html><body style='background:#111;color:#3cff8a;font-family:sans-serif'>"
        b"<h1>LIVE PAGE</h1><p>Start training: python run_goal.py --learn --resume</p>"
        b"<p>Then open runs/goal/live.html</p></body></html>"
    )


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(RUNS), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _send(self, code: int, content_type: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/live.html"):
            self._send(200, "text/html; charset=utf-8", _live_html_bytes())
            return
        if path == "/hud.html":
            data = _file_bytes(HUD_HTML) or _file_bytes(LIVE_SRC) or _live_html_bytes()
            self._send(200, "text/html; charset=utf-8", data)
            return
        if path == "/rewards.json":
            ensure_file()
            body = json.dumps(load_rewards()).encode("utf-8")
            self._send(200, "application/json", body)
            return
        spec = _HOT.get(path)
        if spec is not None:
            ctype, missing = spec
            self._send(200, ctype, _read_hot(path.lstrip("/"), missing))
            return
        super().do_GET()

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/rewards.json":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            saved = save_rewards(data, REWARDS_PATH)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.send_error(400, "bad rewards")
            return
        body = json.dumps(saved).encode("utf-8")
        self._send(200, "application/json", body)

    def log_message(self, fmt: str, *args) -> None:
        return


def serve_forever() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    ensure_file()
    ensure_live_files()
    class LiveServer(ThreadingHTTPServer):
        allow_reuse_address = True

    httpd = LiveServer(("127.0.0.1", PORT), Handler)
    print(f"live training  http://127.0.0.1:{PORT}/live.html")
    print(f"or open file  {LIVE_HTML.resolve()}")
    httpd.serve_forever()


def start_in_background() -> None:
    """Open the live page even if someone forgot `python serve_goal.py`."""
    global _started
    if _started:
        return
    _started = True
    thread = threading.Thread(target=_serve_or_already_up, daemon=True)
    thread.start()


def _serve_or_already_up() -> None:
    try:
        serve_forever()
    except OSError:
        print(f"live already at http://127.0.0.1:{PORT}/live.html")


def main() -> None:
    try:
        open_live_browser()
        serve_forever()
    except OSError:
        print(f"port {PORT} is busy. open http://127.0.0.1:{PORT}/live.html")
        print(f"or open file  {LIVE_HTML.resolve()}")
        open_live_browser()


if __name__ == "__main__":
    main()
