"""Log-only wait-day split on weigh.csv. Not a lock. Not credit. Not G_t."""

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
    LEARN_FIELDS,
    WEIGH_FIELDS,
    _camera_layout,
    _widen_csv,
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
DEEP = (0.0, 0.0, 1.0, 0.0)
FLIP = (0.0, 0.0, 0.0, 1.0)
UNNAMED = (0.0, 0.0, 0.0, 0.0)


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


def _obs_with_state(
    env: GoalPortfolioEnv, set_id: int, bits: tuple[float, ...], symbol_i: int = 0
) -> np.ndarray:
    vec = np.zeros(env.obs_size, dtype=np.float64)
    lay = _camera_layout(env.n_symbols, env.n_sets)
    set_i = list(SETS).index(int(set_id))
    start = lay["think"] + (symbol_i * env.n_sets + set_i) * OBS_SET_NEW
    vec[start + (OBS_SET_NEW - OBS_STATE) : start + OBS_SET_NEW] = bits
    return vec


def _step(env: GoalPortfolioEnv, obs, action: int, reward: float = 0.0) -> dict:
    return {
        "obs": obs,
        "mask": np.ones(env.n_actions, dtype=bool),
        "action": action,
        "reward": reward,
    }


class WeighWaitDoorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.env = GoalPortfolioEnv(_fake_universe())
        self.env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
        self.open_buy = _open_action(self.env, set_id=1, side=1)

    def test_no_door_wait_day(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT),
            _step(self.env, _obs_with_state(self.env, 2, AGAINST), WAIT),
            _step(self.env, _obs_with_state(self.env, 3, DEEP), WAIT),
            _step(self.env, _obs_with_state(self.env, 4, FLIP), WAIT),
        ]
        stamp, rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(stamp["weigh_align"], 0)
        self.assertEqual(stamp["wait_door"], "no-door")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["side"], "wait")
        self.assertEqual(rows[0]["wait_door"], "no-door")
        self.assertEqual(rows[0]["state_align"], "")
        self.assertEqual(rows[0]["closed_pnl"], "")

    def test_refused_door_wait_day(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT),
            _step(self.env, _obs_with_state(self.env, 2, ALIGN), WAIT),
            _step(self.env, _obs_with_state(self.env, 1, AGAINST), WAIT),
        ]
        stamp, rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(stamp["weigh_align"], 0)
        self.assertEqual(stamp["wait_door"], "refused-door")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["side"], "wait")
        self.assertEqual(rows[0]["wait_door"], "refused-door")
        self.assertEqual(rows[0]["state_align"], "")

    def test_align_on_later_set_is_refused_door(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 4, ALIGN), WAIT),
            _step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT),
        ]
        stamp, rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["wait_door"], "refused-door")
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(rows[0]["wait_door"], "refused-door")

    def test_open_day_is_not_a_wait_day(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), WAIT),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), self.open_buy),
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), WAIT),
        ]
        closed = [{"symbol": "US30", "set": 1, "side": "buy", "pnl": 0.5}]
        stamp, rows = weigh_and_cut_loser(self.env, batch, closed)
        self.assertEqual(stamp["weigh_n"], 1)
        self.assertEqual(stamp["weigh_align"], 1)
        self.assertEqual(stamp["wait_door"], "")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["side"], "buy")
        self.assertEqual(rows[0]["state_align"], 1)
        self.assertEqual(rows[0]["wait_door"], "")
        self.assertEqual(rows[0]["closed_pnl"], 0.5)

    def test_pre_camera_wait_day_stays_blank(self) -> None:
        short = np.zeros(112, dtype=np.float64)
        batch = [
            _step(self.env, short, WAIT),
            {"obs": None, "mask": None, "action": WAIT, "reward": 0.0},
        ]
        stamp, rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(stamp["wait_door"], "")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["side"], "wait")
        self.assertEqual(rows[0]["wait_door"], "")
        self.assertEqual(rows[0]["state_align"], "")

    def test_empty_book_wait_day_is_zero_not_a_hit(self) -> None:
        batch = [_step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT)]
        stamp, _rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(stamp["weigh_buy"], 0)
        self.assertEqual(stamp["weigh_sell"], 0)
        self.assertEqual(stamp["wait_door"], "no-door")

    def test_does_not_write_reward(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), WAIT, reward=3.0),
            _step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT, reward=4.0),
        ]
        weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(batch[0]["reward"], 3.0)
        self.assertEqual(batch[1]["reward"], 4.0)

    def test_mask_and_obs_dim_unchanged(self) -> None:
        obs, mask = self.env.reset_day(0)
        before = np.array(mask, copy=True)
        legal_before = {i for i, ok in enumerate(before) if ok}
        batch = [_step(self.env, _obs_with_state(self.env, 1, ALIGN), WAIT)]
        weigh_and_cut_loser(self.env, batch, [])
        after = self.env.mask()
        self.assertTrue(np.array_equal(before, after))
        self.assertEqual({i for i, ok in enumerate(after) if ok}, legal_before)
        self.assertEqual(self.env.obs_size, 266)
        self.assertEqual(obs_size_for(1, 4), 266)
        self.assertEqual(obs.shape, (266,))
        self.assertTrue(bool(before[WAIT]))
        self.assertIn("wait_door", WEIGH_FIELDS)
        self.assertIn("wait_door", LEARN_FIELDS)
        self.assertEqual(WEIGH_FIELDS[-1], "wait_door")

    def test_widen_csv_adds_empty_wait_door(self) -> None:
        old_fields = [name for name in WEIGH_FIELDS if name != "wait_door"]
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
                        "closed_pnl": 1.2,
                    }
                )
            _widen_csv(path, WEIGH_FIELDS)
            with path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(list(rows[0].keys()), WEIGH_FIELDS)
            self.assertEqual(rows[0]["state_align"], "1")
            self.assertEqual(rows[0]["wait_door"], "")
            self.assertEqual(rows[0]["side"], "buy")

    def test_close_without_open_is_still_a_wait_day(self) -> None:
        batch = [
            _step(self.env, _obs_with_state(self.env, 1, ALIGN), CLOSE_ALL),
            _step(self.env, _obs_with_state(self.env, 1, UNNAMED), WAIT),
        ]
        stamp, rows = weigh_and_cut_loser(self.env, batch, [])
        self.assertEqual(stamp["weigh_n"], 0)
        self.assertEqual(stamp["wait_door"], "no-door")
        self.assertEqual(rows[0]["side"], "wait")


if __name__ == "__main__":
    unittest.main()
