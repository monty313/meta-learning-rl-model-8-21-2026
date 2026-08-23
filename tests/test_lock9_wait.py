"""LOCK 9: wait if any FAST clause fires (5m ±100, 1m no level, 15m ±50)."""

from __future__ import annotations

import unittest

import numpy as np

from rl.config import SETS, SIZE_FRACS
from rl.goal_env import CLOSE_ALL, WAIT, GoalPortfolioEnv, Position
from rl.locks import apply_lock9_wait, wait_blocked_1m_cci, wait_blocked_5m_cci, wait_blocked_15m_cci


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


def _fake_universe(n: int = 80, hour: int = 10, fill: float = np.nan) -> dict:
    master = [_Tick(hour) for _ in range(n)]
    dates = np.array([object()] * n)
    dates[:] = "2024-01-02"
    books = {"US30": {set_id: _blank_book(n, fill=fill) for set_id in SETS}}
    return {"symbols": ["US30"], "master": master, "dates": dates, "books": books}


def _set_cci_shift(
    book: dict, i: int, shift: int, c30: float, sma30: float, c100: float, sma100: float
) -> None:
    book["fast_cci30"][i] = c30
    book["fast_cci30"][i - shift] = sma30
    book["fast_cci100"][i] = c100
    book["fast_cci100"][i - shift] = sma100


def _set_cci(book: dict, i: int, c30: float, sma30: float, c100: float, sma100: float) -> None:
    _set_cci_shift(book, i, 10, c30, sma30, c100, sma100)


def _armed_env(hour: int = 10) -> tuple[GoalPortfolioEnv, int]:
    env = GoalPortfolioEnv(_fake_universe(hour=hour, fill=np.nan))
    env.reset_day(0)
    env.t = 40
    return env, env._bar()


class Lock9UnitTests(unittest.TestCase):
    def test_fire_up(self) -> None:
        self.assertTrue(wait_blocked_5m_cci(120.0, 90.0, 150.0, 110.0))

    def test_fire_dn(self) -> None:
        self.assertTrue(wait_blocked_5m_cci(-120.0, -90.0, -150.0, -110.0))

    def test_one_cci_failing_is_off(self) -> None:
        self.assertFalse(wait_blocked_5m_cci(120.0, 90.0, 80.0, 50.0))
        self.assertFalse(wait_blocked_5m_cci(120.0, 90.0, 150.0, 160.0))
        self.assertFalse(wait_blocked_5m_cci(-120.0, -90.0, -80.0, -50.0))

    def test_equal_line_is_off(self) -> None:
        self.assertFalse(wait_blocked_5m_cci(120.0, 120.0, 150.0, 110.0))
        self.assertFalse(wait_blocked_5m_cci(-120.0, -120.0, -150.0, -110.0))

    def test_missing_is_off(self) -> None:
        self.assertFalse(wait_blocked_5m_cci(float("nan"), 90.0, 150.0, 110.0))
        self.assertFalse(wait_blocked_5m_cci(120.0, 90.0, float("nan"), 110.0))
        self.assertFalse(wait_blocked_5m_cci(120.0, float("inf"), 150.0, 110.0))

    def test_empty_a_legal_leaves_wait(self) -> None:
        only_wait = np.array([True, False, False], dtype=np.bool_)
        out = apply_lock9_wait(only_wait, True)
        self.assertTrue(out[0])
        self.assertFalse(out[1])
        self.assertFalse(out[2])

    def test_fire_masks_wait_when_other_actions_exist(self) -> None:
        open_ok = np.array([True, True, False], dtype=np.bool_)
        out = apply_lock9_wait(open_ok, True)
        self.assertFalse(out[0])
        self.assertTrue(out[1])
        self.assertFalse(out[2])


class Lock9MaskTests(unittest.TestCase):
    def test_fire_up_wait_illegal_opens_still_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci(env.books["US30"][2], i, 120.0, 90.0, 150.0, 110.0)
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))
        self.assertFalse(bool(m[CLOSE_ALL]))

    def test_fire_dn_wait_illegal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci(env.books["US30"][2], i, -120.0, -90.0, -150.0, -110.0)
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))

    def test_one_fail_wait_still_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci(env.books["US30"][2], i, 120.0, 90.0, 80.0, 50.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_missing_wait_still_legal(self) -> None:
        env, i = _armed_env(hour=10)
        book = env.books["US30"][2]
        book["fast_cci30"][i] = 120.0
        book["fast_cci30"][i - 10] = 90.0
        book["fast_cci100"][i] = np.nan
        book["fast_cci100"][i - 10] = 110.0
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_empty_a_legal_l9_off(self) -> None:
        env, i = _armed_env(hour=3)
        _set_cci(env.books["US30"][2], i, 120.0, 90.0, 150.0, 110.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))
        self.assertFalse(bool(np.any(m[1:])))

    def test_l9_does_not_block_close(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci(env.books["US30"][2], i, 120.0, 90.0, 150.0, 110.0)
        env.positions.append(Position("US30", 1, 1, 1.0, 100.0))
        env.books["US30"][2]["fast_close"][i] = 100.0
        env.books["US30"][2]["fast_close"][i - 10] = 100.0
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(m[CLOSE_ALL]))
        self.assertTrue(bool(m[2]))

    def test_action_count_unchanged(self) -> None:
        env = GoalPortfolioEnv(_fake_universe())
        self.assertEqual(env.n_actions, 2 + 1 + 1 * len(SETS) * 2 * len(SIZE_FRACS))


