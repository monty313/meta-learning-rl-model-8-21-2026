"""Write-only Watch-vs-Anchor path tags. Not a lock. Not credit. Not actor input."""

from __future__ import annotations

import numpy as np

from rl.config import SETS

# Must match rl.goal_env Eyes camera packing. Do not import goal_env here —
# that pulls pandas into MaskedPolicy.update().
OBS_HEAD = 8
OBS_SET_OLD = 26
OBS_BOOK = 8
OBS_5M = 10
OBS_STATE = 4
OBS_SET_NEW = 3 * 10 + OBS_STATE

PATH_ALIGN_NO_TURNBACK = "align_no_turnback"
PATH_AGAINST_THEN_ALIGN = "against_then_align"
PATH_OTHER = "other"
PATH_BUCKETS = (PATH_ALIGN_NO_TURNBACK, PATH_AGAINST_THEN_ALIGN, PATH_OTHER)


def camera_layout(n_symbols: int, n_sets: int) -> dict[str, int]:
    """Eyes e629c0b camera offsets. Old 112-wide obs ends at the book start."""
    book = OBS_HEAD + n_symbols * n_sets * OBS_SET_OLD
    five = book + OBS_BOOK
    think = five + n_symbols * OBS_5M
    total = think + n_symbols * n_sets * OBS_SET_NEW
    return {"book": book, "five": five, "think": think, "total": total}


def as_obs(obs):
    if obs is None:
        return None
    return np.asarray(obs, dtype=np.float64).reshape(-1)


def set_state_at(
    obs, set_id: int, symbol_i: int, n_symbols: int, n_sets: int
) -> tuple[float, float, float, float] | None:
    """Watch-vs-Anchor one-hot from _set_state cameras. None if pre-camera obs."""
    vec = as_obs(obs)
    lay = camera_layout(n_symbols, n_sets)
    if vec is None or vec.size < lay["total"]:
        return None
    try:
        set_i = list(SETS).index(int(set_id))
    except (TypeError, ValueError):
        return None
    start = lay["think"] + (symbol_i * n_sets + set_i) * OBS_SET_NEW
    chunk = vec[start + (OBS_SET_NEW - OBS_STATE) : start + OBS_SET_NEW]
    if chunk.size < OBS_STATE:
        return None
    return (float(chunk[0]), float(chunk[1]), float(chunk[2]), float(chunk[3]))


def state_onehot(
    state: tuple[float, float, float, float] | None,
) -> tuple[int, int, int, int] | None:
    if state is None:
        return None
    try:
        padded = list(state) + [0.0, 0.0, 0.0, 0.0]
        return (
            int(float(padded[0]) >= 0.5),
            int(float(padded[1]) >= 0.5),
            int(float(padded[2]) >= 0.5),
            int(float(padded[3]) >= 0.5),
        )
    except (TypeError, ValueError):
        return None


def path_against_then_align(
    states: list[tuple[float, float, float, float] | None],
) -> tuple[int | str, int | str]:
    """Watch-vs-Anchor path after open. Blank if no camera bars. Not an actor input."""
    saw_against = False
    aligned_after = False
    bars_against = 0
    seen = False
    for state in states:
        bits = state_onehot(state)
        if bits is None:
            continue
        seen = True
        align, against, _deep, _flip = bits
        if against:
            saw_against = True
            bars_against += 1
        elif saw_against and align:
            aligned_after = True
    if not seen:
        return "", ""
    return int(aligned_after), int(bars_against)


def trade_path_states(
    env,
    batch: list,
    start_i: int,
    set_id: int,
    symbol_i: int,
    symbol: str,
) -> list[tuple[float, float, float, float] | None]:
    """Per-bar _set_state cameras from open through the close action or EOD flatten."""
    n_symbols = int(env.n_symbols)
    n_sets = int(env.n_sets)
    states: list[tuple[float, float, float, float] | None] = []
    for step_i in range(start_i, len(batch)):
        step = batch[step_i]
        states.append(set_state_at(step.get("obs"), set_id, symbol_i, n_symbols, n_sets))
        if step_i == start_i:
            continue
        try:
            spec = env.decode(int(step.get("action", 0)))
        except (TypeError, ValueError):
            continue
        kind = spec.get("kind")
        if kind == "close_all":
            break
        if kind == "close_symbol" and spec.get("symbol") == symbol:
            break
    return states


def path_bucket(states: list[tuple[float, float, float, float] | None]) -> str | None:
    """align_no_turnback / against_then_align / other. None if cameras missing."""
    ata, bars = path_against_then_align(states)
    if ata == "" and bars == "":
        return None
    try:
        ata_i = int(ata)
        bars_i = int(bars)
    except (TypeError, ValueError):
        return None
    if ata_i == 1:
        return PATH_AGAINST_THEN_ALIGN
    saw_align = False
    for state in states:
        bits = state_onehot(state)
        if bits is not None and bits[0]:
            saw_align = True
            break
    if bars_i == 0 and saw_align:
        return PATH_ALIGN_NO_TURNBACK
    return PATH_OTHER


def attach_path_tags(env, batch: list) -> None:
    """Stamp path_tag on batch steps. Logging only — does not write reward or G_t."""
    windows: list[tuple[int, int, str]] = []
    for step_i, step in enumerate(batch):
        try:
            spec = env.decode(int(step.get("action", 0)))
        except (TypeError, ValueError):
            continue
        if spec.get("kind") != "open":
            continue
        symbol = str(spec.get("symbol", ""))
        try:
            set_id = int(spec.get("set_id", 0))
        except (TypeError, ValueError):
            continue
        try:
            symbol_i = env.symbols.index(spec.get("symbol"))
        except (ValueError, AttributeError):
            symbol_i = 0
        states = trade_path_states(env, batch, step_i, set_id, symbol_i, symbol)
        tag = path_bucket(states)
        if tag is None:
            continue
        windows.append((step_i, step_i + len(states), tag))
    for start, end, tag in windows:
        for j in range(start, min(end, len(batch))):
            batch[j]["path_tag"] = tag
