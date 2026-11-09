"""L1–L9 fire math is unchanged by the close bonus. Bonus is not a lock."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from rl.config import LOCK3_BUY_LEVEL, LOCK3_SELL_LEVEL
from rl.locks import (
    close_blocked_5m,
    close_blocked_5m_cci,
    evaluate_locks,
    open_blocked_5m_cci_sign,
    precompute_masks,
)


ROOT = Path(__file__).resolve().parents[1]


def _row(**kwargs) -> dict[str, float]:
    row = {
        "fast_close": 100.0,
        "fast_bb20_mid": 100.0,
        "fast_bb200_mid": 100.0,
        "fast_cci10": 0.0,
        "fast_cci10_sma": 0.0,
        "fast_cci100": 0.0,
        "fast_cci100_sma": 0.0,
        "fast_high_sma": 100.0,
        "fast_low_sma": 100.0,
        "mid_close": 100.0,
        "mid_cci10": 0.0,
        "mid_cci10_sma": 0.0,
        "mid_cci100": 0.0,
        "mid_cci100_sma": 0.0,
        "mid_high_sma": 100.0,
        "mid_low_sma": 100.0,
        "slow_close": 100.0,
        "slow_cci10": 0.0,
        "slow_cci10_sma": 0.0,
        "slow_cci100": 0.0,
        "slow_cci100_sma": 0.0,
        "slow_high_sma": 100.0,
        "slow_low_sma": 100.0,
    }
    row.update(kwargs)
    return row


class Lock18FireMathTests(unittest.TestCase):
    def test_l1_both_mids(self) -> None:
        up = evaluate_locks(_row(fast_close=110.0, fast_bb20_mid=100.0, fast_bb200_mid=100.0), 1)
        self.assertIn("L1_above_both_mids", up["sell_hits"])
        self.assertFalse(up["mask"][2])
        dn = evaluate_locks(_row(fast_close=90.0, fast_bb20_mid=100.0, fast_bb200_mid=100.0), 1)
        self.assertIn("L1_below_both_mids", dn["buy_hits"])

    def test_l2_cci_vs_sma_and_zero(self) -> None:
        up = evaluate_locks(
            _row(fast_cci10=10.0, fast_cci10_sma=1.0, fast_cci100=8.0, fast_cci100_sma=2.0), 2
        )
        self.assertIn("L2_cci_above_0", up["sell_hits"])
        one = evaluate_locks(
            _row(fast_cci10=10.0, fast_cci10_sma=1.0, fast_cci100=-1.0, fast_cci100_sma=-2.0), 2
        )
        self.assertNotIn("L2_cci_above_0", one["sell_hits"])

    def test_l3_levels(self) -> None:
        up = evaluate_locks(
            _row(fast_cci10=60.0, fast_cci10_sma=10.0, fast_cci100=80.0, fast_cci100_sma=20.0), 3
        )
        self.assertIn("L3_cci_above_50", up["sell_hits"])
        self.assertEqual(LOCK3_SELL_LEVEL, 50.0)
        self.assertEqual(LOCK3_BUY_LEVEL, -50.0)

    def test_l6_l7_l8_helpers(self) -> None:
        self.assertTrue(close_blocked_5m(1, 110.0, 100.0))
        self.assertFalse(close_blocked_5m(1, 100.0, 100.0))
        self.assertTrue(close_blocked_5m_cci(1, 60.0, 10.0, 80.0, 20.0))
        self.assertFalse(close_blocked_5m_cci(1, 60.0, 10.0, 20.0, 10.0))
        buy, sell = open_blocked_5m_cci_sign(np.array([1.0]), np.array([2.0]))
        self.assertTrue(bool(sell[0]))
        self.assertFalse(bool(buy[0]))

    def test_l5_needs_all_three_tfs(self) -> None:
        hit = evaluate_locks(
            _row(
                fast_close=110.0,
                fast_high_sma=100.0,
                fast_low_sma=100.0,
                mid_close=110.0,
                mid_high_sma=100.0,
                mid_low_sma=100.0,
                slow_close=110.0,
                slow_high_sma=100.0,
                slow_low_sma=100.0,
            ),
            1,
        )
        self.assertIn("L5_above_hl_all_tf", hit["sell_hits"])
        miss = evaluate_locks(
            _row(
                fast_close=110.0,
                fast_high_sma=100.0,
                fast_low_sma=100.0,
                mid_close=90.0,
                mid_high_sma=100.0,
                mid_low_sma=100.0,
                slow_close=110.0,
                slow_high_sma=100.0,
                slow_low_sma=100.0,
            ),
            1,
        )
        self.assertNotIn("L5_above_hl_all_tf", miss["sell_hits"])

    def test_precompute_masks_still_vectorized(self) -> None:
        n = 3
        df = {
            "fast_close": np.array([110.0, 100.0, 90.0]),
            "fast_bb20_mid": np.array([100.0, 100.0, 100.0]),
            "fast_bb200_mid": np.array([100.0, 100.0, 100.0]),
            "fast_cci10": np.zeros(n),
            "fast_cci10_sma": np.zeros(n),
            "fast_cci100": np.zeros(n),
            "fast_cci100_sma": np.zeros(n),
            "fast_high_sma": np.array([100.0, 100.0, 100.0]),
            "fast_low_sma": np.array([100.0, 100.0, 100.0]),
            "mid_close": np.array([100.0, 100.0, 100.0]),
            "mid_cci10": np.zeros(n),
            "mid_cci10_sma": np.zeros(n),
            "mid_cci100": np.zeros(n),
            "mid_cci100_sma": np.zeros(n),
            "mid_high_sma": np.array([100.0, 100.0, 100.0]),
            "mid_low_sma": np.array([100.0, 100.0, 100.0]),
            "slow_close": np.array([100.0, 100.0, 100.0]),
            "slow_cci10": np.zeros(n),
            "slow_cci10_sma": np.zeros(n),
            "slow_cci100": np.zeros(n),
            "slow_cci100_sma": np.zeros(n),
            "slow_high_sma": np.array([100.0, 100.0, 100.0]),
            "slow_low_sma": np.array([100.0, 100.0, 100.0]),
        }
        buy_ok, sell_ok, hits = precompute_masks(df, 1)
        self.assertFalse(bool(sell_ok[0]))
        self.assertTrue(bool(hits["L1_above_both_mids"][0]))


class Lock9UnchangedIfPresentTests(unittest.TestCase):
    def test_l9_fire_math_unchanged_when_present(self) -> None:
        try:
            from rl.locks import apply_lock9_wait, wait_blocked_1m_15m_pair, wait_blocked_5m_cci
        except ImportError:
            return
        self.assertTrue(wait_blocked_5m_cci(120.0, 90.0, 150.0, 110.0))
        self.assertTrue(wait_blocked_5m_cci(-120.0, -90.0, -150.0, -110.0))
        self.assertFalse(wait_blocked_5m_cci(120.0, 90.0, 80.0, 50.0))
        self.assertFalse(wait_blocked_5m_cci(120.0, 120.0, 150.0, 110.0))
        self.assertTrue(wait_blocked_1m_15m_pair(10.0, 5.0, 8.0, 3.0, 60.0, 40.0, 80.0, 55.0))
        self.assertFalse(wait_blocked_1m_15m_pair(10.0, 5.0, 8.0, 3.0, float("nan"), 40.0, 80.0, 55.0))
        only_wait = np.array([True, False, False], dtype=np.bool_)
        self.assertTrue(bool(apply_lock9_wait(only_wait, True)[0]))

    def test_bonus_is_not_in_masks(self) -> None:
        text = (ROOT / "MASKS.md").read_text(encoding="utf-8")
        self.assertNotIn("CLOSE BONUS", text)
        self.assertNotIn("close bonus", text.lower())
        locks = (ROOT / "rl" / "locks.py").read_text(encoding="utf-8")
        self.assertNotIn("close_bonus", locks)
        self.assertNotIn("rsi4", locks)


if __name__ == "__main__":
    unittest.main()
