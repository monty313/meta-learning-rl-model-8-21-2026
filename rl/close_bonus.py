"""Mark's CLOSE BONUS — a pay, not a lock.

Credit reads the gate from the BOOKS at the close bar, same encoding as L9.
No cameras. No grow_obs. Eyes stays off this. L1–L9 fire math is untouched.

CCI path (first): Set 2 FAST 5m fast_cci30/fast_cci100 at i and i-10;
Set 2 MIDDLE 30m mid_cci30/mid_cci100 at i and i-60. Both over or both under.
Do not use L7's +1 (i-5). Do not use file-wide cci*_sma (+4).

RSI else-path: Set 3 FAST 15m rsi4/rsi14 at i and i-30;
Set 3 MIDDLE 1h at i and i-120. Books / indicators only.

Offsets (1-min master, encoding only): 5m +2 = i-10, 30m +2 = i-60,
15m +2 = i-30, 1h +2 = i-120.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from rl.config import CLOSE_BONUS_PNL_FRAC

# 1-min master encoding: shift +2 * timeframe minutes.
MASTER_OFFSET_5M_PLUS2 = 10
MASTER_OFFSET_30M_PLUS2 = 60
MASTER_OFFSET_15M_PLUS2 = 30
MASTER_OFFSET_1H_PLUS2 = 120


def _finite4(a: float, a_sma: float, b: float, b_sma: float) -> bool:
    return all(np.isfinite(v) for v in (a, a_sma, b, b_sma))


def pair_side(a: float, a_sma: float, b: float, b_sma: float) -> str | None:
    """Both over or both under their applied SMA(1)+2. Else that chart is off."""
    if not _finite4(a, a_sma, b, b_sma):
        return None
    if a == a_sma or b == b_sma:
        return None
    over = a > a_sma and b > b_sma
    under = a < a_sma and b < b_sma
    if over:
        return "over"
    if under:
        return "under"
    return None


def path_same_side(fast_side: str | None, mid_side: str | None) -> bool:
    if fast_side is None or mid_side is None:
        return False
    return fast_side == mid_side


def cci_path_fires(cci_5m: tuple, cci_30m: tuple) -> bool:
    """Set 2 FAST 5m AND Set 2 MIDDLE 30m. CCI 30 and CCI 100 vs SMA(1)+2."""
    return path_same_side(pair_side(*cci_5m), pair_side(*cci_30m))


def rsi_path_fires(rsi_15m: tuple, rsi_1h: tuple) -> bool:
    """Set 3 FAST 15m AND Set 3 MIDDLE 1h. RSI 4 and RSI 14 vs SMA(1)+2."""
    return path_same_side(pair_side(*rsi_15m), pair_side(*rsi_1h))


def close_bonus_path_fires(cci_5m: tuple, cci_30m: tuple, rsi_15m: tuple, rsi_1h: tuple) -> bool:
    """CCI path first. RSI only if CCI path is off."""
    if cci_path_fires(cci_5m, cci_30m):
        return True
    return rsi_path_fires(rsi_15m, rsi_1h)


def runtime_goal_cash(blob: dict[str, Any] | None) -> float | None:
    """THAT DAY's runtime daily goal. Not a baked 2.5% / $250."""
    if not blob:
        return None
    pct = blob.get("daily_goal_pct")
    initial = blob.get("initial")
    if pct is None or initial is None:
        return None
    cash = float(pct) * float(initial)
    if not np.isfinite(cash) or cash <= 0.0:
        return None
    return cash


def pnl_meets_goal(
    pnl: float,
    goal_cash: float | None,
    frac: float = CLOSE_BONUS_PNL_FRAC,
) -> bool:
    """Close cash Δ >= 10% of that day's runtime daily goal. Losers off."""
    if goal_cash is None or not np.isfinite(goal_cash) or float(goal_cash) <= 0.0:
        return False
    if not np.isfinite(pnl) or float(pnl) <= 0.0:
        return False
    return float(pnl) >= frac * float(goal_cash)


def is_chosen_close(action: int, open_start: int = 3) -> bool:
    """CLOSE_ALL / close-symbol. Wait and opens do not pay. Flatten is wait."""
    a = int(action)
    return 0 < a < int(open_start)


def _val(book: dict | None, key: str, i: int) -> float:
    if not book:
        return float("nan")
    arr = book.get(key)
    if arr is None:
        return float("nan")
    if i < 0 or i >= len(arr):
        return float("nan")
    return float(arr[i])


def _pair_at(book: dict | None, layer: str, a: str, b: str, i: int, offset: int) -> tuple:
    return (
        _val(book, f"{layer}_{a}", i),
        _val(book, f"{layer}_{a}", i - offset),
        _val(book, f"{layer}_{b}", i),
        _val(book, f"{layer}_{b}", i - offset),
    )


def legs_from_books(books: dict, i: int, symbol: str = "US30") -> dict[str, tuple]:
    """+2 from book series on the 1m clock. Not *_sma (+4). Not L7 i-5."""
    sets = books.get(symbol) or {}
    book2 = sets.get(2)
    book3 = sets.get(3)
    return {
        "cci_5m": _pair_at(book2, "fast", "cci30", "cci100", i, MASTER_OFFSET_5M_PLUS2),
        "cci_30m": _pair_at(book2, "mid", "cci30", "cci100", i, MASTER_OFFSET_30M_PLUS2),
        "rsi_15m": _pair_at(book3, "fast", "rsi4", "rsi14", i, MASTER_OFFSET_15M_PLUS2),
        "rsi_1h": _pair_at(book3, "mid", "rsi4", "rsi14", i, MASTER_OFFSET_1H_PLUS2),
    }


def books_path_fires(legs: dict[str, tuple] | None) -> bool:
    """CCI-first, then RSI else. Legs are book reads at the close bar."""
    if not legs:
        return False
    return close_bonus_path_fires(
        legs["cci_5m"],
        legs["cci_30m"],
        legs["rsi_15m"],
        legs["rsi_1h"],
    )


def extra_from_step(step: dict[str, Any], cash_delta: float = 0.0) -> float:
    """Extra G_t = that close's 9fd6d53 cash Δ again. Wait / flatten → 0.

    Path is book series at i / i−offset. Never cci*_sma (+4). Never L7 i−5.
    Money gate is 10% of runtime daily_goal_pct * initial. +1000 stays out.
    """
    blob = step.get("close_bonus")
    if not blob:
        return 0.0
    open_start = int(blob.get("open_start", step.get("open_start", 3)))
    if not is_chosen_close(step.get("action", 0), open_start):
        return 0.0
    if not books_path_fires(blob.get("legs")):
        return 0.0
    if pnl_meets_goal(cash_delta, runtime_goal_cash(blob)):
        return float(cash_delta)
    return 0.0


def pay_from_step(step: dict[str, Any], cash_delta: float = 0.0) -> float:
    return extra_from_step(step, cash_delta)
