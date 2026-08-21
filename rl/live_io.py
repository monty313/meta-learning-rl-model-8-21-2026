"""Live HUD files. Atomic writes so Windows can serve while training updates."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "goal"
LIVE_SRC = Path(__file__).resolve().parent / "live_intraday.html"
LIVE_HTML = RUNS / "live.html"
LIVE_JSON = RUNS / "live.json"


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


def install_live_page() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    if LIVE_SRC.exists():
        LIVE_HTML.write_text(LIVE_SRC.read_text(encoding="utf-8"), encoding="utf-8")
    if not LIVE_JSON.exists():
        LIVE_JSON.write_text("{}", encoding="utf-8")


def write_live(info: dict, epoch: int = 0, extra: dict | None = None) -> None:
    payload = _jsonable(info)
    if not isinstance(payload, dict):
        payload = {"value": payload}
    payload["epoch"] = int(epoch)
    if extra:
        extra_j = _jsonable(extra)
        if isinstance(extra_j, dict):
            payload.update(extra_j)
    RUNS.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload)
    tmp = LIVE_JSON.with_suffix(".json.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(LIVE_JSON)
    except OSError:
        try:
            LIVE_JSON.write_text(text, encoding="utf-8")
        except OSError:
            pass
