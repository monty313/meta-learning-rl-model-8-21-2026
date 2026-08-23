"""Hard action mask. If a lock fires, that action is illegal."""

from __future__ import annotations

from typing import Any  # DataFrame or Series in helpers

import numpy as np

from rl.config import BUY, HOLD, LOCK3_BUY_LEVEL, LOCK3_SELL_LEVEL, SELL

LOCK9_UP_LEVEL = 100.0
LOCK9_DN_LEVEL = -100.0


def _one_sell(cci: float, sma: float, level: float) -> bool:
    return cci > sma and cci > level


def _one_buy(cci: float, sma: float, level: float) -> bool:
    return cci < sma and cci < level


def one_above(cci: float, sma: float) -> bool:
    """L9: that CCI vs its applied SMA(1) shift +2 and vs +100."""
    return _one_sell(cci, sma, LOCK9_UP_LEVEL)


def one_below(cci: float, sma: float) -> bool:
    """L9: that CCI vs its applied SMA(1) shift +2 and vs −100."""
    return _one_buy(cci, sma, LOCK9_DN_LEVEL)


def wait_blocked_5m_cci(
    cci30: float,
    sma30: float,
    cci100: float,
    sma100: float,
) -> bool:
    """L9 5m: CCI 30 and CCI 100 vs each's applied SMA(1) shift +2 and ±100."""
    vals = (cci30, sma30, cci100, sma100)
    if not all(np.isfinite(v) for v in vals):
        return False
    fire_up = one_above(cci30, sma30) and one_above(cci100, sma100)
    fire_dn = one_below(cci30, sma30) and one_below(cci100, sma100)
    return bool(fire_up or fire_dn)


def apply_lock9_wait(mask: np.ndarray, fire: bool) -> np.ndarray:
    """WAIT (index 0) is illegal only if a wait-lock fired and some other action remains."""
    out = np.array(mask, copy=True, dtype=np.bool_)
    if fire and out.size > 1 and bool(np.any(out[1:])):
        out[0] = False
    return out


def _l9_finite(cci30: float, sma30: float, cci100: float, sma100: float) -> bool:
    return all(np.isfinite(v) for v in (cci30, sma30, cci100, sma100))


def l9_1m_sides(
    cci30: float,
    sma30: float,
    cci100: float,
    sma100: float,
) -> tuple[bool, bool]:
    """L9 1m: CCI 30 and CCI 100 vs each's applied SMA(1) shift +2. No level."""
    if not _l9_finite(cci30, sma30, cci100, sma100):
        return False, False
    up = bool((cci30 > sma30) and (cci100 > sma100))
    dn = bool((cci30 < sma30) and (cci100 < sma100))
    return up, dn


def l9_15m_sides(
    cci30: float,
    sma30: float,
    cci100: float,
    sma100: float,
) -> tuple[bool, bool]:
    """L9 15m: CCI 30 and CCI 100 vs each's applied SMA(1) shift +2 and ±50."""
    if not _l9_finite(cci30, sma30, cci100, sma100):
        return False, False
    up = bool(
        _one_sell(cci30, sma30, LOCK3_SELL_LEVEL)
        and _one_sell(cci100, sma100, LOCK3_SELL_LEVEL)
    )
    dn = bool(
        _one_buy(cci30, sma30, LOCK3_BUY_LEVEL) and _one_buy(cci100, sma100, LOCK3_BUY_LEVEL)
    )
    return up, dn


def wait_blocked_1m_15m_pair(
    c1_30: float,
    s1_30: float,
    c1_100: float,
    s1_100: float,
    c15_30: float,
    s15_30: float,
    c15_100: float,
    s15_100: float,
) -> bool:
    """L9 1m+15m AND pair. Each CCI vs its applied SMA(1) shift +2. Alone is off."""
    up1, dn1 = l9_1m_sides(c1_30, s1_30, c1_100, s1_100)
    up15, dn15 = l9_15m_sides(c15_30, s15_30, c15_100, s15_100)
    return bool((up1 and up15) or (dn1 and dn15))


