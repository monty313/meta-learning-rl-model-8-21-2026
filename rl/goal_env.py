"""Multi-symbol day env. Reward is mostly % of the 3% daily goal."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rl.config import INITIAL_BALANCE, LONDON_HOURS, MAX_POSITIONS, NY_HOURS, SETS, SIZE_FRACS
from rl.locks import (
    apply_lock9_wait,
    close_blocked_5m,
    close_blocked_5m_cci,
    wait_blocked_1m_cci,
    wait_blocked_5m_cci,
    wait_blocked_15m_cci,
)
from rl.rewards import load_rewards
from rl.specs import cost_dollars, lots_for_frac, pnl_dollars
from rl.universe import day_slices

WAIT = 0
CLOSE_ALL = 1

# Head + per-set lock-line eyes stay first so grow_obs can pad a 112-dim npz.
# Appended cameras: A book, B 5m tests, C THINKING per set / TF. Not lock bits.
OBS_HEAD = 8
OBS_SET_OLD = 26
OBS_BOOK = 8
OBS_5M = 10
OBS_TF_CAM = 10
OBS_STATE = 4
OBS_SET_NEW = 3 * OBS_TF_CAM + OBS_STATE

_TF_MINUTES = {
    "1min": 1,
    "5min": 5,
    "15min": 15,
    "30min": 30,
    "1h": 60,
    "4h": 240,
    "1D": 1440,
    "1d": 1440,
}


def _tf_bars(set_id: int, layer: str) -> int:
    spec = SETS.get(set_id) or {}
    key = "fast" if layer == "fast" else "middle" if layer == "mid" else "slow"
    return int(_TF_MINUTES.get(spec.get(key, "1min"), 1))


def obs_size_for(n_symbols: int, n_sets: int) -> int:
    return (
        OBS_HEAD
        + n_symbols * n_sets * OBS_SET_OLD
        + OBS_BOOK
        + n_symbols * OBS_5M
        + n_symbols * n_sets * OBS_SET_NEW
    )


@dataclass
class Position:
    symbol: str
    set_id: int
    side: int
    lots: float
    entry: float
    max_cci: float = -1e9
    min_cci: float = 1e9
    session: str = "off"
    hour: int = 0
    slices: list = None
    added: bool = False
    add_paid: bool = False
    mask_open: bool = False

    def __post_init__(self):
        if self.slices is None:
            self.slices = [{"lots": float(self.lots), "entry": float(self.entry)}]


@dataclass
class DayState:
    start_equity: float = INITIAL_BALANCE
    daily_pnl: float = 0.0
    worst_pnl: float = 0.0
    breached: bool = False
    goal_hit: bool = False
    target_paid: bool = False
    risk_paid: bool = False
    closed_green: bool = False
    green_pnl_sum: float = 0.0
    green_n: int = 0
    lots_today: list = None
    closed_trades: list = None

    def __post_init__(self):
        if self.lots_today is None:
            self.lots_today = []
        if self.closed_trades is None:
            self.closed_trades = []


class GoalPortfolioEnv:
    def __init__(self, universe: dict, initial: float = INITIAL_BALANCE) -> None:
        self.symbols: list[str] = list(universe["symbols"])
        self.master = universe["master"]
        self.dates = universe["dates"]
        self.books = universe["books"]
        self.days = day_slices(self.dates)
        self.initial = float(initial)
        self.rw = load_rewards()
        self.money_lock: tuple[float, float] | None = None
        self.stop_day_on_lines = False
        self.simple_learn = False
        self.one_size = False
        self.hud: dict = {}
        self.rng = np.random.default_rng(21)
        self.goal_cash = self.initial * self.rw["daily_goal_pct"]
        self.risk_cash = self.initial * self.rw["daily_risk_pct"]
        self.n_symbols = len(self.symbols)
        self.n_sets = len(SETS)
        self.n_sizes = len(SIZE_FRACS)
        self.open_start = 2 + self.n_symbols
        self.n_actions = self.open_start + self.n_symbols * self.n_sets * 2 * self.n_sizes
        self.obs_size = obs_size_for(self.n_symbols, self.n_sets)
        self.equity = self.initial
        self.positions: list[Position] = []
        self.day = DayState()
        self.goal_streak = 0
        self.win_streak = 0
        self.last_win = None
        self.wins = 0
        self.closed = 0
        self.last_win_rate = 0.0
        self.lot_sum = 0.0
        self.lot_n = 0
        self.day_i = 0
        self.day_start = 0
        self.t = 0
        self.t_end = 0
        self.prev_goal_frac = 0.0
        self._step_bonus = 0.0

    def lock_money(self, goal_pct: float, risk_pct: float) -> None:
        """Trainer owns the lines. Sliders cannot move them."""
        self.money_lock = (float(goal_pct), float(risk_pct))
        self.goal_cash = self.initial * max(self.money_lock[0], 1e-6)
        self.risk_cash = self.initial * max(self.money_lock[1], 1e-6)

    def _apply_money(self) -> None:
        if self.money_lock is not None:
            goal_pct, risk_pct = self.money_lock
        else:
            goal_pct = self.rw["daily_goal_pct"]
            risk_pct = self.rw["daily_risk_pct"]
        self.goal_cash = self.initial * max(float(goal_pct), 1e-6)
        self.risk_cash = self.initial * max(float(risk_pct), 1e-6)

    def _sync_rewards(self) -> None:
        """Pick up slider changes. Only rebase the mark if the goal line moved."""
        old_cash = self.goal_cash
        self.rw = load_rewards()
        self._apply_money()
        if abs(self.goal_cash - old_cash) > 1e-12:
            self.prev_goal_frac = self._goal_frac()

    def decode(self, action: int) -> dict:
        if action <= 0:
            return {"kind": "wait"}
        if action == CLOSE_ALL:
            return {"kind": "close_all"}
        if action < self.open_start:
            return {"kind": "close_symbol", "symbol": self.symbols[action - 2]}
        raw = action - self.open_start
        size_i = raw % self.n_sizes
        raw //= self.n_sizes
        side = 1 if (raw % 2 == 0) else -1
        raw //= 2
        set_i = raw % self.n_sets
        sym_i = raw // self.n_sets
        return {
            "kind": "open",
            "symbol": self.symbols[sym_i],
            "set_id": list(SETS)[set_i],
            "side": side,
            "frac": SIZE_FRACS[size_i],
        }

    def _bar(self) -> int:
        n = len(self.master)
        return int(min(max(self.t, 0), n - 1))

    def _hour(self) -> int:
        ts = self.master[self._bar()]
        return int(getattr(ts, "hour", 0))

    def _in_london(self) -> bool:
        hour = self._hour()
        return LONDON_HOURS[0] <= hour < LONDON_HOURS[1]

    def _in_new_york(self) -> bool:
        hour = self._hour()
        return NY_HOURS[0] <= hour < NY_HOURS[1]

    def _in_session(self) -> bool:
        return self._in_london() or self._in_new_york()

    def _in_overlap(self) -> bool:
        return self._in_london() and self._in_new_york()

    def _session_name(self) -> str:
        if self._in_overlap():
            return "overlap"
        if self._in_london():
            return "london"
        if self._in_new_york():
            return "newyork"
        return "off"

    def _book(self, symbol: str, set_id: int) -> dict[str, np.ndarray] | None:
        return self.books.get(symbol, {}).get(set_id)

    def _price(self, symbol: str) -> float:
        for set_id in (1, 2, 3, 4):
            book = self._book(symbol, set_id)
            if book is None:
                continue
            px = book["fast_close"][self._bar()]
            if np.isfinite(px):
                return float(px)
        return float("nan")

    def _cci_bundle(self, symbol: str, set_id: int) -> tuple[float, float, float]:
        b = self._book(symbol, set_id)
        if b is None:
            return (float("nan"), float("nan"), float("nan"))
        i = self._bar()
        return (
            float(b["fast_cci100"][i]),
            float(b["mid_cci100"][i]),
            float(b["slow_cci100"][i]),
        )

    def _mark_cci(self, pos: Position) -> None:
        px = self._price(pos.symbol)
        if not np.isfinite(px):
            return
        if pnl_dollars(pos.symbol, pos.lots, pos.entry, px, pos.side) <= 0:
            return
        vals = [v for v in self._cci_bundle(pos.symbol, pos.set_id) if np.isfinite(v)]
        if not vals:
            return
        pos.max_cci = max(pos.max_cci, max(vals))
        pos.min_cci = min(pos.min_cci, min(vals))

    def _pos_pnl(self, pos: Position) -> float:
        px = self._price(pos.symbol)
        if not np.isfinite(px):
            return 0.0
        return pnl_dollars(pos.symbol, pos.lots, pos.entry, px, pos.side) - cost_dollars(
            pos.symbol, pos.lots
        )

    def _slice_net(self, pos: Position, lots: float, entry: float, price: float) -> float:
        return pnl_dollars(pos.symbol, lots, entry, price, pos.side) - 2.0 * cost_dollars(
            pos.symbol, lots
        )

    def _is_winner(self, pos: Position) -> bool:
        px = self._price(pos.symbol)
        if not np.isfinite(px):
            return False
        return self._slice_net(pos, pos.lots, pos.entry, px) > 0

    def _all_slices_green(self, pos: Position) -> bool:
        px = self._price(pos.symbol)
        if not np.isfinite(px) or len(pos.slices) < 2:
            return False
        return all(
            self._slice_net(pos, float(s["lots"]), float(s["entry"]), px) > 0 for s in pos.slices
        )

    def _unrealized(self) -> float:
        return float(sum(self._pos_pnl(pos) for pos in self.positions))

    def _any_open_profit(self) -> bool:
        return any(self._pos_pnl(pos) > 0 for pos in self.positions)

    def _side_allowed(self, pos: Position) -> bool:
        """False if this set's lock now forbids the open side."""
        book = self._book(pos.symbol, pos.set_id)
        if book is None:
            return True
        i = self._bar()
        if not book["ready"][i]:
            return True
        if pos.side > 0:
            return bool(book["buy_ok"][i])
        return bool(book["sell_ok"][i])

    def _flatten_against_masks(self) -> float:
        """Cannot hold a trade on a side the lock has shut."""
        if not self.positions:
            return 0.0
        return self._close_many(keep=lambda p: self._side_allowed(p))

    def _goal_frac(self) -> float:
        marked = self.day.daily_pnl + self._unrealized()
        return float(marked / max(self.goal_cash, 1e-9))

    def _risk_used(self) -> float:
        marked = self.day.daily_pnl + self._unrealized()
        return float(np.clip(-min(0.0, marked) / max(self.risk_cash, 1e-9), 0.0, 3.0))

    def _money_pcts(self) -> tuple[float, float]:
        if self.money_lock is not None:
            return float(self.money_lock[0]), float(self.money_lock[1])
        return float(self.rw["daily_goal_pct"]), float(self.rw["daily_risk_pct"])

    def _risk_frac(self) -> float:
        marked = self.day.daily_pnl + self._unrealized()
        return float(np.clip(-min(0.0, marked) / max(self.risk_cash, 1e-9), 0.0, 1.0))

    def _close_blocked(self, pos: Position) -> bool:
        i = self._bar()
        book5 = self._book(pos.symbol, 2)
        if book5 is not None and close_blocked_5m(
            pos.side,
            self._bar_val(book5, "fast_close", i),
            self._bar_val(book5, "fast_close", i - 10),
        ):
            return True
        if book5 is not None and close_blocked_5m_cci(
            pos.side,
            self._bar_val(book5, "fast_cci30", i),
            self._bar_val(book5, "fast_cci30", i - 5),
            self._bar_val(book5, "fast_cci100", i),
            self._bar_val(book5, "fast_cci100", i - 5),
        ):
            return True
        return False

    def _lock9_fires(self) -> bool:
        """Set 2 FAST 5m CCI 30 and 100 vs SMA(1)+2 and ±100."""
        i = self._bar()
        for symbol in self.symbols:
            book5 = self._book(symbol, 2)
            if book5 is None:
                continue
            if wait_blocked_5m_cci(
                self._bar_val(book5, "fast_cci30", i),
                self._bar_val(book5, "fast_cci30", i - 10),
                self._bar_val(book5, "fast_cci100", i),
                self._bar_val(book5, "fast_cci100", i - 10),
            ):
                return True
        return False

    def _lock10_fires(self) -> bool:
        """Set 1 FAST 1m CCI 30 and 100 vs SMA(1)+2. No level. Above only."""
        i = self._bar()
        for symbol in self.symbols:
            book1 = self._book(symbol, 1)
            if book1 is None:
                continue
            if wait_blocked_1m_cci(
                self._bar_val(book1, "fast_cci30", i),
                self._bar_val(book1, "fast_cci30", i - 2),
                self._bar_val(book1, "fast_cci100", i),
                self._bar_val(book1, "fast_cci100", i - 2),
            ):
                return True
        return False

    def _lock11_fires(self) -> bool:
        """Set 3 FAST 15m CCI 30 and 100 vs SMA(1)+2 and +50. Above only."""
        i = self._bar()
        for symbol in self.symbols:
            book15 = self._book(symbol, 3)
            if book15 is None:
                continue
            if wait_blocked_15m_cci(
                self._bar_val(book15, "fast_cci30", i),
                self._bar_val(book15, "fast_cci30", i - 30),
                self._bar_val(book15, "fast_cci100", i),
                self._bar_val(book15, "fast_cci100", i - 30),
            ):
                return True
        return False

    def _wait_lock_fires(self) -> bool:
        return self._lock9_fires() or self._lock10_fires() or self._lock11_fires()

    def mask(self) -> np.ndarray:
        m = np.zeros(self.n_actions, dtype=np.bool_)
        m[WAIT] = True
        if self.positions and not any(self._close_blocked(p) for p in self.positions):
            m[CLOSE_ALL] = True
        have = {p.symbol for p in self.positions}
        for i, symbol in enumerate(self.symbols):
            if symbol in have and not any(
                self._close_blocked(p) for p in self.positions if p.symbol == symbol
            ):
                m[2 + i] = True
        if self._in_session() and len(self.positions) < MAX_POSITIONS:
            have_pos = {(p.symbol, p.set_id, p.side): p for p in self.positions}
            for a in range(self.open_start, self.n_actions):
                spec = self.decode(a)
                existing = have_pos.get((spec["symbol"], spec["set_id"], spec["side"]))
                if existing is not None and (len(existing.slices) >= 2 or not self._is_winner(existing)):
                    continue
                b = self._book(spec["symbol"], spec["set_id"])
                i = self._bar()
                if b is None or not b["ready"][i]:
                    continue
                if self.one_size and abs(float(spec["frac"]) - 1.0) > 1e-9:
                    continue
                if spec["side"] > 0 and b["buy_ok"][i]:
                    m[a] = True
                if spec["side"] < 0 and b["sell_ok"][i]:
                    m[a] = True
        return apply_lock9_wait(m, self._wait_lock_fires())

    def _cci_eye(self, value) -> float:
        if value is None or not np.isfinite(value):
            return 0.0
        return float(np.tanh(float(value) / 100.0))

    def _line_eye(self, close, line) -> float:
        if close is None or line is None or not np.isfinite(close) or not np.isfinite(line):
            return 0.0
        px = abs(float(close))
        return float(np.tanh((float(close) - float(line)) / max(px * 0.001, 1e-9)))

    def _bar_val(self, book: dict, key: str, i: int):
        arr = book.get(key)
        if arr is None or i < 0 or i >= len(arr):
            return np.nan
        return arr[i]

    def _sma1_going(self, book: dict, key: str, i: int, tf_bars: int, shift: int, up: bool) -> bool:
        now = self._bar_val(book, key, i)
        ago = self._bar_val(book, key, i - tf_bars * shift)
        if not (np.isfinite(now) and np.isfinite(ago)):
            return False
        return bool(now > ago) if up else bool(now < ago)

    def _close_5m_penalty(self, pos: Position) -> float:
        """5m close slap, plus a louder one if 15m agrees."""
        book5 = self._book(pos.symbol, 2)
        if book5 is None:
            return 0.0
        book15 = self._book(pos.symbol, 1)
        i = self._bar()
        up = pos.side > 0
        extra = 0.0
        if self._sma1_going(book5, "fast_close", i, 5, 1, up):
            extra -= float(self.rw.get("close_5m_sma1_penalty", 8.0))
        if self._sma1_going(book5, "fast_close", i, 5, 4, up):
            extra -= float(self.rw.get("close_5m_sma4_penalty", 2.0))
        if book15 is not None:
            if (
                self._sma1_going(book5, "fast_close", i, 5, 1, up)
                and self._sma1_going(book15, "mid_close", i, 15, 1, up)
            ):
                extra -= float(self.rw.get("close_5m15m_sma1_penalty", 80.0))
            if (
                self._sma1_going(book5, "fast_close", i, 5, 4, up)
                and self._sma1_going(book15, "mid_close", i, 15, 4, up)
            ):
                extra -= float(self.rw.get("close_5m15m_sma4_penalty", 20.0))
        return extra

    def _layer_eyes(self, book: dict, layer: str, i: int) -> list[float]:
        close = self._bar_val(book, f"{layer}_close", i)
        return [
            self._cci_eye(self._bar_val(book, f"{layer}_cci10", i)),
            self._cci_eye(self._bar_val(book, f"{layer}_cci100", i)),
            self._cci_eye(self._bar_val(book, f"{layer}_cci10_sma", i)),
            self._cci_eye(self._bar_val(book, f"{layer}_cci100_sma", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_bb20_mid", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_bb200_mid", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_high_sma", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_low_sma", i)),
        ]

    def _cci_diff_eye(self, value, line) -> float:
        if value is None or line is None or not np.isfinite(value) or not np.isfinite(line):
            return 0.0
        return self._cci_eye(float(value) - float(line))

    def _span_delta(self, now, ago) -> float:
        if now is None or ago is None or not np.isfinite(now) or not np.isfinite(ago):
            return 0.0
        return float(np.tanh(float(now) - float(ago)))

    def _bb_width(self, book: dict, layer: str, i: int):
        left = self._bar_val(book, f"{layer}_bb20_mid", i)
        right = self._bar_val(book, f"{layer}_bb200_mid", i)
        if not (np.isfinite(left) and np.isfinite(right)):
            return np.nan
        close = self._bar_val(book, f"{layer}_close", i)
        px = abs(float(close)) if np.isfinite(close) else 1.0
        return abs(float(right) - float(left)) / max(px * 0.001, 1e-9)

    def _cci_span(self, book: dict, layer: str, i: int):
        fast = self._bar_val(book, f"{layer}_cci10", i)
        slow = self._bar_val(book, f"{layer}_cci100", i)
        if not (np.isfinite(fast) and np.isfinite(slow)):
            return np.nan
        return abs(float(fast) - float(slow)) / 100.0

    def _book_block(self) -> list[float]:
        goal_pct, risk_pct = self._money_pcts()
        minutes = max(self.t_end - self.t, 0)
        added = 1.0 if any(pos.added for pos in self.positions) else 0.0
        return [
            float(goal_pct),
            float(risk_pct),
            self._goal_frac(),
            self._risk_frac(),
            minutes / 480.0,
            self._unrealized() / max(self.initial, 1e-9),
            len(self.positions) / MAX_POSITIONS,
            added,
        ]

    def _five_m_eyes(self, symbol: str, i: int) -> list[float]:
        book = self._book(symbol, 2)
        if book is None:
            return [0.0] * OBS_5M
        close = self._bar_val(book, "fast_close", i)
        c30 = self._bar_val(book, "fast_cci30", i)
        c100 = self._bar_val(book, "fast_cci100", i)
        return [
            self._line_eye(close, self._bar_val(book, "fast_close", i - 5)),
            self._line_eye(close, self._bar_val(book, "fast_close", i - 10)),
            self._line_eye(close, self._bar_val(book, "fast_close", i - 20)),
            self._cci_eye(self._bar_val(book, "fast_cci10", i)),
            self._cci_diff_eye(self._bar_val(book, "fast_cci10", i), self._bar_val(book, "fast_cci10_sma", i)),
            self._cci_eye(c30),
            self._cci_diff_eye(c30, self._bar_val(book, "fast_cci30", i - 5)),
            self._cci_eye(c100),
            self._cci_diff_eye(c100, self._bar_val(book, "fast_cci100", i - 5)),
            self._cci_diff_eye(c100, self._bar_val(book, "fast_cci100_sma", i)),
        ]

    def _tf_think_eyes(self, book: dict, layer: str, i: int, tf_bars: int) -> list[float]:
        close = self._bar_val(book, f"{layer}_close", i)
        c10 = self._bar_val(book, f"{layer}_cci10", i)
        c100 = self._bar_val(book, f"{layer}_cci100", i)
        prev = i - tf_bars
        return [
            self._line_eye(close, self._bar_val(book, f"{layer}_bb20_mid", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_bb200_mid", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_high_sma", i)),
            self._line_eye(close, self._bar_val(book, f"{layer}_low_sma", i)),
            self._cci_eye(c10),
            self._cci_eye(c100),
            self._cci_diff_eye(c10, self._bar_val(book, f"{layer}_cci10_sma", i)),
            self._cci_diff_eye(c100, self._bar_val(book, f"{layer}_cci100_sma", i)),
            self._span_delta(self._bb_width(book, layer, i), self._bb_width(book, layer, prev)),
            self._span_delta(self._cci_span(book, layer, i), self._cci_span(book, layer, prev)),
        ]

    def _tf_side(self, book: dict, layer: str, i: int) -> float:
        close = self._bar_val(book, f"{layer}_close", i)
        mid200 = self._bar_val(book, f"{layer}_bb200_mid", i)
        mid20 = self._bar_val(book, f"{layer}_bb20_mid", i)
        loc = np.nan
        if np.isfinite(close) and np.isfinite(mid200):
            loc = float(close) - float(mid200)
        elif np.isfinite(close) and np.isfinite(mid20):
            loc = float(close) - float(mid20)
        loc_side = 0.0
        if np.isfinite(loc) and loc != 0.0:
            loc_side = 1.0 if loc > 0.0 else -1.0
        c10 = self._bar_val(book, f"{layer}_cci10", i)
        c100 = self._bar_val(book, f"{layer}_cci100", i)
        cci_side = 0.0
        if np.isfinite(c10) and np.isfinite(c100):
            if c10 > 0.0 and c100 > 0.0:
                cci_side = 1.0
            elif c10 < 0.0 and c100 < 0.0:
                cci_side = -1.0
        if loc_side != 0.0 and cci_side != 0.0 and loc_side != cci_side:
            return 0.0
        return loc_side if loc_side != 0.0 else cci_side

    def _tf_deep(self, book: dict, layer: str, i: int) -> bool:
        close = self._bar_val(book, f"{layer}_close", i)
        mid200 = self._bar_val(book, f"{layer}_bb200_mid", i)
        far = abs(self._line_eye(close, mid200)) >= 0.50
        c10 = abs(self._cci_eye(self._bar_val(book, f"{layer}_cci10", i)))
        c100 = abs(self._cci_eye(self._bar_val(book, f"{layer}_cci100", i)))
        return bool(far or max(c10, c100) >= 0.76)

    def _set_state(self, book: dict, i: int) -> list[float]:
        out = [0.0, 0.0, 0.0, 0.0]
        watch = self._tf_side(book, "fast", i)
        support = self._tf_side(book, "mid", i)
        slow = self._tf_side(book, "slow", i)
        anchor = slow if slow != 0.0 else support
        if watch == 0.0 or anchor == 0.0:
            return out
        if watch == anchor:
            out[0] = 1.0
            return out
        if support != 0.0 and support == watch and support == -anchor:
            out[3] = 1.0
            return out
        anchor_layer = "slow" if slow != 0.0 else "mid"
        if self._tf_deep(book, anchor_layer, i) and self._tf_deep(book, "fast", i):
            out[2] = 1.0
            return out
        out[1] = 1.0
        return out

    def _set_think_eyes(self, book: dict, set_id: int, i: int) -> list[float]:
        parts: list[float] = []
        for layer in ("fast", "mid", "slow"):
            parts.extend(self._tf_think_eyes(book, layer, i, _tf_bars(set_id, layer)))
        parts.extend(self._set_state(book, i))
        return parts

    def _obs(self) -> np.ndarray:
        tod = 0.0
        if self.t_end > self.t:
            tod = (self.t - self.day_start) / max(self.t_end - self.day_start, 1)
        parts = [
            np.sin(2 * np.pi * tod),
            np.cos(2 * np.pi * tod),
            self._goal_frac(),
            self._risk_used(),
            self.goal_streak / 10.0,
            self.win_streak / 8.0,
            len(self.positions) / MAX_POSITIONS,
            (self.equity / self.initial) - 1.0,
        ]
        i = self._bar()
        for symbol in self.symbols:
            for set_id in SETS:
                book = self._book(symbol, set_id)
                if book is None:
                    parts.extend([0.0] * OBS_SET_OLD)
                    continue
                parts.append(1.0 if book["buy_ok"][i] else 0.0)
                parts.append(1.0 if book["sell_ok"][i] else 0.0)
                for layer in ("fast", "mid", "slow"):
                    parts.extend(self._layer_eyes(book, layer, i))
        parts.extend(self._book_block())
        for symbol in self.symbols:
            parts.extend(self._five_m_eyes(symbol, i))
        for symbol in self.symbols:
            for set_id in SETS:
                book = self._book(symbol, set_id)
                if book is None:
                    parts.extend([0.0] * OBS_SET_NEW)
                    continue
                parts.extend(self._set_think_eyes(book, set_id, i))
        return np.nan_to_num(np.array(parts, dtype=np.float32), nan=0.0)

    def reset_day(self, day_i: int) -> tuple[np.ndarray, np.ndarray]:
        self.day_i = int(day_i)
        _day, start, end = self.days[self.day_i]
        self.day_start = start
        self.t = start
        self.t_end = end
        self.equity = self.initial
        self.day = DayState(start_equity=self.equity)
        self.positions = []
        self._sync_rewards()
        self.prev_goal_frac = 0.0
        self.wins = 0
        self.closed = 0
        self.last_win_rate = 0.0
        return self._obs(), self.mask()

    def _extras(self, when: str) -> float:
        total = 0.0
        for item in self.rw.get("extras", []):
            if item.get("when") == when:
                total += float(item.get("amount", 0.0))
        return total

    def _win_rate(self) -> float:
        if self.closed <= 0:
            return 0.0
        return self.wins / self.closed

    def _close_one(self, pos: Position, price: float, chosen: bool = False) -> float:
        pnl = pnl_dollars(pos.symbol, pos.lots, pos.entry, price, pos.side)
        pnl -= cost_dollars(pos.symbol, pos.lots)
        extra = 0.0
        if chosen:
            extra += self._close_5m_penalty(pos)
        self.closed += 1
        self.day.closed_trades.append(
            {
                "symbol": pos.symbol,
                "set": int(pos.set_id),
                "side": "buy" if pos.side > 0 else "sell",
                "session": pos.session,
                "hour": int(pos.hour),
                "lots": round(float(pos.lots), 4),
                "pnl": round(float(pnl), 4),
            }
        )
        if pnl > 0:
            self.wins += 1
            self.day.closed_green = True
            n = int(self.day.green_n)
            avg = self.day.green_pnl_sum / n if n else None
            if avg is not None and pnl > avg:
                pay = 0.0
                if pos.mask_open:
                    pay += float(self.rw.get("mask_green_bonus", 80.0))
                if pos.side > 0 and self._cci30_extreme(pos.symbol, True):
                    pay += float(self.rw.get("cci_extreme_win_bonus", 8.0))
                if pos.side < 0 and self._cci30_extreme(pos.symbol, False):
                    pay += float(self.rw.get("cci_extreme_win_bonus", 8.0))
                if self.simple_learn:
                    self._step_bonus += pay
                else:
                    extra += pay
            self.day.green_pnl_sum += pnl
            self.day.green_n = n + 1
            if not self.simple_learn:
                extra += float(self.rw.get("close_profit_point", 1.0))
                if self._in_overlap():
                    extra += float(self.rw.get("overlap_win_bonus", 0.35))
                    extra += self._extras("overlap_win")
        if not self.simple_learn:
            if pnl > 0:
                extra += self._extras("trade_win")
                need = float(self.rw.get("fat_close_frac", 0.20)) * max(self.goal_cash, 1e-9)
                if pnl >= need:
                    extra += float(self.rw.get("fat_close_bonus", 1.50))
                    extra += self._extras("fat_close")
            else:
                extra += self._extras("trade_loss")
            wr = self._win_rate()
            if self.closed >= 2 and wr > self.last_win_rate + 1e-9:
                extra += self.rw["win_rate_improve_bonus"] * (wr - self.last_win_rate) * 10.0
                extra += self._extras("win_rate_up")
            self.last_win_rate = wr
            if pnl > 0:
                if pos.side > 0:
                    if pos.max_cci >= self.rw["cci_bonus_high"]:
                        extra += self.rw["cci_bonus_big"]
                    elif pos.max_cci >= self.rw["cci_bonus_level"]:
                        extra += self.rw["cci_bonus_small"]
                else:
                    if pos.min_cci <= -self.rw["cci_bonus_high"]:
                        extra += self.rw["cci_bonus_big"]
                    elif pos.min_cci <= -self.rw["cci_bonus_level"]:
                        extra += self.rw["cci_bonus_small"]
                if self.last_win is None or pnl > self.last_win:
                    self.win_streak += 1
                    extra += self.rw["win_improve_bonus"] * self.win_streak
                    self.last_win = pnl
                else:
                    self.win_streak = 0
                    self.last_win = pnl
            else:
                self.win_streak = 0
                self.last_win = None
        elif pnl > 0:
            self.last_win = pnl
        else:
            self.last_win = None
            self.win_streak = 0
        self.day.daily_pnl += pnl
        self.equity += pnl
        return extra

    def _close_many(self, keep: callable | None = None, chosen: bool = False) -> float:
        extra = 0.0
        stay = []
        for pos in self.positions:
            if keep is not None and keep(pos):
                stay.append(pos)
                continue
            px = self._price(pos.symbol)
            if not np.isfinite(px):
                stay.append(pos)
                continue
            extra += self._close_one(pos, px, chosen=chosen)
        self.positions = stay
        return extra

    def _cut_trade_risk(self) -> float:
        """Auto-close a door that ate 10% of the day's risk."""
        extra = 0.0
        lim = -0.10 * self.risk_cash
        bite = float(self.rw.get("trade_risk_cut_penalty", 10.0))
        stay = []
        for pos in self.positions:
            if self._pos_pnl(pos) > lim:
                stay.append(pos)
                continue
            px = self._price(pos.symbol)
            if not np.isfinite(px):
                stay.append(pos)
                continue
            extra += self._close_one(pos, px, chosen=False)
            extra -= bite
        self.positions = stay
        return extra

    def _open(self, spec: dict) -> float:
        px = self._price(spec["symbol"])
        if not np.isfinite(px):
            return 0.0
        for pos in self.positions:
            if pos.symbol != spec["symbol"] or pos.set_id != spec["set_id"] or pos.side != spec["side"]:
                continue
            if len(pos.slices) >= 2 or not self._is_winner(pos):
                return 0.0
            lots = lots_for_frac(spec["symbol"], px, self.equity, spec["frac"])
            self.day.lots_today.append(lots)
            pos.slices.append({"lots": lots, "entry": px})
            mid = (pos.entry * pos.lots + px * lots) / (pos.lots + lots)
            pos.lots += lots
            pos.entry = mid
            pos.added = True
            masked = self._door_mask_on(spec["symbol"], spec["set_id"])
            pos.mask_open = pos.mask_open or masked
            extra = 0.0
            if not masked:
                extra -= float(self.rw.get("no_mask_open_penalty", 2.0))
            fee = cost_dollars(spec["symbol"], lots)
            self.equity -= fee
            self.day.daily_pnl -= fee
            return extra
        lots = lots_for_frac(spec["symbol"], px, self.equity, spec["frac"])
        self.day.lots_today.append(lots)
        extra = 0.0
        if not self._in_session():
            extra -= float(self.rw.get("off_session_open_penalty", 0.08))
            extra += self._extras("off_session_open")
        masked = self._door_mask_on(spec["symbol"], spec["set_id"])
        if not masked:
            extra -= float(self.rw.get("no_mask_open_penalty", 2.0))
        pos = Position(
            spec["symbol"],
            spec["set_id"],
            spec["side"],
            lots,
            px,
            session=self._session_name(),
            hour=self._hour(),
            mask_open=masked,
        )
        self._mark_cci(pos)
        self.positions.append(pos)
        fee = cost_dollars(spec["symbol"], lots)
        self.equity -= fee
        self.day.daily_pnl -= fee
        return extra

    def _cci30_extreme(self, symbol: str, up: bool) -> bool:
        """CCI 30 and 100 both beyond ±50 on 1m and 15m."""
        book = self._book(symbol, 1)
        if book is None:
            return False
        i = self._bar()
        pairs = (("fast_cci30", "fast_cci100"), ("mid_cci30", "mid_cci100"))
        for a_key, b_key in pairs:
            a = self._bar_val(book, a_key, i)
            b = self._bar_val(book, b_key, i)
            if not (np.isfinite(a) and np.isfinite(b)):
                return False
            if up:
                if not (a > 50.0 and b > 50.0):
                    return False
            elif not (a < -50.0 and b < -50.0):
                return False
        return True

    def _door_mask_on(self, symbol: str, set_id: int) -> bool:
        """True if this set has a lock shutting buy or sell right now."""
        book = self._book(symbol, set_id)
        if book is None:
            return False
        i = self._bar()
        if not book["ready"][i]:
            return False
        return (not bool(book["buy_ok"][i])) or (not bool(book["sell_ok"][i]))

    def _block_count(self) -> int:
        """How many buy/sell doors are shut on this bar."""
        i = self._bar()
        n = 0
        for symbol in self.symbols:
            for set_id in SETS:
                book = self._book(symbol, set_id)
                if book is None or not book["ready"][i]:
                    continue
                if not book["buy_ok"][i]:
                    n += 1
                if not book["sell_ok"][i]:
                    n += 1
        return n

    def step(self, action: int) -> tuple[np.ndarray, float, bool, dict]:
        self._sync_rewards()
        m = self.mask()
        if action < 0 or action >= self.n_actions or not m[action]:
            action = WAIT
        extra = 0.0
        self._step_bonus = 0.0
        self.day.closed_green = False
        extra += self._flatten_against_masks()
        spec = self.decode(action)
        if spec["kind"] == "close_all":
            extra += self._close_many(chosen=True)
        elif spec["kind"] == "close_symbol":
            extra += self._close_many(keep=lambda p, s=spec["symbol"]: p.symbol != s, chosen=True)
        elif spec["kind"] == "open":
            extra += self._open(spec)

        extra += self._cut_trade_risk()

        for pos in self.positions:
            self._mark_cci(pos)
            if pos.added and not pos.add_paid and self._all_slices_green(pos):
                if not self.simple_learn:
                    extra += float(self.rw.get("add_to_winner_bonus", 40.0))
                pos.add_paid = True

        marked = self.day.daily_pnl + self._unrealized()
        self.day.worst_pnl = min(self.day.worst_pnl, marked)
        if marked >= self.goal_cash and not self.day.target_paid:
            self.day.target_paid = True
            self.day.goal_hit = True
            if not self.simple_learn:
                extra += self.rw["target_complete_bonus"]
                extra += self._extras("target_hit")
        if marked <= -self.risk_cash and not self.day.risk_paid:
            self.day.risk_paid = True
            self.day.breached = True
            extra -= self.rw["breach_penalty"]
            if not self.simple_learn:
                extra += self._extras("risk_hit")

        if (
            not self.simple_learn
            and self._in_session()
            and not (self._any_open_profit() or self.day.closed_green)
        ):
            chance = float(self.rw.get("idle_multi_block_chance", 0.60))
            if chance > 0 and float(self.rng.random()) < chance:
                extra -= float(self.rw.get("idle_multi_block_penalty", 0.40))
                extra += self._extras("idle_multi_block")

        goal_frac = self._goal_frac()
        reward = (goal_frac - self.prev_goal_frac) + extra
        self.prev_goal_frac = goal_frac

        self.t += 1
        stop_target = (self.stop_day_on_lines or self.rw.get("stop_on_target", 0.0) > 0.5) and self.day.target_paid
        stop_risk = (self.stop_day_on_lines or self.rw.get("stop_on_risk", 0.0) > 0.5) and self.day.risk_paid
        done = self.t >= self.t_end or stop_target or stop_risk
        if done:
            extra_end = self._close_many()
            if not self.simple_learn:
                extra_end += self._extras("eod")
            if not self.day.lots_today:
                extra_end -= float(self.rw.get("no_trade_penalty", 0.0))
            goal_frac = self._goal_frac()
            reward += (goal_frac - self.prev_goal_frac) + extra_end
            self.prev_goal_frac = goal_frac
            finished_goal = self.day.daily_pnl >= self.goal_cash or self.day.target_paid
            self.day.goal_hit = finished_goal and not self.day.breached
            if self.day.goal_hit:
                reward += float(self.rw.get("day_pass_bonus", 1000.0))
            if not self.simple_learn:
                past_avg = self.lot_sum / self.lot_n if self.lot_n > 0 else 0.0
                day_max = max(self.day.lots_today) if self.day.lots_today else 0.0
                if finished_goal and past_avg > 0 and day_max >= 2.0 * past_avg:
                    reward += self.rw.get("double_lot_win_bonus", 0.0)
                    reward += self._extras("double_lot_win")
                half_line = -0.5 * self.risk_cash
                if self.day.worst_pnl > half_line:
                    reward += self.rw.get("half_risk_bonus", 0.0)
                    reward += self._extras("half_risk")
            for lot in self.day.lots_today:
                self.lot_sum += lot
                self.lot_n += 1
            if finished_goal:
                if not self.simple_learn:
                    reward += self._extras("eod_goal")
                    reward += self.rw["goal_streak_bonus"] * (self.goal_streak + 1)
                self.goal_streak += 1
            else:
                self.goal_streak = 0

        marked = self.day.daily_pnl + self._unrealized()
        bars = max(self.t_end - self.day_start, 1)
        info = {
            "day": str(self.days[self.day_i][0]),
            "goal_pct": 100.0 * (self.day.daily_pnl / self.initial),
            "marked_pct": 100.0 * marked / self.initial,
            "goal_frac": marked / self.goal_cash,
            "risk_frac": min(1.0, max(0.0, -min(0.0, marked) / self.risk_cash)),
            "breached": self.day.breached,
            "goal_hit": bool(self.day.goal_hit or self.day.target_paid) and not self.day.breached,
            "goal_line_pct": 100.0 * self.goal_cash / self.initial,
            "risk_line_pct": 100.0 * self.risk_cash / self.initial,
            "goal_streak": self.goal_streak,
            "win_streak": self.win_streak,
            "win_rate": self._win_rate(),
            "day_trade_wins": int(self.wins),
            "day_trade_n": int(self.closed),
            "n_pos": len(self.positions),
            "n_trades": len(self.day.lots_today),
            "equity": self.equity + self._unrealized(),
            "action": action,
            "bar": min(max(self.t - self.day_start, 0), bars),
            "bars": bars,
            "trades": [
                {
                    "symbol": p.symbol,
                    "set": p.set_id,
                    "side": "buy" if p.side > 0 else "sell",
                    "lots": round(p.lots, 3),
                }
                for p in self.positions
            ],
            "closed_trades": list(self.day.closed_trades),
            "max_dd": float(self.day.worst_pnl),
            "step_bonus": float(self._step_bonus),
        }
        return self._obs(), float(reward), done, info
