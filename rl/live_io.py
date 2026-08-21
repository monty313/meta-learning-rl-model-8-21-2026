"""Live HUD I/O. Push ticks to the server process; file write is backup only."""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "goal"
LIVE_SRC = Path(__file__).resolve().parent / "live_intraday.html"
LIVE_HTML = RUNS / "live.html"
HUD_HTML = RUNS / "hud.html"
LIVE_JSON = RUNS / "live.json"
LIVE_URL = "http://127.0.0.1:8766/live.json"
_TICK = 0


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if k != "closed_trades"}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, int) and not isinstance(obj, bool):
        return int(obj)
    if isinstance(obj, float):
        return float(obj)
    item = getattr(obj, "item", None)
    if callable(item):
        try:
            return _jsonable(item())
        except (TypeError, ValueError):
            pass
    return str(obj)


def _copy_page() -> None:
    """Keep a JS HUD copy on disk. Do not overwrite it on every train tick."""
    RUNS.mkdir(parents=True, exist_ok=True)
    if not LIVE_SRC.exists():
        return
    text = LIVE_SRC.read_text(encoding="utf-8")
    LIVE_HTML.write_text(text, encoding="utf-8")
    HUD_HTML.write_text(text, encoding="utf-8")


def ensure_live_files() -> None:
    _copy_page()
    if not LIVE_JSON.exists():
        LIVE_JSON.write_text("{}", encoding="utf-8")


def install_live_page() -> None:
    ensure_live_files()


def _push_http_sync(text: str) -> None:
    try:
        req = urllib.request.Request(
            LIVE_URL,
            data=text.encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=0.05)
    except (urllib.error.URLError, TimeoutError, OSError):
        pass


def _push_http(text: str) -> None:
    threading.Thread(target=_push_http_sync, args=(text,), daemon=True).start()


def _write_json_file(text: str) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    tmp = RUNS / f".live.{os.getpid()}.json"
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(LIVE_JSON)
    except OSError:
        try:
            LIVE_JSON.write_text(text, encoding="utf-8")
        except OSError:
            pass
    try:
        if tmp.exists():
            tmp.unlink()
    except OSError:
        pass


def write_live(
    info: dict,
    epoch: int = 0,
    extra: dict | None = None,
    persist: bool = True,
) -> None:
    global _TICK
    payload = _jsonable(info)
    if not isinstance(payload, dict):
        payload = {"value": payload}
    payload["epoch"] = int(epoch)
    if extra:
        extra_j = _jsonable(extra)
        if isinstance(extra_j, dict):
            payload.update(extra_j)
    _TICK += 1
    payload["ts"] = time.time()
    payload["hud_tick"] = _TICK
    text = json.dumps(payload)
    _push_http(text)
    if persist:
        _write_json_file(text)


def open_live_browser() -> None:
    ensure_live_files()
    print("=" * 64)
    print("LIVE PAGE")
    print("  http://127.0.0.1:8766/live.html")
    print("  (hard refresh if the old snapshot is cached)")
    print("=" * 64)
    try:
        import webbrowser

        webbrowser.open("http://127.0.0.1:8766/live.html")
    except Exception as exc:
        print(f"could not open a browser: {exc}")