class Lock9OneMinuteClauseTests(unittest.TestCase):
    def test_above_fires(self) -> None:
        self.assertTrue(wait_blocked_1m_cci(10.0, 5.0, 8.0, 3.0))

    def test_below_fires(self) -> None:
        self.assertTrue(wait_blocked_1m_cci(-10.0, -5.0, -8.0, -3.0))

    def test_one_fail_equal_missing_off(self) -> None:
        self.assertFalse(wait_blocked_1m_cci(10.0, 5.0, 2.0, 3.0))
        self.assertFalse(wait_blocked_1m_cci(10.0, 10.0, 8.0, 3.0))
        self.assertFalse(wait_blocked_1m_cci(float("nan"), 5.0, 8.0, 3.0))

    def test_below_wait_illegal_opens_and_close_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, -10.0, -5.0, -8.0, -3.0)
        env.positions.append(Position("US30", 1, 1, 1.0, 100.0))
        env.books["US30"][2]["fast_close"][i] = 100.0
        env.books["US30"][2]["fast_close"][i - 10] = 100.0
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))
        self.assertTrue(bool(m[CLOSE_ALL]))
        self.assertTrue(bool(m[2]))

    def test_one_fail_equal_missing_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 5.0, 2.0, 3.0)
        self.assertTrue(bool(env.mask()[WAIT]))
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 10.0, 8.0, 3.0)
        self.assertTrue(bool(env.mask()[WAIT]))
        env.books["US30"][1]["fast_cci100"][i] = np.nan
        self.assertTrue(bool(env.mask()[WAIT]))

    def test_empty_a_legal_leaves_wait(self) -> None:
        env, i = _armed_env(hour=3)
        _set_cci_shift(env.books["US30"][1], i, 2, -10.0, -5.0, -8.0, -3.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))
        self.assertFalse(bool(np.any(m[1:])))


class Lock9FifteenMinuteClauseTests(unittest.TestCase):
    def test_above_and_50_fires(self) -> None:
        self.assertTrue(wait_blocked_15m_cci(60.0, 40.0, 80.0, 55.0))

    def test_below_and_m50_fires(self) -> None:
        self.assertTrue(wait_blocked_15m_cci(-60.0, -40.0, -80.0, -55.0))

    def test_one_fail_equal_missing_off(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(60.0, 40.0, 40.0, 20.0))
        self.assertFalse(wait_blocked_15m_cci(60.0, 60.0, 80.0, 55.0))
        self.assertFalse(wait_blocked_15m_cci(float("nan"), 40.0, 80.0, 55.0))
        self.assertFalse(wait_blocked_15m_cci(40.0, 10.0, 30.0, 5.0))

    def test_below_wait_illegal_opens_and_close_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, -60.0, -40.0, -80.0, -55.0)
        env.positions.append(Position("US30", 1, 1, 1.0, 100.0))
        env.books["US30"][2]["fast_close"][i] = 100.0
        env.books["US30"][2]["fast_close"][i - 10] = 100.0
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))
        self.assertTrue(bool(m[CLOSE_ALL]))
        self.assertTrue(bool(m[2]))

    def test_one_fail_equal_missing_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 40.0, 40.0, 20.0)
        self.assertTrue(bool(env.mask()[WAIT]))
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 60.0, 80.0, 55.0)
        self.assertTrue(bool(env.mask()[WAIT]))
        env.books["US30"][3]["fast_cci100"][i] = np.nan
        self.assertTrue(bool(env.mask()[WAIT]))

    def test_empty_a_legal_leaves_wait(self) -> None:
        env, i = _armed_env(hour=3)
        _set_cci_shift(env.books["US30"][3], i, 30, -60.0, -40.0, -80.0, -55.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))
        self.assertFalse(bool(np.any(m[1:])))


if __name__ == "__main__":
    unittest.main()
