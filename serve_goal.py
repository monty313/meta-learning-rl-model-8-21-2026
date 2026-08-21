"""Serve the live page and accept HUD / reward updates."""

from __future__ import annotations

import json
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from rl.live_io import LIVE_HTML, LIVE_SRC, RUNS, ensure_live_files, open_live_browser
from rl.rewards import REWARDS_PATH, ensure_file, load_rewards, save_rewards

PORT = 8766
_started = False
_HUD_LOCK = threading.Lock()
_HUD_BODY = b"{}"


def set_hud(body: bytes) -> None:
    global _HUD_BODY
    with _HUD_LOCK:
        _HUD_BODY = body


def get_hud() -> bytes:
    with _HUD_LOCK:
        if _HUD_BODY and _HUD_BODY != b"{}":
            return _HUD_BODY
    path = RUNS / "live.json"
    try:
        if path.exists():
            return path.read_bytes()
    except OSError:
        pass
    return b"{}"


def _file_bytes(path) -> bytes | None:
    try:
        if path.exists():
            return path.read_bytes()
    except OSError:
        return None
    return None


def _live_html_bytes() -> bytes:
    """Always the JS HUD from source. Never a frozen snapshot file."""
    for path in (LIVE_SRC, LIVE_HTML):
        data = _file_bytes(path)
        if data and b"data-live-snapshot" not in data:
            return data
    return (
        b"<html><body style='background:#111;color:#3cff8a;font-family:sans-serif'>"
        b"<h1>LIVE</h1><p>Start: python run_goal.py --learn --resume</p></body></html>"
    )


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


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(RUNS), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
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
            self._send(200, "text/html; charset=utf-8", _live_html_bytes())
            return
        if path == "/live.json":
            self._send(200, "application/json", get_hud())
            return
        if path == "/rewards.json":
            ensure_file()
            body = json.dumps(load_rewards()).encode("utf-8")
            self._send(200, "application/json", body)
            return
        hot = {
            "/losses.json": ("application/json", b"{}"),
            "/learn.csv": ("text/csv; charset=utf-8", b""),
            "/ladder.csv": ("text/csv; charset=utf-8", b""),
            "/eod.csv": ("text/csv; charset=utf-8", b""),
        }
        spec = hot.get(path)
        if spec is not None:
            ctype, missing = spec
            self._send(200, ctype, _read_hot(path.lstrip("/"), missing))
            return
        super().do_GET()

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if path == "/live.json":
            try:
                json.loads(raw.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.send_error(400, "bad live")
                return
            set_hud(raw)
            self._send(200, "application/json", raw)
            return
        if path != "/rewards.json":
            self.send_error(404)
            return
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
    existing = _file_bytes(RUNS / "live.json")
    if existing and existing != b"{}":
        set_hud(existing)

    class LiveServer(ThreadingHTTPServer):
        allow_reuse_address = True

    httpd = LiveServer(("127.0.0.1", PORT), Handler)
    print(f"live training  http://127.0.0.1:{PORT}/live.html")
    httpd.serve_forever()


def start_in_background() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_serve_or_already_up, daemon=True).start()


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
        open_live_browser()


if __name__ == "__main__":
    main()
