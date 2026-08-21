"""Live HUD files. Atomic writes so Windows can serve while training updates."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "goal"
LIVE_SRC = Path(__file__).resolve().parent / "live_intraday.html"
LIVE_HTML = RUNS / "live.html"
HUD_HTML = RUNS / "hud.html"
LIVE_JSON = RUNS / "live.json"
SNAPSHOT_MARK = "data-live-snapshot"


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


def _esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def render_live_html(payload: dict) -> str:
    """Self-contained HUD. Opens as a file and refreshes itself. No fetch needed."""
    day = payload.get("day", "waiting")
    mode = payload.get("mode") or payload.get("result") or "idle"
    epoch = payload.get("epoch", 0)
    day_i = int(_num(payload.get("day_i"), 0))
    n_days = int(_num(payload.get("n_days"), 0))
    place = f"day {day_i + 1}/{n_days}" if n_days else f"epoch {epoch}"
    pct = _num(payload.get("marked_pct", payload.get("goal_pct")))
    goal_frac = _num(payload.get("goal_frac"))
    risk_frac = _num(payload.get("risk_frac"))
    goal_line = _num(payload.get("goal_line_pct"), 2.5)
    risk_line = _num(payload.get("risk_line_pct"), 8.0)
    n_pos = int(_num(payload.get("n_pos"), 0))
    bar = int(_num(payload.get("bar"), 0))
    bars = int(_num(payload.get("bars"), 0))
    equity = _num(payload.get("equity"))
    tw = int(_num(payload.get("trade_wins"), 0))
    tn = int(_num(payload.get("trade_n"), 0))
    dw = int(_num(payload.get("day_wins"), 0))
    dn = int(_num(payload.get("day_n"), 0))
    trades = payload.get("trades") or []
    if isinstance(trades, list) and trades:
        trade_txt = "   ·   ".join(
            f"{_esc(t.get('side', '')).upper()} {_esc(t.get('symbol'))} set{_esc(t.get('set'))}  {_esc(t.get('lots'))}"
            for t in trades
            if isinstance(t, dict)
        )
    else:
        trade_txt = "no open trades"
    wr = f"{(100.0 * tw / tn):.0f}%  ({tw}/{tn})" if tn else "no closed trades yet"
    dr = f"{(100.0 * dw / dn):.0f}%  ({dw}/{dn})" if dn else "no finished days yet"
    gbar = max(0.0, min(100.0, 100.0 * goal_frac))
    rbar = max(0.0, min(100.0, 100.0 * risk_frac))
    color = "#3cff8a" if pct >= 0 else "#ff5c5c"
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    path = str(LIVE_HTML.resolve())
    return f"""<!DOCTYPE html>
<html lang="en" {SNAPSHOT_MARK}="1">
<head>
  <meta charset="utf-8"/>
  <meta http-equiv="refresh" content="1"/>
  <meta http-equiv="Cache-Control" content="no-store"/>
  <title>LIVE { _esc(day) } {_esc(f'{pct:+.2f}%')}</title>
  <style>
    body {{ background:#070707; color:#f2f2f2; font-family: Segoe UI, Arial, sans-serif;
           max-width: 980px; margin: 16px auto; font-size: 22px; }}
    .live {{ color:#3cff8a; font-weight: 800; font-size: 28px; letter-spacing: 2px; }}
    h1 {{ font-size: 42px; margin: 8px 0 4px; }}
    .sub {{ color:#9ad; }}
    .grid {{ display:grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin: 18px 0; }}
    .card {{ background:#161616; border:1px solid #333; border-radius: 12px; padding: 14px 16px; }}
    .label {{ color:#aaa; font-size: 16px; }}
    .val {{ font-size: 36px; font-weight: 800; margin-top: 4px; }}
    .barwrap {{ background:#222; border-radius: 10px; height: 18px; overflow: hidden; margin-top: 8px; }}
    .bar {{ height: 100%; background:#3cff8a; }}
    .bar.risk {{ background:#ff5c5c; }}
    .trades {{ font-size: 20px; color:#ddd; min-height: 2em; }}
    .path {{ color:#888; font-size: 15px; word-break: break-all; }}
  </style>
</head>
<body>
  <div class="live">LIVE TRAINING</div>
  <h1>Day {_esc(day)}</h1>
  <p class="sub">{_esc(place)}  ·  epoch {_esc(epoch)}  ·  {_esc(mode)}  ·  updated {stamp}</p>
  <div class="grid">
    <div class="card"><div class="label">This day P&amp;L</div>
      <div class="val" style="color:{color}">{pct:+.2f}%</div></div>
    <div class="card"><div class="label">Of the +{goal_line:.1f}% goal</div>
      <div class="val">{gbar:.0f}%</div>
      <div class="barwrap"><div class="bar" style="width:{gbar:.0f}%"></div></div></div>
    <div class="card"><div class="label">Of the -{risk_line:.1f}% wall</div>
      <div class="val" style="color:#ff5c5c">{rbar:.0f}%</div>
      <div class="barwrap"><div class="bar risk" style="width:{rbar:.0f}%"></div></div></div>
    <div class="card"><div class="label">Open trades</div><div class="val">{n_pos}</div></div>
    <div class="card"><div class="label">Bar in the day</div><div class="val">{bar} / {bars}</div></div>
    <div class="card"><div class="label">Account now</div><div class="val">${equity:,.0f}</div></div>
    <div class="card"><div class="label">Won trades</div><div class="val">{_esc(wr)}</div></div>
    <div class="card"><div class="label">Won days</div><div class="val">{_esc(dr)}</div></div>
    <div class="card"><div class="label">Mode</div><div class="val">{_esc(mode)}</div></div>
  </div>
  <div class="card trades">{trade_txt}</div>
  <p class="path">This file refreshes every second even if you open it from disk:<br/>{_esc(path)}<br/>
  Sliders (needs the server): <a href="hud.html" style="color:#6aa0ff">hud.html</a></p>
  <script>setTimeout(function(){{ location.reload(); }}, 1000);</script>
</body>
</html>
"""


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            path.write_text(text, encoding="utf-8")
        except OSError:
            pass


def ensure_live_files() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    if LIVE_SRC.exists():
        HUD_HTML.write_text(LIVE_SRC.read_text(encoding="utf-8"), encoding="utf-8")
    if not LIVE_JSON.exists():
        LIVE_JSON.write_text("{}", encoding="utf-8")
    if not LIVE_HTML.exists():
        write_live(
            {
                "day": "waiting",
                "marked_pct": 0.0,
                "goal_pct": 0.0,
                "goal_frac": 0.0,
                "risk_frac": 0.0,
                "n_pos": 0,
                "bar": 0,
                "bars": 0,
                "equity": 0.0,
                "trades": [],
            },
            0,
            extra={"mode": "idle", "result": "waiting"},
        )


def install_live_page() -> None:
    ensure_live_files()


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
    _atomic_write(LIVE_JSON, json.dumps(payload))
    _atomic_write(LIVE_HTML, render_live_html(payload))


def open_live_browser() -> None:
    """Open the snapshot file. Works even when :8766 is down."""
    ensure_live_files()
    path = LIVE_HTML.resolve()
    print("=" * 64)
    print("LIVE PAGE  (open this if the URL is blank)")
    print(f"  {path}")
    print("  http://127.0.0.1:8766/live.html")
    print("=" * 64)
    try:
        import webbrowser

        webbrowser.open(path.as_uri())
        webbrowser.open("http://127.0.0.1:8766/live.html")
    except Exception as exc:
        print(f"could not open a browser: {exc}")
