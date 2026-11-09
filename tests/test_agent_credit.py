"""Credit: path-weighted closed_trade_pnl. G_t stays cash, not day juice."""

from __future__ import annotations

import unittest

import numpy as np

from rl.agent import (
    MaskedPolicy,
    _GOAL_CASH,
    _OBS_5M,
    _OBS_BOOK,
    _OBS_HEAD,
    _OBS_SET_NEW,
    _OBS_SET_OLD,
    _OBS_STATE,
    _PATH_A,
    _PATH_B_LOSS,
    _PATH_B_WIN,
    _path_against_at_open,
)
from rl.config import SETS, SIZE_FRACS


def _obs_size(n_symbols: int = 1) -> int:
    n_sets = len(SETS)
    return (
        _OBS_HEAD
        + n_symbols * n_sets * _OBS_SET_OLD
        + _OBS_BOOK
        + n_symbols * _OBS_5M
        + n_symbols * n_sets * _OBS_SET_NEW
    )


def _obs(goal_frac: float, *, set_i: int = 0, align: float = 0.0, against: float = 0.0) -> np.ndarray:
    n_symbols, n_sets = 1, len(SETS)
    vec = np.zeros(_obs_size(n_symbols), dtype=np.float64)
    vec[2] = goal_frac
    think = _OBS_HEAD + n_symbols * n_sets * _OBS_SET_OLD + _OBS_BOOK + n_symbols * _OBS_5M
    start = think + set_i * _OBS_SET_NEW
    state = start + _OBS_SET_NEW - _OBS_STATE
    vec[state] = align
    vec[state + 1] = against
    return vec


def _open_action(set_i: int = 0) -> int:
    n_symbols, n_sets, n_sizes = 1, len(SETS), len(SIZE_FRACS)
    open_start = 2 + n_symbols
    raw = ((0 * n_sets + set_i) * 2 + 0) * n_sizes + 0
    return open_start + raw


def _batch(goal0: float, goal1: float, *, align: float, against: float) -> list[dict]:
    open_obs = _obs(goal0, align=align, against=against)
    nxt = _obs(goal1)
    return [
        {"obs": open_obs, "action": _open_action(), "mask": np.ones(27, dtype=bool), "value": 0.0, "reward": 999.0},
        {"obs": nxt, "action": 0, "mask": np.ones(27, dtype=bool), "value": 0.0, "reward": 999.0},
    ]


class PathWeightedCreditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = MaskedPolicy(_obs_size(), hidden=8, n_actions=27)

    def test_path_a_align_at_open_is_unboosted(self) -> None:
        batch = _batch(0.0, 0.4, align=1.0, against=0.0)
        self.assertIs(False, _path_against_at_open(batch[0]))
        cash = self.policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(float(cash[0]), 0.4 * _GOAL_CASH * _PATH_A)
        self.assertEqual(_PATH_A, 1.0)

    def test_path_b_win_boosts_cash_climb(self) -> None:
        batch = _batch(0.0, 0.4, align=0.0, against=1.0)
        self.assertIs(True, _path_against_at_open(batch[0]))
        cash = self.policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(float(cash[0]), 0.4 * _GOAL_CASH * _PATH_B_WIN)
        self.assertGreater(_PATH_B_WIN, _PATH_A)

    def test_path_b_loss_is_not_boosted(self) -> None:
        batch = _batch(0.0, -0.4, align=0.0, against=1.0)
        cash = self.policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(float(cash[0]), -0.4 * _GOAL_CASH * _PATH_B_LOSS)
        self.assertEqual(_PATH_B_LOSS, 1.0)

    def test_g_t_ignores_day_reward_lumps(self) -> None:
        batch = _batch(0.0, 0.2, align=1.0, against=0.0)
        rets = self.policy.assign_trade_credit(batch)
        self.assertAlmostEqual(float(rets[0]), 0.2 * _GOAL_CASH)
        self.assertEqual(float(rets[1]), 0.0)
        self.assertNotAlmostEqual(float(rets[0]), 999.0)

    def test_pre_camera_obs_stays_unweighted(self) -> None:
        old = np.zeros(112, dtype=np.float64)
        old[2] = 0.0
        nxt = old.copy()
        nxt[2] = 0.4
        batch = [
            {"obs": old, "action": 3, "mask": np.ones(3, dtype=bool), "value": 0.0, "reward": 0.0},
            {"obs": nxt, "action": 0, "mask": np.ones(3, dtype=bool), "value": 0.0, "reward": 0.0},
        ]
        cash = self.policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(float(cash[0]), 0.4 * _GOAL_CASH)


if __name__ == "__main__":
    unittest.main()
