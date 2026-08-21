"""Live reward knobs. Re-read from disk whenever the file changes."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REWARDS_PATH = ROOT / "runs" / "goal" / "rewards.json"

WHEN_CHOICES = (
    "target_hit",
    "risk_hit",
    "trade_win",
    "trade_loss",
    "win_rate_up",
    "eod",
    "eod_goal",
    "double_lot_win",
    "half_risk",
    "idle_multi_block",
    "fat_close",
    "off_session_open",
    "overlap_win",
)

DEFAULTS = {
    "daily_goal_pct": 0.03,
    "daily_risk_pct": 0.025,
    "cci_bonus_level": 100.0,
    "cci_bonus_high": 140.0,
    "cci_bonus_small": 0.04,
    "cci_bonus_big": 0.08,
    "win_improve_bonus": 0.03,
    "goal_streak_bonus": 0.45,
    "breach_penalty": 1.0,
    "target_complete_bonus": 0.60,
    "win_rate_improve_bonus": 0.20,
    "double_lot_win_bonus": 0.35,
    "half_risk_bonus": 0.25,
    "stop_on_target": 0.0,
    "stop_on_risk": 0.0,
    "no_trade_penalty": 0.50,
    "idle_multi_block_chance": 0.60,
    "idle_multi_block_penalty": 0.40,
    "close_profit_point": 1.0,
    "day_pass_bonus": 1000.0,
    "day_streak_bonus": 100.0,
    "dd_best_5_bonus": 80.0,
    "dd_best_20_bonus": 200.0,
    "add_to_winner_bonus": 40.0,
    "close_5m_sma1_penalty": 8.0,
    "close_5m_sma4_penalty": 2.0,
    "close_5m15m_sma1_penalty": 80.0,
    "close_5m15m_sma4_penalty": 20.0,
    "mask_green_bonus": 80.0,
    "no_mask_open_penalty": 2.0,
    "cci_extreme_win_bonus": 8.0,
    "trade_risk_cut_penalty": 10.0,
    "off_session_open_penalty": 0.08,
    "overlap_win_bonus": 0.35,
    "fat_close_frac": 0.20,
    "fat_close_bonus": 1.50,
    "extras": [],
}

_cache: dict = dict(DEFAULTS)
_mtime: float = -1.0


def _clean_extras(raw) -> list[dict]:
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        when = str(item.get("when", "target_hit"))
        if when not in WHEN_CHOICES:
            when = "target_hit"
        try:
            amount = float(item.get("amount", 0.0))
        except (TypeError, ValueError):
            amount = 0.0
        out.append(
            {
                "id": str(item.get("id", "extra"))[:40],
                "when": when,
                "amount": amount,
            }
        )
    return out


def _merge(raw: dict, keep_extras_from_file: list | None = None) -> dict:
    merged = dict(DEFAULTS)
    merged["extras"] = []
    for key, default in DEFAULTS.items():
        if key == "extras":
            continue
        if key in raw:
            try:
                merged[key] = type(default)(raw[key])
            except (TypeError, ValueError):
                merged[key] = default
    if "extras" in raw:
        merged["extras"] = _clean_extras(raw["extras"])
    elif keep_extras_from_file is not None:
        merged["extras"] = _clean_extras(keep_extras_from_file)
    return merged


def ensure_file(path: Path = REWARDS_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    return path


def save_rewards(data: dict, path: Path = REWARDS_PATH) -> dict:
    keep = None
    if path.exists() and "extras" not in data:
        try:
            keep = json.loads(path.read_text(encoding="utf-8")).get("extras", [])
        except (OSError, json.JSONDecodeError):
            keep = []
    merged = _merge(data, keep_extras_from_file=keep)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    text = json.dumps(merged, indent=2)
    tmp.write_text(text, encoding="utf-8")
    try:
        tmp.replace(path)
    except OSError:
        path.write_text(text, encoding="utf-8")
    return merged


def load_rewards(path: Path = REWARDS_PATH) -> dict:
    global _cache, _mtime
    ensure_file(path)
    try:
        stamp = path.stat().st_mtime
        if stamp == _mtime:
            return _cache
        raw = json.loads(path.read_text(encoding="utf-8"))
        merged = _merge(raw)
        _cache = merged
        _mtime = stamp
        return merged
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return dict(_cache)
