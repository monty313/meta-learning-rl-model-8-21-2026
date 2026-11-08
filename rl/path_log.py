"""Write-only Watch-vs-Anchor path tags. Not a lock. Not credit. Not actor input."""

from __future__ import annotations

import numpy as np

# Must match rl.goal_env Eyes camera packing. Do not import goal_env here —
# that pulls pandas into MaskedPolicy.update().
OBS_HEAD = 8
OBS_SET_OLD = 26
OBS_BOOK = 8
OBS_5M = 10
OBS_STATE = 4
OBS_SET_NEW = 3 * 10 + OBS_STATE

PATH_A = "A"
PATH_B = "B"
PATH_AGAINST_OPEN = "against_open"
PATH_OTHER = "other"
PATH_BUCKETS = (PATH_A, PATH_B, PATH_AGAINST_OPEN, PATH_OTHER)
# Old names kept as aliases for the first dig split.
PATH_ALIGN_NO_TURNBACK = PATH_A
PATH_AGAINST_THEN_ALIGN = PATH_B


def camera_layout(n_symbols: int, n_sets: int) -> dict[str, int]:
    """Eyes camera offsets. Book / 5m / think are unchanged if doctrine +8
    is appended after think (266→274). Path tags do not read think slots."""
    book = OBS_HEAD + n_symbols * n_sets * OBS_SET_OLD
    five = book + OBS_BOOK
    think = five + n_symbols * OBS_5M
    total = think + n_symbols * n_sets * OBS_SET_NEW
    return {"book": book, "five": five, "think": think, "total": total, "doctrine": total}


def as_obs(obs):
    if obs is None:
        return None
    return np.asarray(obs, dtype=np.float64).reshape(-1)


def _day_start(env, day_i: int | None) -> int | None:
    try:
        if day_i is None:
            day_i = int(getattr(env, "day_i", 0))
        else:
            day_i = int(day_i)
        days = env.days
        if day_i < 0 or day_i >= len(days):
            return None
        return int(days[day_i][1])
    except (TypeError, ValueError, AttributeError, IndexError):
        return None


def set_state_at(
    env,
    set_id: int,
    symbol: str,
    day_i: int | None,
    step_k: int,
) -> tuple[float, float, float, float] | None:
    """Watch-vs-Anchor from env._set_state(book, day_start+step). Not from obs."""
    start = _day_start(env, day_i)
    if start is None:
        return None
    try:
        book = env._book(symbol, int(set_id))
    except (TypeError, ValueError, AttributeError):
        return None
    if book is None:
        return None
    try:
        master_i = start + int(step_k)
        chunk = env._set_state(book, master_i)
    except (TypeError, ValueError, AttributeError):
        return None
    if chunk is None or len(chunk) < OBS_STATE:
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
    symbol: str,
    day_i: int | None = None,
) -> list[tuple[float, float, float, float] | None]:
    """Per-bar env._set_state(book, day_start+step) from open through close / EOD."""
    states: list[tuple[float, float, float, float] | None] = []
    for step_i in range(start_i, len(batch)):
        step = batch[step_i]
        states.append(set_state_at(env, set_id, symbol, day_i, step_i))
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


def open_path_tag(
    state_align,
    state_against,
    against_then_align,
) -> str:
    """Captain OPEN sidecar: A | B | against_open | other. Not an actor input."""
    try:
        ata = int(against_then_align)
    except (TypeError, ValueError):
        ata = 0
    try:
        aligned = int(state_align)
    except (TypeError, ValueError):
        aligned = 0
    try:
        against = int(state_against)
    except (TypeError, ValueError):
        against = 0
    if ata == 1:
        return PATH_B
    if aligned == 1:
        return PATH_A
    if against == 1:
        return PATH_AGAINST_OPEN
    return PATH_OTHER


def path_bucket(states: list[tuple[float, float, float, float] | None]) -> str | None:
    """A / B / against_open / other. None if cameras missing."""
    ata, _bars = path_against_then_align(states)
    open_bits = None
    for state in states:
        bits = state_onehot(state)
        if bits is not None:
            open_bits = bits
            break
    if open_bits is None and ata == "":
        return None
    state_align = open_bits[0] if open_bits else 0
    state_against = open_bits[1] if open_bits else 0
    return open_path_tag(state_align, state_against, ata)


def _open_spec(env, step) -> dict | None:
    try:
        spec = env.decode(int(step.get("action", 0)))
    except (TypeError, ValueError, AttributeError):
        return None
    if spec.get("kind") != "open":
        return None
    return spec


def open_sidecar_meta(env, batch: list, day_i: int | None = None) -> list[dict]:
    """Per-open Eyes fields. Logging only — does not write reward, obs, or G_t."""
    rows: list[dict] = []
    if env is None:
        return rows
    for step_i, step in enumerate(batch):
        spec = _open_spec(env, step)
        if spec is None:
            continue
        symbol = str(spec.get("symbol") or "")
        try:
            set_id = int(spec.get("set_id", 0))
        except (TypeError, ValueError):
            continue
        states = trade_path_states(env, batch, step_i, set_id, symbol, day_i)
        ata, bars = path_against_then_align(states)
        bits = state_onehot(set_state_at(env, set_id, symbol, day_i, step_i))
        if bits is None:
            state_align: int | None = None
            state_against: int | None = None
        else:
            state_align, state_against = bits[0], bits[1]
        try:
            ata_i: int | None = int(ata)
        except (TypeError, ValueError):
            ata_i = None
        try:
            bars_i: int | None = int(bars)
        except (TypeError, ValueError):
            bars_i = None
        side = "buy" if int(spec.get("side", 0)) > 0 else "sell"
        rows.append(
            {
                "step_k": step_i,
                "path_tag": open_path_tag(state_align, state_against, ata_i),
                "against_then_align": ata_i,
                "bars_against": bars_i,
                "state_align": state_align,
                "state_against": state_against,
                "set": set_id,
                "side": side,
                "symbol": symbol or None,
            }
        )
    return rows


def step_path_tags(env, batch: list, day_i: int | None = None) -> list[str | None]:
    """Per-step path tags for the day dig split. Does not mutate batch."""
    tags: list[str | None] = [None] * len(batch)
    if env is None:
        return tags
    for step_i, step in enumerate(batch):
        spec = _open_spec(env, step)
        if spec is None:
            continue
        symbol = str(spec.get("symbol") or "")
        try:
            set_id = int(spec.get("set_id", 0))
        except (TypeError, ValueError):
            continue
        states = trade_path_states(env, batch, step_i, set_id, symbol, day_i)
        tag = path_bucket(states)
        if tag is None:
            continue
        for j in range(step_i, min(step_i + len(states), len(batch))):
            tags[j] = tag
    return tags


def attach_path_tags(env, batch: list, day_i: int | None = None) -> None:
    """Optional stamp. Logging only — does not write reward or G_t."""
    for j, tag in enumerate(step_path_tags(env, batch, day_i)):
        if tag is not None:
            batch[j]["path_tag"] = tag