def close_blocked_5m(side: int, now: float, ago2: float) -> bool:
    """Lock 6: 5m SMA(1) vs SMA(1) shift +2. True = cannot close that side."""
    if not (np.isfinite(now) and np.isfinite(ago2)):
        return False
    if side > 0:
        return bool(now > ago2)
    return bool(now < ago2)


def close_blocked_5m_cci(
    side: int,
    cci30: float,
    sma30: float,
    cci100: float,
    sma100: float,
) -> bool:
    """Lock 7: 5m CCI 30 and 100 vs SMA(1)+1 and ±50. True = cannot close that side."""
    vals = (cci30, sma30, cci100, sma100)
    if not all(np.isfinite(v) for v in vals):
        return False
    if side > 0:
        return bool(
            _one_sell(cci30, sma30, LOCK3_SELL_LEVEL)
            and _one_sell(cci100, sma100, LOCK3_SELL_LEVEL)
        )
    return bool(
        _one_buy(cci30, sma30, LOCK3_BUY_LEVEL) and _one_buy(cci100, sma100, LOCK3_BUY_LEVEL)
    )


def open_blocked_5m_cci_sign(cci10, cci100) -> tuple[np.ndarray, np.ndarray]:
    """Lock 8: both 5m CCI 10 and 100 on the same side of 0. (buy_block, sell_block)."""
    c10 = np.asarray(cci10, dtype=np.float64)
    c100 = np.asarray(cci100, dtype=np.float64)
    ok = np.isfinite(c10) & np.isfinite(c100)
    buy_block = ok & (c10 < 0.0) & (c100 < 0.0)
    sell_block = ok & (c10 > 0.0) & (c100 > 0.0)
    return buy_block, sell_block


def _above_zero(row: dict[str, float], layer: str) -> bool:
    return _one_sell(row[f"{layer}_cci10"], row[f"{layer}_cci10_sma"], 0.0) and _one_sell(
        row[f"{layer}_cci100"], row[f"{layer}_cci100_sma"], 0.0
    )


def _below_zero(row: dict[str, float], layer: str) -> bool:
    return _one_buy(row[f"{layer}_cci10"], row[f"{layer}_cci10_sma"], 0.0) and _one_buy(
        row[f"{layer}_cci100"], row[f"{layer}_cci100_sma"], 0.0
    )


def _above_level(row: dict[str, float], layer: str, level: float) -> bool:
    return _one_sell(row[f"{layer}_cci10"], row[f"{layer}_cci10_sma"], level) and _one_sell(
        row[f"{layer}_cci100"], row[f"{layer}_cci100_sma"], level
    )


def _below_level(row: dict[str, float], layer: str, level: float) -> bool:
    return _one_buy(row[f"{layer}_cci10"], row[f"{layer}_cci10_sma"], level) and _one_buy(
        row[f"{layer}_cci100"], row[f"{layer}_cci100_sma"], level
    )


def _above_hl(row: dict[str, float], layer: str) -> bool:
    px = row[f"{layer}_close"]
    return px > row[f"{layer}_high_sma"] and px > row[f"{layer}_low_sma"]


def _below_hl(row: dict[str, float], layer: str) -> bool:
    px = row[f"{layer}_close"]
    return px < row[f"{layer}_high_sma"] and px < row[f"{layer}_low_sma"]


