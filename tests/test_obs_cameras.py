"""Eyes cameras on _obs. Resume a 112-dim npz through grow_obs."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from rl.agent import MaskedPolicy
from rl.config import INITIAL_BALANCE, LADDER_GOAL_PCT, LADDER_RISK_START, MAX_POSITIONS, SETS, SIZE_FRACS
from rl.goal_env import (
    OBS_5M,
    OBS_BOOK,
    OBS_HEAD,
    OBS_SET_NEW,
    OBS_SET_OLD,
    OBS_STATE,
    GoalPortfolioEnv,
    Position,
    obs_size_for,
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


def _layout(n_symbols: int = 1, n_sets: int = 4) -> dict[str, int]:
    old = OBS_HEAD + n_symbols * n_sets * OBS_SET_OLD
    book = old
    five = book + OBS_BOOK
    think = five + n_symbols * OBS_5M
    return {"old": old, "book": book, "five": five, "think": think, "total": obs_size_for(n_symbols, n_sets)}


class ObsCameraTests(unittest.TestCase):
    def test_obs_size_appends_three_blocks(self) -> None:
        env = GoalPortfolioEnv(_fake_universe())
        self.assertEqual(env.obs_size, 266)
        self.assertEqual(env.obs_size, _layout()["total"])

    def test_book_cameras_are_runtime_not_weights(self) -> None:
        env = GoalPortfolioEnv(_fake_universe())
        env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
        obs, _mask = env.reset_day(0)
        lay = _layout()
        book = obs[lay["book"] : lay["five"]]
        self.assertEqual(len(book), OBS_BOOK)
        self.assertAlmostEqual(float(book[0]), LADDER_GOAL_PCT, places=5)
        self.assertAlmostEqual(float(book[1]), LADDER_RISK_START, places=5)
        self.assertAlmostEqual(float(book[2]), env._goal_frac(), places=5)
        self.assertAlmostEqual(float(book[3]), env._risk_frac(), places=5)
        minutes = max(env.t_end - env.t, 0) / 480.0
        self.assertAlmostEqual(float(book[4]), minutes, places=5)
        self.assertAlmostEqual(float(book[5]), 0.0, places=5)
        self.assertAlmostEqual(float(book[6]), 0.0, places=5)
        self.assertAlmostEqual(float(book[7]), 0.0, places=5)

        env.positions.append(
            Position("US30", 1, 1, 1.0, 100.0, added=True)
        )
        env.books["US30"][1]["fast_close"][env._bar()] = 110.0
        obs2 = env._obs()
        book2 = obs2[lay["book"] : lay["five"]]
        self.assertGreater(float(book2[5]), 0.0)
        self.assertAlmostEqual(float(book2[6]), 1.0 / MAX_POSITIONS, places=5)
        self.assertAlmostEqual(float(book2[7]), 1.0, places=5)

    def test_five_m_cameras_stay_zero_when_series_missing(self) -> None:
        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        obs, _mask = env.reset_day(0)
        lay = _layout()
        five = obs[lay["five"] : lay["think"]]
        self.assertEqual(len(five), OBS_5M)
        self.assertTrue(np.allclose(five, 0.0))

    def test_five_m_sma_and_cci_cameras(self) -> None:
        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        env.reset_day(0)
        env.t = 40
        i = env._bar()
        book = env.books["US30"][2]
        book["fast_close"][i] = 100.0
        book["fast_close"][i - 5] = 90.0
        book["fast_close"][i - 10] = 80.0
        book["fast_close"][i - 20] = 70.0
        book["fast_cci10"][i] = 80.0
        book["fast_cci10_sma"][i] = 10.0
        book["fast_cci30"][i] = 60.0
        book["fast_cci30"][i - 5] = 20.0
        book["fast_cci100"][i] = 40.0
        book["fast_cci100"][i - 5] = -10.0
        book["fast_cci100_sma"][i] = 5.0
        obs = env._obs()
        lay = _layout()
        five = obs[lay["five"] : lay["think"]]
        self.assertGreater(float(five[0]), 0.0)
        self.assertGreater(float(five[1]), 0.0)
        self.assertGreater(float(five[2]), 0.0)
        self.assertGreater(float(five[3]), 0.0)
        self.assertGreater(float(five[4]), 0.0)
        self.assertGreater(float(five[5]), 0.0)
        self.assertGreater(float(five[6]), 0.0)
        self.assertGreater(float(five[7]), 0.0)
        self.assertGreater(float(five[8]), 0.0)
        self.assertGreater(float(five[9]), 0.0)

    def test_set_state_is_watch_vs_anchor_not_mashed(self) -> None:
        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        env.reset_day(0)
        i = env._bar()
        book = env.books["US30"][1]
        for layer in ("fast", "mid", "slow"):
            book[f"{layer}_close"][i] = 110.0
            book[f"{layer}_bb200_mid"][i] = 100.0
            book[f"{layer}_cci10"][i] = 40.0
            book[f"{layer}_cci100"][i] = 30.0
        obs = env._obs()
        lay = _layout()
        set1 = obs[lay["think"] : lay["think"] + OBS_SET_NEW]
        self.assertFalse(np.allclose(set1[:-OBS_STATE], 0.0))
        self.assertTrue(np.allclose(set1[-OBS_STATE:], 0.0))
        self.assertTrue(np.allclose(env._set_state(book, i), [1.0, 0.0, 0.0, 0.0]))

        book["fast_close"][i] = 80.0
        book["fast_cci10"][i] = -40.0
        book["fast_cci100"][i] = -30.0
        obs2 = env._obs()
        state2 = obs2[lay["think"] : lay["think"] + OBS_SET_NEW][-OBS_STATE:]
        self.assertTrue(np.allclose(state2, 0.0))
        got2 = env._set_state(book, i)
        self.assertAlmostEqual(float(got2[0]), 0.0, places=5)
        self.assertGreater(float(got2[1]) + float(got2[2]), 0.0)
        self.assertAlmostEqual(float(got2[3]), 0.0, places=5)

        book["mid_close"][i] = 80.0
        book["mid_cci10"][i] = -40.0
        book["mid_cci100"][i] = -30.0
        obs3 = env._obs()
        state3 = obs3[lay["think"] : lay["think"] + OBS_SET_NEW][-OBS_STATE:]
        self.assertTrue(np.allclose(state3, 0.0))
        self.assertTrue(np.allclose(env._set_state(book, i), [0.0, 0.0, 0.0, 1.0]))

    def test_obs_state_slots_stay_zero_on_every_set(self) -> None:
        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        env.reset_day(0)
        i = env._bar()
        for set_id in SETS:
            book = env.books["US30"][set_id]
            for layer in ("fast", "mid", "slow"):
                book[f"{layer}_close"][i] = 110.0
                book[f"{layer}_bb200_mid"][i] = 100.0
                book[f"{layer}_cci10"][i] = 40.0
                book[f"{layer}_cci100"][i] = 30.0
        obs = env._obs()
        lay = _layout()
        think = obs[lay["think"] :]
        self.assertEqual(len(think), 4 * OBS_SET_NEW)
        for set_i in range(4):
            chunk = think[set_i * OBS_SET_NEW : (set_i + 1) * OBS_SET_NEW]
            self.assertTrue(np.allclose(chunk[-OBS_STATE:], 0.0))
            self.assertFalse(np.allclose(chunk[:-OBS_STATE], 0.0))
        self.assertEqual(obs.shape, (266,))

    def test_missing_think_series_stays_unnamed(self) -> None:
        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        obs, _mask = env.reset_day(0)
        lay = _layout()
        think = obs[lay["think"] :]
        self.assertEqual(len(think), 4 * OBS_SET_NEW)
        self.assertTrue(np.allclose(think, 0.0))

    def test_grow_obs_resumes_112_dim_npz(self) -> None:
        env = GoalPortfolioEnv(_fake_universe())
        n_actions = 2 + 1 + 1 * len(SETS) * 2 * len(SIZE_FRACS)
        self.assertEqual(env.n_actions, n_actions)
        old = MaskedPolicy(112, hidden=64, n_actions=n_actions)
        w1_old = old.w1.copy()
        vw_old = old.vw.copy()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "learn_policy.npz"
            old.save(path)
            policy = MaskedPolicy(env.obs_size, hidden=64, n_actions=env.n_actions)
            policy.load(path)
            self.assertEqual(policy.w1.shape[0], 112)
            policy.grow_obs(env.obs_size)
            self.assertEqual(policy.w1.shape, (env.obs_size, 64))
            self.assertEqual(policy.vw.shape, (env.obs_size,))
            self.assertTrue(np.allclose(policy.w1[:112], w1_old))
            self.assertTrue(np.allclose(policy.vw[:112], vw_old))
            obs, mask = env.reset_day(0)
            self.assertEqual(obs.shape, (env.obs_size,))
            action, _logp, _value = policy.act(obs, mask, np.random.default_rng(0))
            self.assertGreaterEqual(action, 0)
            self.assertLess(action, env.n_actions)

    def test_weigh_log_stamps_set_state_not_obs_slots(self) -> None:
        from run_goal import weigh_and_cut_loser

        env = GoalPortfolioEnv(_fake_universe(fill=np.nan))
        env.reset_day(0)
        i = env._bar()
        book = env.books["US30"][1]
        for layer in ("fast", "mid", "slow"):
            book[f"{layer}_close"][i] = 110.0
            book[f"{layer}_bb200_mid"][i] = 100.0
            book[f"{layer}_cci10"][i] = 40.0
            book[f"{layer}_cci100"][i] = 30.0
        obs = env._obs()
        lay = _layout()
        set1 = obs[lay["think"] : lay["think"] + OBS_SET_NEW]
        self.assertTrue(np.allclose(set1[-OBS_STATE:], 0.0))
        self.assertTrue(np.allclose(env._set_state(book, i), [1.0, 0.0, 0.0, 0.0]))
        batch = [{"obs": obs, "mask": env.mask(), "action": env.open_start}]
        stamp, rows = weigh_and_cut_loser(env, batch, [], day_i=0)
        self.assertEqual(stamp["weigh_n"], 1)
        self.assertEqual(stamp["weigh_align"], 1)
        self.assertEqual(stamp["weigh_against"], 0)
        self.assertEqual(rows[0]["state_align"], 1)
        self.assertEqual(rows[0]["state_against"], 0)

    def test_initial_balance_unchanged(self) -> None:
        env = GoalPortfolioEnv(_fake_universe())
        self.assertEqual(env.initial, INITIAL_BALANCE)


if __name__ == "__main__":
    unittest.main()
