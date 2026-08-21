"""Indicators used by the locks. SMA(1) shift +4 is a 4-bar delay."""

from __future__ import annotations

import numpy as np
import pandas as pd

from rl.config import BB_DEV, BB_FAST, BB_SLOW, CCI_FAST, CCI_MID, CCI_SLOW, SMA_SHIFT


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(period, min_periods=period).mean()


def rolling_std(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(period, min_periods=period).std(ddof=0)


def bollinger_mids(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    mid20 = sma(close, BB_FAST)
    mid200 = sma(close, BB_SLOW)
    _ = BB_DEV  # kept so the fence matches; locks use middles only
    return mid20, mid200


def _rolling_mad(values: np.ndarray, period: int) -> np.ndarray:
    out = np.full(len(values), np.nan, dtype=np.float64)
    if len(values) < period:
        return out
    windows = np.lib.stride_tricks.sliding_window_view(values, period)
    mad = np.mean(np.abs(windows - windows.mean(axis=1, keepdims=True)), axis=1)
    out[period - 1 :] = mad
    return out


def cci(high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
    tp = (high + low + close) / 3.0
    mid = sma(tp, period)
    mad = pd.Series(_rolling_mad(tp.to_numpy(dtype=np.float64), period), index=tp.index)
    return (tp - mid) / (0.015 * mad.replace(0, np.nan))


def shift_plus(series: pd.Series, bars: int = SMA_SHIFT) -> pd.Series:
    """TradingView shift +N: the line is delayed N bars (causal)."""
    return series.shift(bars)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["bb20_mid"], out["bb200_mid"] = bollinger_mids(out["close"])
    out["cci10"] = cci(out["high"], out["low"], out["close"], CCI_FAST)
    out["cci30"] = cci(out["high"], out["low"], out["close"], CCI_MID)
    out["cci100"] = cci(out["high"], out["low"], out["close"], CCI_SLOW)
    out["cci10_sma"] = shift_plus(out["cci10"])
    out["cci100_sma"] = shift_plus(out["cci100"])
    out["high_sma"] = shift_plus(out["high"])
    out["low_sma"] = shift_plus(out["low"])
    return out


def lock_ready(df: pd.DataFrame, need_bb: bool = False) -> pd.Series:
    cols = [
        "close",
        "cci10",
        "cci30",
        "cci100",
        "cci10_sma",
        "cci100_sma",
        "high_sma",
        "low_sma",
    ]
    if need_bb:
        cols.extend(["bb20_mid", "bb200_mid"])
    return df[cols].notna().all(axis=1)