def evaluate_locks(row: dict[str, float], set_id: int) -> dict[str, Any]:
    buy_hits: list[str] = []
    sell_hits: list[str] = []

    if set_id == 1:
        if row["fast_close"] > row["fast_bb20_mid"] and row["fast_close"] > row["fast_bb200_mid"]:
            sell_hits.append("L1_above_both_mids")
        if row["fast_close"] < row["fast_bb20_mid"] and row["fast_close"] < row["fast_bb200_mid"]:
            buy_hits.append("L1_below_both_mids")

    if set_id == 2:
        if _above_zero(row, "fast"):
            sell_hits.append("L2_cci_above_0")
        if _below_zero(row, "fast"):
            buy_hits.append("L2_cci_below_0")
        c10, c100 = row["fast_cci10"], row["fast_cci100"]
        if np.isfinite(c10) and np.isfinite(c100):
            if c10 > 0.0 and c100 > 0.0:
                sell_hits.append("L8_cci_both_pos")
            if c10 < 0.0 and c100 < 0.0:
                buy_hits.append("L8_cci_both_neg")

    if set_id == 3:
        if _above_level(row, "fast", LOCK3_SELL_LEVEL):
            sell_hits.append("L3_cci_above_50")
        if _below_level(row, "fast", LOCK3_BUY_LEVEL):
            buy_hits.append("L3_cci_below_m50")

    if set_id == 4:
        fast_up = _above_zero(row, "fast")
        fast_dn = _below_zero(row, "fast")
        other_up = _above_zero(row, "mid") or _above_zero(row, "slow")
        other_dn = _below_zero(row, "mid") or _below_zero(row, "slow")
        if fast_up and other_up:
            sell_hits.append("L4_cci_30_plus_other")
        if fast_dn and other_dn:
            buy_hits.append("L4_cci_30_plus_other")

    if _above_hl(row, "fast") and _above_hl(row, "mid") and _above_hl(row, "slow"):
        sell_hits.append("L5_above_hl_all_tf")
    if _below_hl(row, "fast") and _below_hl(row, "mid") and _below_hl(row, "slow"):
        buy_hits.append("L5_below_hl_all_tf")

    mask = np.ones(3, dtype=np.bool_)
    mask[HOLD] = True
    mask[BUY] = len(buy_hits) == 0
    mask[SELL] = len(sell_hits) == 0
    return {"mask": mask, "buy_hits": buy_hits, "sell_hits": sell_hits}


def mask_from_arrays(pack: dict[str, np.ndarray], i: int, set_id: int) -> dict[str, Any]:
    row = {k: float(v[i]) for k, v in pack.items()}
    return evaluate_locks(row, set_id)


def _arr_one_sell(cci, sma, level: float):
    return (cci > sma) & (cci > level)


def _arr_one_buy(cci, sma, level: float):
    return (cci < sma) & (cci < level)


def _arr_above_zero(d: Any, layer: str) -> Any:
    return _arr_one_sell(d[f"{layer}_cci10"], d[f"{layer}_cci10_sma"], 0.0) & _arr_one_sell(
        d[f"{layer}_cci100"], d[f"{layer}_cci100_sma"], 0.0
    )


def _arr_below_zero(d: Any, layer: str) -> Any:
    return _arr_one_buy(d[f"{layer}_cci10"], d[f"{layer}_cci10_sma"], 0.0) & _arr_one_buy(
        d[f"{layer}_cci100"], d[f"{layer}_cci100_sma"], 0.0
    )


def _arr_above_level(d: Any, layer: str, level: float) -> Any:
    return _arr_one_sell(d[f"{layer}_cci10"], d[f"{layer}_cci10_sma"], level) & _arr_one_sell(
        d[f"{layer}_cci100"], d[f"{layer}_cci100_sma"], level
    )


def _arr_below_level(d: Any, layer: str, level: float) -> Any:
    return _arr_one_buy(d[f"{layer}_cci10"], d[f"{layer}_cci10_sma"], level) & _arr_one_buy(
        d[f"{layer}_cci100"], d[f"{layer}_cci100_sma"], level
    )


def _arr_above_hl(d: Any, layer: str) -> Any:
    px = d[f"{layer}_close"]
    return (px > d[f"{layer}_high_sma"]) & (px > d[f"{layer}_low_sma"])


