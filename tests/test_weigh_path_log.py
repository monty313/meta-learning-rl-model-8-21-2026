"""Write-only Watch-vs-Anchor path log on weigh.csv. Not a lock. Not credit."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from rl.config import LADDER_GOAL_PCT, LADDER_RISK_START, SETS
from rl.goal_env import (
    CLOSE_ALL,
    OBS_SET_NEW,
    OBS_STATE,
    WAIT,
    GoalPortfolioEnv,
    obs_size_for,
)
from run_goal import (
    WEIGH_FIELDS,
    _camera_layout,
    weigh_and_cut_loser,
)


class _Tick:
    def __init__(self, hour: int = 10) -> None:
        self.hour = hour


def _blank_book(n: int, fill: float = np.nan) -> dict[str, np.ndarray]:
    book: dict[str, np.ndarray] = {
        "buy_ok": np.ones(n, dtype=np.bool_),
        "sell_ok": np.ones(n, dtype=np.bool_),
        "ready": np.ones(n, dtype=np.bool_),
    }
    for layer in ("fast", "mid", "slow"):
        for col in (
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
        ):
            book[f"{layer}_{col}"] = np.full(n, fill, dtype=np.float32)
    return book


def _fake_universe(n: int = 80, fill: float = np.nan) -> dict:
    master = [_Tick(10) for _ in range(n)]
    dates = np.array([object()] * n)
    dates[:] = "2024-01-02"
    books = {"US30": {set_id: _blank_book(n, fill=fill) for set_id in SETS}}
    return {"symbols": ["US30"], "master": master, "dates": dates, "books": books}


ALIGN = (1.0, 0.0, 0.0, 0.0)
AGAINST = (0.0, 1.0, 0.0, 0.0)


def _paint(env: GoalPortfolioEnv, set_id: int, bar_i: int, kind: str) -> None:
    """Drive env._set_state via book series. Do not poke obs one-hots."""
    book = env.books["US30"][set_id]
    if kind == "ALIGN":
        for layer in ("fast", "mid", "slow"):
            book[f"{layer}_close"][bar_i] = 100.01
            book[f"{layer}_bb200_mid"][bar_i] = 100.0
            book[f"{layer}_bb20_mid"][bar_i] = 100.0
            book[f"{layer}_cci10"][bar_i] = 20.0
            book[f"{layer}_cci100"][bar_i] = 15.0
        return
    if kind == "AGAINST":
        for layer in ("mid", "slow"):
            book[f"{layer}_close"][bar_i] = 100.01
            book[f"{layer}_bb200_mid"][bar_i] = 100.0
            book[f"{layer}_bb20_mid"][bar_i] = 100.0
            book[f"{layer}_cci10"][bar_i] = 20.0
            book[f"{layer}_cci100"][bar_i] = 15.0
        book["fast_close"][bar_i] = 99.99
        book["fast_bb200_mid"][bar_i] = 100.0
        book["fast_bb20_mid"][bar_i] = 100.0
        book["fast_cci10"][bar_i] = -20.0
        book["fast_cci100"][bar_i] = -15.0
        return
    for layer in ("fast", "mid", "slow"):
        for col in ("close", "bb200_mid", "bb20_mid", "cci10", "cci100"):
            book[f"{layer}_{col}"][bar_i] = np.nan


def _open_action(env: GoalPortfolioEnv, set_id: int = 1, side: int = 1) -> int:
    for action in range(env.n_actions):
        spec = env.decode(action)
        if (
            spec.get("kind") == "open"
            and int(spec.get("set_id", 0)) == set_id
            and int(spec.get("side", 0)) == side
        ):
            return action
    raise AssertionError("no open action")


def _obs_with_state(env: GoalPortfolioEnv, set_id: int, bits: tuple[float, ...]) -> np.ndarray:
    vec = np.zeros(env.obs_size, dtype=np.float64)
    lay = _camera_layout(env.n_symbols, env.n_sets)
    set_i = list(SETS).index(int(set_id))
    start = lay["think"] + set_i * OBS_SET_NEW
    vec[start + (OBS_SET_NEW - OBS_STATE) : start + OBS_SET_NEW] = bits
    return vec


def _step(env: GoalPortfolioEnv, obs, action: int, reward: float = 0.0) -> dict:
    return {
        "obs": obs,
        "mask": np.ones(env.n_actions, dtype=bool),
        "action": action,
        "reward": reward,
    }


class WeighPathLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.env = GoalPortfolioEnv(_fake_universe())
        self.env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
        self.open_buy = _open_action(self.env, set_id=1, side=1)

    def test_against_then_align_path(self) -> None:
        _paint(self.env, 1, 0, "AGAINST")
        _paint(self.env, 1, 1, "AGAINST")
        _paint(self.env, 1, 2, "ALIGN")
        _paint(self.env, 1, 3, "ALIGN")
        lie = _obs_with_state(self.env, 1, ALIGN)
        batch = [
            _step(self.env, lie, self.open_buy),
            _step(self.env, lie, WAIT),
            _step(self.env, lie, WAIT),
            _step(self.env, lie, CLOSE_ALL),
        ]
        closed = [{"symbol": "US30", "set": 1, "side": "buy", "pnl": 1.25}]
        _stamp, rows = weigh_and_cut_loser(self.env, batch, closed, day_i=0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state_against"], 1)
        self.assertEqual(rows[0]["state_align"], 0)
        self.assertEqual(rows[0]["against_then_align"], 1)
        self.assertGreater(int(rows[0]["bars_against"]), 0)
        self.assertEqual(int(rows[0]["bars_against"]), 2)

    def test_align_the_whole_way(self) -> None:
        _paint(self.env, 1, 0, "ALIGN")
        _paint(self.env, 1, 1, "ALIGN")
        _paint(self.env, 1, 2, "ALIGN")
        lie = _obs_with_state(self.env, 1, AGAINST)
        batch = [
            _step(self.env, lie, self.open_buy),
            _step(self.env, lie, WAIT),
            _step(self.env, lie, CLOSE_ALL),
        ]
        _stamp, rows = weigh_and_cut_loser(self.env, batch, [], day_i=0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state_align"], 1)
        self.assertEqual(rows[0]["against_then_align"], 0)
        self.assertEqual(rows[0]["bars_against"], 0)

    def test_missing_state_does_not_crash(self) -> None:
        short = np.zeros(112, dtype=np.float64)
        batch = [
            _step(self.env, short, self.open_buy),
            _step(self.env, None, WAIT),
            {"obs": None, "mask": None, "action": CLOSE_ALL, "reward": 0.0},
        ]
        _stamp, rows = weigh_and_cut_loser(self.env, batch, [], day_i=99)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state_align"], "")
        self.assertEqual(rows[0]["state_against"], "")
        self.assertEqual(rows[0]["against_then_align"], "")
        self.assertEqual(rows[0]["bars_against"], "")

    def test_path_stops_at_close(self) -> None:
        _paint(self.env, 1, 0, "AGAINST")
        _paint(self.env, 1, 1, "ALIGN")
        _paint(self.env, 1, 2, "AGAINST")
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), self.open_buy),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), CLOSE_ALL),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), WAIT),
        ]
        _stamp, rows = weigh_and_cut_loser(self.env, batch, [], day_i=0)
        self.assertEqual(rows[0]["against_then_align"], 1)
        self.assertEqual(rows[0]["bars_against"], 1)

    def test_mask_and_obs_dim_unchanged(self) -> None:
        obs, mask = self.env.reset_day(0)
        before = np.array(mask, copy=True)
        legal_before = {i for i, ok in enumerate(before) if ok}
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, AGAINST), self.open_buy),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), CLOSE_ALL),
        ]
        weigh_and_cut_loser(self.env, batch, [])
        after = self.env.mask()
        self.assertTrue(np.array_equal(before, after))
        self.assertEqual({i for i, ok in enumerate(after) if ok}, legal_before)
        self.assertEqual(self.env.obs_size, 266)
        self.assertEqual(obs_size_for(1, 4), 266)
        self.assertEqual(obs.shape, (266,))
        self.assertNotIn("against_then_align", dir(self.env))
        self.assertEqual(
            WEIGH_FIELDS[-2:],
            ["against_then_align", "bars_against"],
        )
        self.assertIn("state_against", WEIGH_FIELDS)
        self.assertIn("closed_pnl", WEIGH_FIELDS)
        self.assertNotIn("wait_door", WEIGH_FIELDS)

    def test_does_not_write_reward(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), self.open_buy, reward=3.0),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), CLOSE_ALL, reward=4.0),
        ]
        weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(batch[0]["reward"], 3.0)
        self.assertEqual(batch[1]["reward"], 4.0)

    def test_weigh_fields_are_optional_on_old_rows(self) -> None:
        from run_goal import _widen_csv

        old_fields = [
            "epoch",
            "day",
            "set",
            "side",
            "state_align",
            "state_against",
            "state_deep",
            "state_flip",
            "closed_pnl",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weigh.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=old_fields)
                writer.writeheader()
                writer.writerow(
                    {
                        "epoch": 47,
                        "day": "2024-01-02",
                        "set": 1,
                        "side": "buy",
                        "state_align": 1,
                        "state_against": 0,
                        "state_deep": 0,
                        "state_flip": 0,
                        "closed_pnl": 0.5,
                    }
                )
            _widen_csv(path, WEIGH_FIELDS)
            with path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(list(rows[0].keys()), WEIGH_FIELDS)
            self.assertEqual(rows[0]["closed_pnl"], "0.5")
            self.assertEqual(rows[0]["against_then_align"], "")
            self.assertEqual(rows[0]["bars_against"], "")


if __name__ == "__main__":
    unittest.main()
