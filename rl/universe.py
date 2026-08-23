"""Load every symbol and align all lock sets onto one 1-minute clock."""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from rl.config import SETS, STEP_RULE
from rl.data import build_set_frame, find_csv_files, load_m1, symbol_from_path
from rl.locks import precompute_masks

_LAYERS = ("fast", "mid", "slow")
_IND_COLS = (
    "close",
    "cci10",
    "cci30",
    "cci100",
    "cci10_sma",
    "cci100_sma",
    "high_sma",
    "low_sma",
    "bb20_mid",
    "bb200_mid",
    "rsi4",
    "rsi14",
    "rsi4_sma2",
    "rsi14_sma2",
)
KEEP = [f"{layer}_{col}" for layer in _LAYERS for col in _IND_COLS]


def _refresh_masks(books: dict) -> None:
    """Rebuild buy/sell doors from stored indicators so lock edits apply."""
    skip = {"buy_ok", "sell_ok", "ready"}
    for sets in books.values():
        for set_id, book in sets.items():
            cols = {k: v for k, v in book.items() if k not in skip}
            buy_ok, sell_ok, _hits = precompute_masks(cols, set_id)
            book["buy_ok"] = np.asarray(buy_ok, dtype=np.bool_)
            book["sell_ok"] = np.asarray(sell_ok, dtype=np.bool_)


def _pack_set(df: pd.DataFrame, set_id: int, master: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    aligned = df.reindex(master, method="ffill")
    buy_ok, sell_ok, _hits = precompute_masks(aligned, set_id)
    store: dict[str, np.ndarray] = {
        "buy_ok": buy_ok.astype(np.bool_),
        "sell_ok": sell_ok.astype(np.bool_),
        "ready": aligned["fast_close"].notna().to_numpy(),
    }
    for col in KEEP:
        if col in aligned.columns:
            store[col] = aligned[col].to_numpy(dtype=np.float32)
        else:
            store[col] = np.full(len(master), np.nan, dtype=np.float32)
    return store


def _has_keep(payload: dict) -> bool:
    sample = next(iter(next(iter(payload["books"].values())).values()))
    return all(col in sample for col in KEEP)


def _arr_key(symbol: str, set_id: int, col: str) -> str:
    return f"{symbol}__{set_id}__{col}"


def _write_mmap(folder: Path, payload: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    arrays = {}
    for symbol, sets in payload["books"].items():
        for set_id, book in sets.items():
            for col, arr in book.items():
                if arr.dtype == np.bool_ or arr.dtype == bool:
                    arrays[_arr_key(symbol, set_id, col)] = np.asarray(arr, dtype=np.bool_)
                else:
                    arrays[_arr_key(symbol, set_id, col)] = np.asarray(arr, dtype=np.float32)
    np.savez(folder / "arrays.npz", **arrays)
    meta = {
        "symbols": payload["symbols"],
        "master": payload["master"],
        "dates": payload["dates"],
    }
    (folder / "meta.pkl").write_bytes(pickle.dumps(meta, protocol=pickle.HIGHEST_PROTOCOL))


def _read_mmap(folder: Path) -> dict:
    meta = pickle.loads((folder / "meta.pkl").read_bytes())
    blob = np.load(folder / "arrays.npz", mmap_mode="r")
    books: dict[str, dict[int, dict[str, np.ndarray]]] = {}
    for key in blob.files:
        symbol, set_s, col = key.split("__", 2)
        books.setdefault(symbol, {}).setdefault(int(set_s), {})[col] = blob[key]
    return {
        "symbols": meta["symbols"],
        "master": meta["master"],
        "dates": meta["dates"],
        "books": books,
        "_npz": blob,
    }


def load_universe(data_dir: Path, days: int = 0, cache_dir: Path | None = None) -> dict:
    files = find_csv_files(data_dir)
    if not files:
        raise FileNotFoundError(f"No CSVs in {data_dir}")

    cache_dir = cache_dir or (data_dir / "cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    names = "_".join(symbol_from_path(p) for p in files)
    cache_path = cache_dir / f"universe_{names}_{days}_{STEP_RULE}.pkl"
    mmap_dir = cache_dir / f"universe_{names}_{days}_{STEP_RULE}_mmap"
    if (mmap_dir / "arrays.npz").exists():
        payload = _read_mmap(mmap_dir)
        if _has_keep(payload):
            print(f"cache  {mmap_dir.name}")
            _refresh_masks(payload["books"])
            return payload
    if cache_path.exists():
        payload = pickle.loads(cache_path.read_bytes())
        if _has_keep(payload):
            print(f"pack   {mmap_dir.name}")
            _write_mmap(mmap_dir, payload)
            payload = _read_mmap(mmap_dir)
            _refresh_masks(payload["books"])
            return payload
        print(f"rebuild  {cache_path.name}  (need all timeframe indicators)")

    raw: dict[str, pd.DataFrame] = {}
    for path in files:
        symbol = symbol_from_path(path)
        print(f"load   {symbol}")
        m1 = load_m1(path)
        if days and days > 0:
            m1 = m1.loc[m1.index >= m1.index.max() - pd.Timedelta(days=days)]
        raw[symbol] = m1

    clocks = []
    for m1 in raw.values():
        clocks.append(m1.resample(STEP_RULE, label="right", closed="right").agg({"close": "last"}).dropna().index)
    master = clocks[0]
    for extra in clocks[1:]:
        master = master.union(extra)
    master = master.sort_values()

    books: dict[str, dict[int, dict[str, np.ndarray]]] = {}
    for symbol, m1 in raw.items():
        print(f"sets   {symbol}")
        books[symbol] = {}
        for set_id in SETS:
            try:
                frame = build_set_frame(m1, set_id)
            except ValueError as exc:
                print(f"    skip set {set_id}: {exc}")
                continue
            books[symbol][set_id] = _pack_set(frame, set_id, master)

    dates = pd.Series(master.date).to_numpy()
    payload = {
        "symbols": list(books),
        "master": master,
        "dates": dates,
        "books": books,
    }
    _write_mmap(mmap_dir, payload)
    print(f"saved  {mmap_dir.name}")
    payload = _read_mmap(mmap_dir)
    _refresh_masks(payload["books"])
    return payload


def day_slices(dates: np.ndarray) -> list[tuple[object, int, int]]:
    """Inclusive start, exclusive end into the master clock."""
    out = []
    i = 0
    n = len(dates)
    while i < n:
        day = dates[i]
        j = i + 1
        while j < n and dates[j] == day:
            j += 1
        out.append((day, i, j))
        i = j
    return out