def _arr_below_hl(d: Any, layer: str) -> Any:
    px = d[f"{layer}_close"]
    return (px < d[f"{layer}_high_sma"]) & (px < d[f"{layer}_low_sma"])


def _as_bool(v) -> np.ndarray:
    if hasattr(v, "to_numpy"):
        v = v.to_numpy()
    return np.asarray(v, dtype=np.bool_)


def _n_rows(df) -> int:
    if hasattr(df, "__len__") and not isinstance(df, dict):
        return len(df)
    sample = next(iter(df.values()))
    return int(len(sample))


def precompute_masks(df, set_id: int) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """Returns buy_ok, sell_ok, named hit flags. df can be a frame or column arrays."""
    buy_block = np.zeros(_n_rows(df), dtype=np.bool_)
    sell_block = np.zeros(_n_rows(df), dtype=np.bool_)
    hits: dict[str, np.ndarray] = {}

    if set_id == 1:
        hits["L1_above_both_mids"] = (df["fast_close"] > df["fast_bb20_mid"]) & (
            df["fast_close"] > df["fast_bb200_mid"]
        )
        hits["L1_below_both_mids"] = (df["fast_close"] < df["fast_bb20_mid"]) & (
            df["fast_close"] < df["fast_bb200_mid"]
        )
        sell_block |= _as_bool(hits["L1_above_both_mids"])
        buy_block |= _as_bool(hits["L1_below_both_mids"])

    if set_id == 2:
        hits["L2_cci_above_0"] = _arr_above_zero(df, "fast")
        hits["L2_cci_below_0"] = _arr_below_zero(df, "fast")
        sell_block |= _as_bool(hits["L2_cci_above_0"])
        buy_block |= _as_bool(hits["L2_cci_below_0"])
        l8_buy, l8_sell = open_blocked_5m_cci_sign(df["fast_cci10"], df["fast_cci100"])
        hits["L8_cci_both_neg"] = l8_buy
        hits["L8_cci_both_pos"] = l8_sell
        buy_block |= np.asarray(l8_buy, dtype=np.bool_)
        sell_block |= np.asarray(l8_sell, dtype=np.bool_)

    if set_id == 3:
        hits["L3_cci_above_50"] = _arr_above_level(df, "fast", LOCK3_SELL_LEVEL)
        hits["L3_cci_below_m50"] = _arr_below_level(df, "fast", LOCK3_BUY_LEVEL)
        sell_block |= _as_bool(hits["L3_cci_above_50"])
        buy_block |= _as_bool(hits["L3_cci_below_m50"])

    if set_id == 4:
        hits["L4_cci_30_plus_other"] = _arr_above_zero(df, "fast") & (
            _arr_above_zero(df, "mid") | _arr_above_zero(df, "slow")
        )
        hits["L4_cci_30_plus_other_buy"] = _arr_below_zero(df, "fast") & (
            _arr_below_zero(df, "mid") | _arr_below_zero(df, "slow")
        )
        sell_block |= _as_bool(hits["L4_cci_30_plus_other"])
        buy_block |= _as_bool(hits["L4_cci_30_plus_other_buy"])

    hits["L5_above_hl_all_tf"] = (
        _arr_above_hl(df, "fast") & _arr_above_hl(df, "mid") & _arr_above_hl(df, "slow")
    )
    hits["L5_below_hl_all_tf"] = (
        _arr_below_hl(df, "fast") & _arr_below_hl(df, "mid") & _arr_below_hl(df, "slow")
    )
    sell_block |= _as_bool(hits["L5_above_hl_all_tf"])
    buy_block |= _as_bool(hits["L5_below_hl_all_tf"])

    buy_ok = ~buy_block
    sell_ok = ~sell_block
    hit_np = {k: _as_bool(v) for k, v in hits.items()}
    return buy_ok, sell_ok, hit_np
