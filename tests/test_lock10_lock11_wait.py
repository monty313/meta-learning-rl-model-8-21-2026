"""LOCK 10 (1m, no level) and LOCK 11 (15m, +50). Above only. Wait only."""

from __future__ import annotations

import unittest

import numpy as np

from rl.goal_env import CLOSE_ALL, WAIT, GoalPortfolioEnv, Position
from rl.locks import apply_lock9_wait, wait_blocked_1m_cci, wait_blocked_15m_cci
from tests.test_lock9_wait import _armed_env


def _set_cci_shift(
    book: dict, i: int, shift: int, c30: float, sma30: float, c100: float, sma100: float
) -> None:
    book["fast_cci30"][i] = c30
    book["fast_cci30"][i - shift] = sma30
    book["fast_cci100"][i] = c100
    book["fast_cci100"][i - shift] = sma100


class Lock10UnitTests(unittest.TestCase):
    def test_fire(self) -> None:
        self.assertTrue(wait_blocked_1m_cci(10.0, 5.0, 8.0, 3.0))

    def test_one_fail(self) -> None:
        self.assertFalse(wait_blocked_1m_cci(10.0, 5.0, 2.0, 3.0))

    def test_equal_line(self) -> None:
        self.assertFalse(wait_blocked_1m_cci(10.0, 10.0, 8.0, 3.0))

    def test_missing(self) -> None:
        self.assertFalse(wait_blocked_1m_cci(float("nan"), 5.0, 8.0, 3.0))
        self.assertFalse(wait_blocked_1m_cci(10.0, 5.0, float("nan"), 3.0))

    def test_no_downside_flip(self) -> None:
        self.assertFalse(wait_blocked_1m_cci(-10.0, -5.0, -8.0, -3.0))


class Lock11UnitTests(unittest.TestCase):
    def test_fire(self) -> None:
        self.assertTrue(wait_blocked_15m_cci(60.0, 40.0, 80.0, 55.0))

    def test_one_fail(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(60.0, 40.0, 80.0, 90.0))
        self.assertFalse(wait_blocked_15m_cci(60.0, 40.0, 40.0, 20.0))

    def test_equal_line(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(60.0, 60.0, 80.0, 55.0))

    def test_missing(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(float("nan"), 40.0, 80.0, 55.0))

    def test_below_50_is_off(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(40.0, 10.0, 30.0, 5.0))

    def test_no_downside_flip(self) -> None:
        self.assertFalse(wait_blocked_15m_cci(-60.0, -40.0, -80.0, -55.0))


class WaitMaskGuardTests(unittest.TestCase):
    def test_empty_a_legal_leaves_wait(self) -> None:
        only_wait = np.array([True, False, False], dtype=np.bool_)
        out = apply_lock9_wait(only_wait, True)
        self.assertTrue(out[0])
        self.assertFalse(bool(np.any(out[1:])))


class Lock10MaskTests(unittest.TestCase):
    def test_fire_wait_illegal_opens_and_close_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 5.0, 8.0, 3.0)
        env.positions.append(Position("US30", 1, 1, 1.0, 100.0))
        env.books["US30"][2]["fast_close"][i] = 100.0
        env.books["US30"][2]["fast_close"][i - 10] = 100.0
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))
        self.assertTrue(bool(m[CLOSE_ALL]))
        self.assertTrue(bool(m[2]))

    def test_one_fail_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 5.0, 2.0, 3.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_equal_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 10.0, 8.0, 3.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_missing_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        book = env.books["US30"][1]
        book["fast_cci30"][i] = 10.0
        book["fast_cci30"][i - 2] = 5.0
        book["fast_cci100"][i] = np.nan
        book["fast_cci100"][i - 2] = 3.0
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_empty_a_legal_off(self) -> None:
        env, i = _armed_env(hour=3)
        _set_cci_shift(env.books["US30"][1], i, 2, 10.0, 5.0, 8.0, 3.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))
        self.assertFalse(bool(np.any(m[1:])))

    def test_no_downside_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][1], i, 2, -10.0, -5.0, -8.0, -3.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))


class Lock11MaskTests(unittest.TestCase):
    def test_fire_wait_illegal_opens_and_close_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 40.0, 80.0, 55.0)
        env.positions.append(Position("US30", 1, 1, 1.0, 100.0))
        env.books["US30"][2]["fast_close"][i] = 100.0
        env.books["US30"][2]["fast_close"][i - 10] = 100.0
        m = env.mask()
        self.assertFalse(bool(m[WAIT]))
        self.assertTrue(bool(np.any(m[env.open_start :])))
        self.assertTrue(bool(m[CLOSE_ALL]))
        self.assertTrue(bool(m[2]))

    def test_one_fail_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 40.0, 40.0, 20.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_equal_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 60.0, 80.0, 55.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_missing_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        book = env.books["US30"][3]
        book["fast_cci30"][i] = 60.0
        book["fast_cci30"][i - 30] = 40.0
        book["fast_cci100"][i] = np.nan
        book["fast_cci100"][i - 30] = 55.0
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))

    def test_empty_a_legal_off(self) -> None:
        env, i = _armed_env(hour=3)
        _set_cci_shift(env.books["US30"][3], i, 30, 60.0, 40.0, 80.0, 55.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))
        self.assertFalse(bool(np.any(m[1:])))

    def test_no_downside_wait_legal(self) -> None:
        env, i = _armed_env(hour=10)
        _set_cci_shift(env.books["US30"][3], i, 30, -60.0, -40.0, -80.0, -55.0)
        m = env.mask()
        self.assertTrue(bool(m[WAIT]))


if __name__ == "__main__":
    unittest.main()
