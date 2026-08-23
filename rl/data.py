"""Load MT-style M1 CSVs and build aligned multi-timeframe frames."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from rl.config import SETS, TRADE_SYMBOLS
from rl.indicators import add_indicators, lock_ready

OHLC = {"open": "first", "high": "max", "low": "min", "close": "last"}
CORE = [
    "close",
    "cci10",
    "cci30",
    "cci100",
    "cci10_sma",
    "cci100_sma",
    "high_sma",
    "low_sma",
]
FAST_ONLY = ["bb20_mid", "bb200_mid"]
# Packed after lock dropna so RSI NaNs do not shrink L1–L8 ready bars.
RSI_COLS = ["rsi4", "rsi14", "rsi4_sma2", "rsi14_sma2"]


def find_csv_files(data_dir: Path) -> list[Path]:
    files = sorted(data_dir.glob("*.csv"))
    keep = {name.upper() for name in TRADE_SYMBOLS}
    return [path for path in files if symbol_from_path(path).upper() in keep]


def _read_raw(path: Path) -> pd.DataFrame:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        sample = handle.read(4000)
    sep = "\t" if sample.count("\t") > sample.count(",") else ","
    df = pd.read_csv(path, sep=sep)
    df.columns = [str(c).strip().strip("<>").strip().lower() for c in df.columns]
    return df


def load_m1(path: Path) -> pd.DataFrame:
    df = _read_raw(path)
    if "date" in df.columns and "time" in df.columns:
        stamp = df["date"].astype(str) + " " + df["time"].astype(str)
    elif "datetime" in df.columns:
        stamp = df["datetime"].astype(str)
    elif "time" in df.columns:
        stamp = df["time"].astype(str)
    else:
        raise ValueError(f"No date/time columns in {path.name}: {list(df.columns)}")

    stamp = (
        stamp.str.replace(".", "-", regex=False)
        .str.replace("/", "-", regex=False)
    )
    idx = pd.to_datetime(stamp, format="%Y-%m-%d %H:%M:%S", errors="coerce")
    keep = idx.notna().to_numpy()
    out = pd.DataFrame(
        {
            "open": pd.to_numeric(df.loc[keep, "open"], errors="coerce").to_numpy(),
            "high": pd.to_numeric(df.loc[keep, "high"], errors="coerce").to_numpy(),
            "low": pd.to_numeric(df.loc[keep, "low"], errors="coerce").to_numpy(),
            "close": pd.to_numeric(df.loc[keep, "close"], errors="coerce").to_numpy(),
        },
        index=pd.DatetimeIndex(idx[keep]),
    )
    out = out.sort_index()
    out = out[~out.index.duplicated(keep="last")]
    return out.dropna()


def resample_ohlc(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    if rule in {"1min", "1T", "1m"}:
        return m1.copy()
    return m1.resample(rule, label="right", closed="right").agg(OHLC).dropna()


def align_to_fast(higher: pd.DataFrame, fast_index: pd.DatetimeIndex) -> pd.DataFrame:
    return higher.reindex(fast_index, method="ffill")


def pip_size(symbol: str) -> float:
    name = symbol.upper()
    if "US30" in name or "DJ" in name:
        return 1.0
    if "XAU" in name or "GOLD" in name:
        return 0.01
    if name.endswith("JPY") or "JPY" in name:
        return 0.01
    return 0.0001


def symbol_from_path(path: Path) -> str:
    return path.name.split("_")[0]


def build_set_frame(m1: pd.DataFrame, set_id: int) -> pd.DataFrame:
    spec = SETS[set_id]
    frames = {}
    for layer, rule in (("fast", spec["fast"]), ("mid", spec["middle"]), ("slow", spec["slow"])):
        raw = resample_ohlc(m1, rule)
        ind = add_indicators(raw)
        frames[layer] = ind

    fast = frames["fast"]
    mid = align_to_fast(frames["mid"], fast.index)
    slow = align_to_fast(frames["slow"], fast.index)

    pack = pd.DataFrame(index=fast.index)
    for layer, src in (("fast", fast), ("mid", mid), ("slow", slow)):
        for col in CORE:
            pack[f"{layer}_{col}"] = src[col]
        for col in FAST_ONLY:
            pack[f"{layer}_{col}"] = src[col]

    mid_a = frames["mid"].reindex(fast.index, method="ffill")
    slow_a = frames["slow"].reindex(fast.index, method="ffill")
    ready = (
        lock_ready(fast, need_bb=True).to_numpy()
        & lock_ready(mid_a, need_bb=False).to_numpy()
        & lock_ready(slow_a, need_bb=False).to_numpy()
    )
    pack = pack.loc[ready].dropna()
    if pack.empty:
        raise ValueError(f"Set {set_id} has no ready rows. Need more history.")
    for layer, src in (("fast", fast), ("mid", mid), ("slow", slow)):
        for col in RSI_COLS:
            pack[f"{layer}_{col}"] = src[col].reindex(pack.index)
    return pack


def load_all_sets(m1: pd.DataFrame, set_ids: tuple[int, ...] = (1, 2, 3, 4)) -> dict[int, pd.DataFrame]:
    out = {}
    for set_id in set_ids:
        print(f"  building set {set_id} ...")
        out[set_id] = build_set_frame(m1, set_id)
        print(f"    {len(out[set_id]):,} bars")
    return out
