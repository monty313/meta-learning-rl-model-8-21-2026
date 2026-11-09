"""CLOSE BONUS: pay from books at close. Not a lock. No cameras."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from rl.agent import MaskedPolicy
from rl.close_bonus import (
    MASTER_OFFSET_15M_PLUS2,
    MASTER_OFFSET_1H_PLUS2,
    MASTER_OFFSET_30M_PLUS2,
    MASTER_OFFSET_5M_PLUS2,
    books_path_fires,
    cci_path_fires,
    extra_from_step,
    legs_from_books,
    pair_side,
    pnl_meets_goal,
    rsi_path_fires,
    runtime_goal_cash,
)
from rl.config import (
    CLOSE_BONUS_PNL_FRAC,
    INITIAL_BALANCE,
    LADDER_GOAL_PCT,
    RSI_FAST,
    RSI_SLOW,
    SETS,
    SMA_SHIFT,
)
from rl.goal_env import CLOSE_ALL, OBS_BOOK, OBS_HEAD, OBS_SET_OLD, GoalPortfolioEnv, Position, obs_size_for
from rl.indicators import add_indicators, shift_plus, wilder_rsi

# 9fd6d53 climb scale (obs[2] diffs). Not the close-bonus money gate.
_CLIMB_CASH = INITIAL_BALANCE * LADDER_GOAL_PCT


def _over() -> tuple:
    return (10.0, 5.0, 8.0, 3.0)


def _under() -> tuple:
    return (-10.0, -5.0, -8.0, -3.0)


def _off() -> tuple:
    return (float("nan"), 5.0, 8.0, 3.0)


def _legs(cci_5m=_over(), cci_30m=_over(), rsi_15m=_off(), rsi_1h=_off()) -> dict:
    return {
        "cci_5m": cci_5m,
        "cci_30m": cci_30m,
        "rsi_15m": rsi_15m,
        "rsi_1h": rsi_1h,
    }


def _blob(pnls, daily_goal_pct, legs, open_start=3) -> dict:
    return {
        "pnls": pnls,
        "daily_goal_pct": daily_goal_pct,
        "initial": INITIAL_BALANCE,
        "open_start": open_start,
        "legs": legs,
    }


def _step(action, goal_frac, close_bonus=None, reward=0.0) -> dict:
    obs = np.zeros(8, dtype=np.float64)
    obs[2] = goal_frac
    return {
        "obs": obs,
        "mask": np.ones(3, dtype=bool),
        "action": action,
        "reward": reward,
        "value": 0.0,
        "close_bonus": close_bonus,
    }


def _blank_book(n: int) -> dict[str, np.ndarray]:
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
            "rsi4",
            "rsi14",
            "rsi4_sma2",
            "rsi14_sma2",
        ):
            book[f"{layer}_{col}"] = np.full(n, np.nan, dtype=np.float32)
    return book


class OffsetConventionTests(unittest.TestCase):
    def test_master_offsets_match_l6_l9(self) -> None:
        self.assertEqual(MASTER_OFFSET_5M_PLUS2, 10)
        self.assertEqual(MASTER_OFFSET_30M_PLUS2, 60)
        self.assertEqual(MASTER_OFFSET_15M_PLUS2, 30)
        self.assertEqual(MASTER_OFFSET_1H_PLUS2, 120)

    def test_legs_read_book_columns_not_sma4_or_l7(self) -> None:
        n, i = 200, 130
        books = {"US30": {2: _blank_book(n), 3: _blank_book(n)}}
        b2, b3 = books["US30"][2], books["US30"][3]
        b2["fast_cci30"][i] = 10.0
        b2["fast_cci30"][i - 10] = 5.0
        b2["fast_cci30"][i - 5] = 99.0
        b2["fast_cci100"][i] = 8.0
        b2["fast_cci100"][i - 10] = 3.0
        b2["fast_cci100"][i - 5] = 99.0
        b2["fast_cci10_sma"][i] = -99.0
        b2["fast_cci100_sma"][i] = -99.0
        b2["mid_cci30"][i] = 12.0
        b2["mid_cci30"][i - 60] = 4.0
        b2["mid_cci100"][i] = 9.0
        b2["mid_cci100"][i - 60] = 2.0
        b3["fast_rsi4"][i] = 70.0
        b3["fast_rsi4"][i - 30] = 40.0
        b3["fast_rsi14"][i] = 65.0
        b3["fast_rsi14"][i - 30] = 35.0
        b3["mid_rsi4"][i] = 72.0
        b3["mid_rsi4"][i - 120] = 41.0
        b3["mid_rsi14"][i] = 66.0
        b3["mid_rsi14"][i - 120] = 36.0
        legs = legs_from_books(books, i)
        self.assertEqual(legs["cci_5m"], (10.0, 5.0, 8.0, 3.0))
        self.assertEqual(legs["cci_30m"], (12.0, 4.0, 9.0, 2.0))
        self.assertEqual(legs["rsi_15m"], (70.0, 40.0, 65.0, 35.0))
        self.assertEqual(legs["rsi_1h"], (72.0, 41.0, 66.0, 36.0))
        self.assertTrue(cci_path_fires(legs["cci_5m"], legs["cci_30m"]))
        src = Path(__file__).resolve().parents[1].joinpath("rl", "close_bonus.py").read_text(encoding="utf-8")
        self.assertNotIn("cci10_sma", src)
        self.assertNotIn("cci100_sma", src)
        self.assertNotIn("i - 5", src)


class GateTests(unittest.TestCase):
    def test_ten_pct_of_runtime_goal_not_baked_250(self) -> None:
        self.assertAlmostEqual(runtime_goal_cash({"daily_goal_pct": 0.03, "initial": INITIAL_BALANCE}), 300.0)
        self.assertAlmostEqual(runtime_goal_cash({"daily_goal_pct": 0.025, "initial": INITIAL_BALANCE}), 250.0)
        self.assertIsNone(runtime_goal_cash({}))
        self.assertIsNone(runtime_goal_cash({"daily_goal_pct": 0.03}))
        self.assertIsNone(runtime_goal_cash({"initial": INITIAL_BALANCE}))
        self.assertFalse(pnl_meets_goal(25.0, 300.0))
        self.assertTrue(pnl_meets_goal(30.0, 300.0))
        self.assertTrue(pnl_meets_goal(25.0, 250.0))
        self.assertFalse(pnl_meets_goal(25.0, None))
        self.assertEqual(CLOSE_BONUS_PNL_FRAC, 0.10)

    def test_loser_does_not_qualify(self) -> None:
        self.assertFalse(pnl_meets_goal(-25.0, 250.0))
        self.assertFalse(pnl_meets_goal(0.0, 250.0))

    def test_cci_path_both_tfs_same_side(self) -> None:
        self.assertTrue(cci_path_fires(_over(), _over()))
        self.assertTrue(cci_path_fires(_under(), _under()))
        self.assertFalse(cci_path_fires(_over(), _under()))
        self.assertTrue(books_path_fires(_legs(_over(), _over(), _off(), _off())))

    def test_cci_one_tf_only_off_then_rsi_can_fire(self) -> None:
        self.assertFalse(cci_path_fires(_over(), _off()))
        self.assertTrue(rsi_path_fires(_over(), _over()))
        self.assertTrue(books_path_fires(_legs(_over(), _off(), _over(), _over())))
        self.assertFalse(books_path_fires(_legs(_over(), _off(), _off(), _off())))

    def test_rsi_else_only_when_cci_off(self) -> None:
        legs = _legs(_over(), _over(), _under(), _under())
        self.assertTrue(cci_path_fires(legs["cci_5m"], legs["cci_30m"]))
        self.assertTrue(rsi_path_fires(legs["rsi_15m"], legs["rsi_1h"]))
        self.assertTrue(books_path_fires(legs))
        rsi_only = _legs(_off(), _off(), _under(), _under())
        self.assertFalse(cci_path_fires(rsi_only["cci_5m"], rsi_only["cci_30m"]))
        self.assertTrue(books_path_fires(rsi_only))

    def test_missing_equal_one_fail_off(self) -> None:
        self.assertIsNone(pair_side(float("nan"), 1.0, 2.0, 0.0))
        self.assertIsNone(pair_side(2.0, 2.0, 3.0, 1.0))
        self.assertIsNone(pair_side(3.0, 1.0, 0.0, 2.0))
        self.assertFalse(cci_path_fires((10.0, 5.0, 8.0, 8.0), _over()))
        self.assertFalse(cci_path_fires(_over(), (float("inf"), 1.0, 2.0, 0.0)))


class PayTests(unittest.TestCase):
    def test_qualifying_close_adds_cash_delta_again(self) -> None:
        policy = MaskedPolicy(8, hidden=4, n_actions=3)
        delta = 40.0
        frac = delta / _CLIMB_CASH
        blob = _blob([], 0.025, _legs(_over(), _over()))
        batch = [
            _step(5, 0.0),
            _step(1, 0.0, close_bonus=blob),
            _step(0, frac),
        ]
        cash = policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(cash[1], delta + delta, places=5)
        rets = policy.assign_trade_credit(batch)
        self.assertAlmostEqual(rets[1], delta + delta, places=5)
        self.assertEqual(rets[2], 0.0)

    def test_loser_does_not_pay(self) -> None:
        extra = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([-40.0], 0.03, _legs(_over(), _over()))),
            -40.0,
        )
        self.assertEqual(extra, 0.0)
        policy = MaskedPolicy(8, hidden=4, n_actions=3)
        blob = _blob([-40.0], 0.03, _legs(_over(), _over()))
        batch = [
            _step(5, 0.0),
            _step(1, -0.16, close_bonus=blob),
            _step(0, -0.16),
        ]
        cash = policy.closed_trade_pnl(batch)
        self.assertAlmostEqual(cash[1], 0.0, places=5)

    def test_below_ten_pct_runtime_goal_does_not_pay(self) -> None:
        extra = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([], 0.03, _legs(_over(), _over()))),
            25.0,
        )
        self.assertEqual(extra, 0.0)
        extra_ok = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([], 0.03, _legs(_over(), _over()))),
            30.0,
        )
        self.assertEqual(extra_ok, 30.0)
        day_025_ok = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([], 0.025, _legs(_over(), _over()))),
            25.0,
        )
        self.assertEqual(day_025_ok, 25.0)

    def test_missing_snapshot_money_does_not_pay(self) -> None:
        legs = _legs(_over(), _over())
        missing = {
            "pnls": [40.0],
            "open_start": 3,
            "legs": legs,
        }
        extra = extra_from_step(_step(1, 0.0, close_bonus=missing), 40.0)
        self.assertEqual(extra, 0.0)
        extra_empty = extra_from_step(_step(1, 0.0, close_bonus={"legs": legs}), 40.0)
        self.assertEqual(extra_empty, 0.0)

    def test_wait_flatten_stay_zero_no_day_stamp(self) -> None:
        policy = MaskedPolicy(8, hidden=4, n_actions=3)
        blob = _blob([40.0], 0.03, _legs(_over(), _over()))
        batch = [
            _step(0, 0.0, close_bonus=blob, reward=1000.0),
            _step(0, 0.0, reward=1000.0),
        ]
        cash = policy.closed_trade_pnl(batch)
        rets = policy.assign_trade_credit(batch)
        self.assertTrue(np.allclose(cash, 0.0))
        self.assertTrue(np.allclose(rets, 0.0))

    def test_rsi_else_pays_when_cci_one_tf_off(self) -> None:
        extra = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([40.0], 0.03, _legs(_over(), _off(), _over(), _over()))),
            40.0,
        )
        self.assertEqual(extra, 40.0)
        no_rsi = extra_from_step(
            _step(1, 0.0, close_bonus=_blob([40.0], 0.03, _legs(_over(), _off(), _off(), _off()))),
            40.0,
        )
        self.assertEqual(no_rsi, 0.0)

    def test_plus_1000_stays_out_of_gt(self) -> None:
        policy = MaskedPolicy(8, hidden=4, n_actions=3)
        batch = [_step(0, 0.0, reward=1000.0), _step(0, 0.0, reward=0.0)]
        cash = policy.closed_trade_pnl(batch)
        self.assertTrue(np.allclose(cash, 0.0))


class BookSnapshotTests(unittest.TestCase):
    def test_chosen_close_reads_set2_books_like_l9(self) -> None:
        n = 160
        master = [type("T", (), {"hour": 10})() for _ in range(n)]
        dates = np.array(["2024-01-02"] * n, dtype=object)
        books = {"US30": {set_id: _blank_book(n) for set_id in SETS}}
        env = GoalPortfolioEnv({"symbols": ["US30"], "master": master, "dates": dates, "books": books})
        env.lock_money(0.03, 0.025)
        env.reset_day(0)
        env.t = 130
        i = env._bar()
        book2 = env.books["US30"][2]
        book2["fast_close"][i] = 110.0
        book2["fast_close"][i - 10] = 110.0
        book2["fast_cci30"][i] = 10.0
        book2["fast_cci30"][i - 10] = 5.0
        book2["fast_cci100"][i] = 8.0
        book2["fast_cci100"][i - 10] = 3.0
        book2["mid_cci30"][i] = 12.0
        book2["mid_cci30"][i - 60] = 4.0
        book2["mid_cci100"][i] = 9.0
        book2["mid_cci100"][i - 60] = 2.0
        env.positions.append(Position("US30", 2, 1, 1.0, 100.0))
        self.assertEqual(env.obs_size, 266)
        _nxt, _reward, _done, info = env.step(CLOSE_ALL)
        self.assertEqual(env.obs_size, 266)
        blob = info.get("close_bonus")
        self.assertIsNotNone(blob)
        self.assertAlmostEqual(blob["daily_goal_pct"], 0.03)
        self.assertAlmostEqual(blob["initial"], INITIAL_BALANCE)
        self.assertTrue(cci_path_fires(blob["legs"]["cci_5m"], blob["legs"]["cci_30m"]))
        self.assertEqual(blob["legs"]["cci_5m"][1], 5.0)
        self.assertEqual(blob["legs"]["cci_30m"][1], 4.0)


class NoLearningDocTests(unittest.TestCase):
    def test_learning_md_not_in_this_pr(self) -> None:
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((root / "LEARNING.md").exists())


class NoCameraTests(unittest.TestCase):
    def test_obs_size_unchanged_no_grow(self) -> None:
        self.assertEqual(obs_size_for(1, 4), 266)
        self.assertEqual(OBS_HEAD + 1 * 4 * OBS_SET_OLD + OBS_BOOK, 120)

    def test_file_wide_sma_shift_still_four(self) -> None:
        self.assertEqual(SMA_SHIFT, 4)
        s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        self.assertEqual(float(shift_plus(s).iloc[4]), 1.0)
        self.assertEqual(float(shift_plus(s, 2).iloc[2]), 1.0)

    def test_wilder_rsi_and_sma2_in_indicators_not_obs(self) -> None:
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 12.0, 11.0, 12.5, 13.5, 14.0, 13.0])
        rsi4 = wilder_rsi(close, RSI_FAST)
        self.assertTrue(np.isnan(rsi4.iloc[RSI_FAST - 1]))
        self.assertTrue(np.isfinite(rsi4.iloc[RSI_FAST]))
        sma2 = shift_plus(rsi4, 2)
        self.assertEqual(float(sma2.iloc[RSI_FAST + 2]), float(rsi4.iloc[RSI_FAST]))
        df = pd.DataFrame(
            {
                "open": close,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
            }
        )
        out = add_indicators(df)
        self.assertIn("rsi4", out.columns)
        self.assertIn("rsi14", out.columns)
        self.assertIn("rsi4_sma2", out.columns)
        self.assertEqual(RSI_SLOW, 14)
        self.assertTrue(np.allclose(out["cci10_sma"].to_numpy()[4:], out["cci10"].to_numpy()[:-4], equal_nan=True))


if __name__ == "__main__":
    unittest.main()
