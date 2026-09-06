"""Eyes dig JSONL from MaskedPolicy.update. Logging only — G_t / climb unchanged."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from rl.agent import ADV_PATH_DIG, GT_PATH_DIG, MaskedPolicy, _softmax
from rl.config import LADDER_GOAL_PCT, LADDER_RISK_START, SETS
from rl.goal_env import (
    CLOSE_ALL,
    OBS_SET_NEW,
    OBS_STATE,
    WAIT,
    GoalPortfolioEnv,
)
from rl.path_log import (
    PATH_A,
    PATH_AGAINST_OPEN,
    PATH_B,
    PATH_OTHER,
    attach_path_tags,
    open_path_tag,
    path_bucket,
)
from run_goal import _camera_layout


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


def _paint(env: GoalPortfolioEnv, set_id: int, bar_i: int, kind: str) -> None:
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


def _obs_with_state(
    env: GoalPortfolioEnv, set_id: int, bits: tuple[float, ...], goal_frac: float = 0.0
) -> np.ndarray:
    vec = np.zeros(env.obs_size, dtype=np.float64)
    vec[2] = goal_frac
    lay = _camera_layout(env.n_symbols, env.n_sets)
    set_i = list(SETS).index(int(set_id))
    start = lay["think"] + set_i * OBS_SET_NEW
    vec[start + (OBS_SET_NEW - OBS_STATE) : start + OBS_SET_NEW] = bits
    return vec


def _step(obs, action: int, n_actions: int, value: float = 0.0, reward: float = 0.0) -> dict:
    return {
        "obs": obs,
        "mask": np.ones(n_actions, dtype=bool),
        "action": action,
        "reward": reward,
        "value": value,
    }


def _legacy_reinforce(policy: MaskedPolicy, batch: list[dict]) -> None:
    """Frozen pre-dig update math. Must stay byte-equal on weights."""
    rets = policy.assign_trade_credit(batch)
    gw1 = np.zeros_like(policy.w1)
    gb1 = np.zeros_like(policy.b1)
    gw2 = np.zeros_like(policy.w2)
    gb2 = np.zeros_like(policy.b2)
    gvw = np.zeros_like(policy.vw)
    gvb = 0.0
    for b, Gt in zip(batch, rets):
        if int(b["action"]) == 0 and Gt == 0.0:
            continue
        obs = b["obs"].astype(np.float64)
        mask = b["mask"]
        action = b["action"]
        h, logits = policy._forward(obs)
        logits = np.where(mask, logits, -1e9)
        probs = _softmax(logits)
        dlog = -probs
        dlog[action] += 1.0
        adv = Gt - b["value"]
        dlogits = dlog * adv
        if policy.entropy_coef:
            logp_all = np.log(np.maximum(probs, 1e-12))
            ent = -float(np.sum(probs * logp_all))
            dlogits += policy.entropy_coef * (-probs * (logp_all + ent))
        gw2 += np.outer(h, dlogits)
        gb2 += dlogits
        dh = (dlogits @ policy.w2.T) * (h > 0)
        gw1 += np.outer(obs, dh)
        gb1 += dh
        gvw += obs * adv
        gvb += adv
    n = max(len(batch), 1)
    policy.w1 += policy.lr * gw1 / n
    policy.b1 += policy.lr * gb1 / n
    policy.w2 += policy.lr * gw2 / n
    policy.b2 += policy.lr * gb2 / n
    policy.vw += policy.lr * gvw / n
    policy.vb += policy.lr * gvb / n


class AdvPathDigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.env = GoalPortfolioEnv(_fake_universe())
        self.env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
        self.open_buy = _open_action(self.env, set_id=1, side=1)
        self.tmp = tempfile.TemporaryDirectory()
        self.dig = Path(self.tmp.name) / "adv_path_dig.jsonl"
        self.gt_dig = Path(self.tmp.name) / "gt_path_dig.jsonl"
        import rl.agent as agent_mod

        self._orig_adv = ADV_PATH_DIG
        self._orig_gt = GT_PATH_DIG
        agent_mod.ADV_PATH_DIG = self.dig
        agent_mod.GT_PATH_DIG = self.gt_dig

    def tearDown(self) -> None:
        import rl.agent as agent_mod

        agent_mod.ADV_PATH_DIG = self._orig_adv
        agent_mod.GT_PATH_DIG = self._orig_gt
        self.tmp.cleanup()

    def _policy(self) -> MaskedPolicy:
        return MaskedPolicy(self.env.obs_size, hidden=64, n_actions=self.env.n_actions)

    def _cash_batch(self, kinds: list[str], fracs: list[float]) -> list[dict]:
        for bar_i, kind in enumerate(kinds):
            _paint(self.env, 1, bar_i, kind)
        actions = [self.open_buy] + [WAIT] * (len(kinds) - 2) + [CLOSE_ALL]
        return [
            _step(
                _obs_with_state(self.env, 1, ALIGN, goal_frac=frac),
                action,
                self.env.n_actions,
                value=0.25,
            )
            for frac, action in zip(fracs, actions)
        ]

    def test_path_buckets(self) -> None:
        self.assertEqual(path_bucket([ALIGN, ALIGN, ALIGN]), PATH_A)
        self.assertEqual(path_bucket([AGAINST, AGAINST, ALIGN]), PATH_B)
        self.assertEqual(path_bucket([AGAINST, AGAINST, AGAINST]), PATH_AGAINST_OPEN)
        self.assertEqual(path_bucket([DEEP, DEEP]), PATH_OTHER)
        self.assertIsNone(path_bucket([None, None]))
        self.assertEqual(open_path_tag(1, 0, 0), PATH_A)
        self.assertEqual(open_path_tag(0, 1, 1), PATH_B)
        self.assertEqual(open_path_tag(0, 1, 0), PATH_AGAINST_OPEN)
        self.assertEqual(open_path_tag(0, 0, 0), PATH_OTHER)

    def test_attach_does_not_write_reward_or_gt_inputs(self) -> None:
        batch = self._cash_batch(["ALIGN", "ALIGN", "ALIGN"], [0.0, 0.4, 0.4])
        rewards = [b["reward"] for b in batch]
        obs2 = [float(b["obs"][2]) for b in batch]
        actions = [b["action"] for b in batch]
        attach_path_tags(self.env, batch)
        self.assertEqual([b["reward"] for b in batch], rewards)
        self.assertEqual([float(b["obs"][2]) for b in batch], obs2)
        self.assertEqual([b["action"] for b in batch], actions)
        self.assertEqual(batch[0]["path_tag"], PATH_A)

    def test_update_writes_jsonl_and_path_split(self) -> None:
        batch = self._cash_batch(["AGAINST", "AGAINST", "ALIGN"], [0.0, 0.1, 0.4])
        policy = self._policy()
        policy.update(batch, env=self.env, day_i=0)
        self.assertTrue(self.dig.exists())
        rec = json.loads(self.dig.read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn("mean_abs_adv", rec)
        self.assertIn("H", rec)
        self.assertIn("frac_adv_pos", rec)
        self.assertIn(PATH_B, rec)
        for key in ("mean_abs_adv", "H", "frac_adv_pos"):
            self.assertIn(key, rec[PATH_B])
        self.assertGreaterEqual(rec["H"], 0.0)
        self.assertGreaterEqual(rec["frac_adv_pos"], 0.0)
        self.assertLessEqual(rec["frac_adv_pos"], 1.0)

    def test_align_no_turnback_split(self) -> None:
        batch = self._cash_batch(["ALIGN", "ALIGN", "ALIGN"], [0.0, 0.3, 0.3])
        policy = self._policy()
        policy.update(batch, env=self.env, day_i=0)
        rec = json.loads(self.dig.read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn(PATH_A, rec)
        self.assertIn("mean_abs_adv", rec[PATH_A])
        self.assertIn("H", rec[PATH_A])
        self.assertIn("frac_adv_pos", rec[PATH_A])

    def test_update_without_tags_has_no_split(self) -> None:
        batch = self._cash_batch(["ALIGN", "ALIGN", "ALIGN"], [0.0, 0.2, 0.2])
        policy = self._policy()
        policy.update(batch)
        rec = json.loads(self.dig.read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn("mean_abs_adv", rec)
        self.assertIn("H", rec)
        self.assertIn("frac_adv_pos", rec)
        self.assertNotIn(PATH_A, rec)
        self.assertNotIn(PATH_B, rec)
        self.assertNotIn(PATH_AGAINST_OPEN, rec)
        self.assertNotIn(PATH_OTHER, rec)
        self.assertTrue(all("path_tag" not in step for step in batch))
        self.assertFalse(self.gt_dig.exists())

    def test_learning_math_unchanged(self) -> None:
        batch = self._cash_batch(["AGAINST", "ALIGN", "ALIGN"], [0.0, 0.2, 0.5])
        live = self._policy()
        frozen = self._policy()
        frozen.set_weights(live.weights())
        gt_before = live.assign_trade_credit(batch)
        cash_before = live.closed_trade_pnl(batch)
        live.update(batch, env=self.env, epoch=47, day="2024-01-02", day_i=0)
        gt_after = live.assign_trade_credit(batch)
        cash_after = live.closed_trade_pnl(batch)
        self.assertTrue(np.allclose(gt_before, gt_after))
        self.assertTrue(np.allclose(cash_before, cash_after))
        _legacy_reinforce(frozen, batch)
        self.assertTrue(np.allclose(live.w1, frozen.w1))
        self.assertTrue(np.allclose(live.b1, frozen.b1))
        self.assertTrue(np.allclose(live.w2, frozen.w2))
        self.assertTrue(np.allclose(live.b2, frozen.b2))
        self.assertTrue(np.allclose(live.vw, frozen.vw))
        self.assertAlmostEqual(live.vb, frozen.vb)
        self.assertTrue(all("path_tag" not in step for step in batch))
        self.assertNotIn("path_tag", frozen.weights())

    def test_open_sidecar_after_credit(self) -> None:
        batch = self._cash_batch(["AGAINST", "AGAINST", "ALIGN"], [0.0, 0.1, 0.4])
        policy = self._policy()
        gt = policy.assign_trade_credit(batch)
        policy.update(batch, env=self.env, epoch=48, day="2024-01-03", day_i=0)
        self.assertTrue(self.gt_dig.exists())
        rows = [json.loads(line) for line in self.gt_dig.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 1)
        rec = rows[0]
        for key in (
            "path_tag",
            "against_then_align",
            "bars_against",
            "state_align",
            "state_against",
            "Gt",
            "adv",
            "V",
            "epoch",
            "day",
            "set",
            "side",
            "step_k",
            "symbol",
        ):
            self.assertIn(key, rec)
        self.assertEqual(rec["path_tag"], PATH_B)
        self.assertEqual(rec["against_then_align"], 1)
        self.assertEqual(rec["bars_against"], 2)
        self.assertEqual(rec["state_align"], 0)
        self.assertEqual(rec["state_against"], 1)
        self.assertEqual(rec["Gt"], float(gt[0]))
        self.assertEqual(rec["V"], 0.25)
        self.assertAlmostEqual(rec["adv"], float(gt[0]) - 0.25)
        self.assertEqual(rec["epoch"], 48)
        self.assertEqual(rec["day"], "2024-01-03")
        self.assertEqual(rec["set"], 1)
        self.assertEqual(rec["side"], "buy")
        self.assertEqual(rec["step_k"], 0)
        self.assertEqual(rec["symbol"], "US30")
        kinds = {int(batch[r["step_k"]]["action"]) for r in rows}
        self.assertTrue(all(self.env.decode(a).get("kind") == "open" for a in kinds))

    def test_open_sidecar_path_tags(self) -> None:
        cases = [
            (["ALIGN", "ALIGN", "ALIGN"], PATH_A, 0),
            (["AGAINST", "AGAINST", "ALIGN"], PATH_B, 1),
            (["AGAINST", "AGAINST", "AGAINST"], PATH_AGAINST_OPEN, 0),
            (["OTHER", "OTHER", "OTHER"], PATH_OTHER, 0),
        ]
        for kinds, tag, ata in cases:
            self.gt_dig.write_text("", encoding="utf-8")
            batch = self._cash_batch(kinds, [0.0, 0.1, 0.2])
            self._policy().update(batch, env=self.env, epoch=1, day="2024-01-02", day_i=0)
            rec = json.loads(self.gt_dig.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(rec["path_tag"], tag, kinds)
            self.assertEqual(rec["against_then_align"], ata)

    def test_sidecar_reads_book_not_obs_slots(self) -> None:
        batch = self._cash_batch(["AGAINST", "AGAINST", "ALIGN"], [0.0, 0.1, 0.4])
        for step in batch:
            step["obs"] = _obs_with_state(self.env, 1, ALIGN, goal_frac=float(step["obs"][2]))
        self._policy().update(batch, env=self.env, epoch=1, day="2024-01-02", day_i=0)
        rec = json.loads(self.gt_dig.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(rec["path_tag"], PATH_B)
        self.assertEqual(rec["state_against"], 1)
        self.assertEqual(rec["state_align"], 0)


if __name__ == "__main__":
    unittest.main()
