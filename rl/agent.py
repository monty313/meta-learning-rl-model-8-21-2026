"""Small masked softmax policy. REINFORCE + baseline."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from rl.close_bonus import extra_from_step
from rl.config import HOLD, INITIAL_BALANCE, LADDER_GOAL_PCT

# _obs header is sin, cos, goal_frac, ... (Eyes cameras append after this).
_GOAL_FRAC_OBS = 2
# Learn locks 2.5% of $10k. obs[2] is marked/goal_cash; scale back to dollars.
_GOAL_CASH = INITIAL_BALANCE * LADDER_GOAL_PCT


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - np.max(logits)
    e = np.exp(z)
    return e / np.sum(e)


class MaskedPolicy:
    def __init__(self, obs_size: int, hidden: int = 32, seed: int = 7, n_actions: int = 3) -> None:
        rng = np.random.default_rng(seed)
        scale = 0.15
        self.n_actions = int(n_actions)
        self.w1 = rng.normal(0, scale, (obs_size, hidden)).astype(np.float64)
        self.b1 = np.zeros(hidden)
        self.w2 = rng.normal(0, scale, (hidden, self.n_actions)).astype(np.float64)
        self.b2 = np.zeros(self.n_actions)
        self.vw = rng.normal(0, scale, (obs_size,)).astype(np.float64)
        self.vb = 0.0
        self.lr = 0.002
        self.entropy_coef = 0.03
        self.hidden = hidden
        self.obs_size = obs_size

    def _forward(self, obs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        h = np.maximum(0.0, obs @ self.w1 + self.b1)
        logits = h @ self.w2 + self.b2
        return h, logits

    def act(self, obs: np.ndarray, mask: np.ndarray, rng: np.random.Generator) -> tuple[int, float, float]:
        obs = obs.astype(np.float64)
        h, logits = self._forward(obs)
        logits = np.where(mask, logits, -1e9)
        if not np.any(np.isfinite(logits) & mask):
            return HOLD, 0.0, float(obs @ self.vw + self.vb)
        probs = _softmax(logits)
        action = int(rng.choice(self.n_actions, p=probs))
        logp = float(np.log(max(probs[action], 1e-12)))
        value = float(obs @ self.vw + self.vb)
        return action, logp, value

    def closed_trade_pnl(self, batch: list[dict]) -> np.ndarray:
        """Return Substitution: per-bar fee-adjusted marked cash, not day-score.

        Why this method: REINFORCE climbs G_t. The env reward mixes a small
        cash path (goal_frac Δ, already after fees) with +1000 / streak /
        clamp / slap lumps. Substituting the learning return with Δ marked
        cash makes the gradient "did the trade win after fees." +1000 stays
        in the day score; it is not what the updater climbs. Not a z-score.

        Closed trades are not a batch field (consume() is off-limits). Fees
        already sit in the money path: open subtracts spread from daily_pnl;
        _pos_pnl / close subtract the other side. obs[2] is _goal_frac() =
        marked / goal_cash, recorded before the action. Consecutive diffs
        recover that cash without extras. EOD flatten is mark-to-market
        neutral, so the last bar (no next obs) is 0 — the open already
        holds the trade's marked PnL via WAIT collapse in assign_trade_credit.

        CLOSE BONUS (pay, not a lock): Credit reads the gate from BOOK
        series at close (5m i-10, 30m i-60, 15m i-30, 1h i-120). Never
        cci*_sma (+4). Never L7 i-5. Money gate is 10% of THAT DAY's
        runtime daily goal (daily_goal_pct * initial), not baked $250.
        Extra G_t is that close's cash Δ again. No cameras. No grow_obs.
        +1000 stays out of G_t.
        """
        n = len(batch)
        cash = np.zeros(n, dtype=np.float64)
        if n >= 2:
            prev = float(batch[0]["obs"][_GOAL_FRAC_OBS])
            for t in range(n - 1):
                nxt = float(batch[t + 1]["obs"][_GOAL_FRAC_OBS])
                cash[t] = (nxt - prev) * _GOAL_CASH
                prev = nxt
        for t, step in enumerate(batch):
            extra = extra_from_step(step, cash[t])
            if extra:
                cash[t] += extra
        return cash

    def assign_trade_credit(self, batch: list[dict], gamma: float = 0.99) -> np.ndarray:
        """Who feels the cash: the open/close, not EOD flatten/wait.

        Semi-MDP / decision-point MC. The scalar is closed_trade_pnl — fee-
        adjusted marked cash — not batch reward. WAIT is intra-option: each
        wait stretch is summed onto the preceding open/close, undiscounted.
        γ hops only across those decisions. +1000 / streak / clamp / slaps
        stay on the env day score and never enter G_t. A qualifying close
        bonus is already inside closed_trade_pnl (that close's cash again).
        Wait/flatten steps get return 0 so they do not keep a stamp.
        """
        n = len(batch)
        rets = np.zeros(n, dtype=np.float64)
        if n == 0:
            return rets
        rewards = self.closed_trade_pnl(batch)
        is_trade = np.array([int(b["action"]) != 0 for b in batch], dtype=bool)
        collapsed = np.zeros(n, dtype=np.float64)
        carry = 0.0
        for t in range(n - 1, -1, -1):
            if not is_trade[t]:
                carry += rewards[t]
            else:
                collapsed[t] = rewards[t] + carry
                carry = 0.0
        if not np.any(is_trade):
            collapsed[-1] = carry
            is_trade[-1] = True
        elif carry != 0.0:
            first = int(np.argmax(is_trade))
            collapsed[first] += carry
        run = 0.0
        for t in range(n - 1, -1, -1):
            if is_trade[t]:
                run = collapsed[t] + gamma * run
                rets[t] = run
        return rets

    def update(self, batch: list[dict]) -> dict[str, float]:
        """One REINFORCE step on a finished episode."""
        rets = self.assign_trade_credit(batch)

        gw1 = np.zeros_like(self.w1)
        gb1 = np.zeros_like(self.b1)
        gw2 = np.zeros_like(self.w2)
        gb2 = np.zeros_like(self.b2)
        gvw = np.zeros_like(self.vw)
        gvb = 0.0

        for b, Gt in zip(batch, rets):
            if int(b["action"]) == 0 and Gt == 0.0:
                continue
            obs = b["obs"].astype(np.float64)
            mask = b["mask"]
            action = b["action"]
            h, logits = self._forward(obs)
            logits = np.where(mask, logits, -1e9)
            probs = _softmax(logits)
            dlog = -probs
            dlog[action] += 1.0
            adv = Gt - b["value"]
            dlogits = dlog * adv
            if self.entropy_coef:
                logp_all = np.log(np.maximum(probs, 1e-12))
                ent = -float(np.sum(probs * logp_all))
                dlogits += self.entropy_coef * (-probs * (logp_all + ent))
            gw2 += np.outer(h, dlogits)
            gb2 += dlogits
            dh = (dlogits @ self.w2.T) * (h > 0)
            gw1 += np.outer(obs, dh)
            gb1 += dh
            # baseline
            gvw += obs * adv
            gvb += adv

        n = max(len(batch), 1)
        self.w1 += self.lr * gw1 / n
        self.b1 += self.lr * gb1 / n
        self.w2 += self.lr * gw2 / n
        self.b2 += self.lr * gb2 / n
        self.vw += self.lr * gvw / n
        self.vb += self.lr * gvb / n
        return {"ret_mean": float(np.mean(rets)), "adv_mean": float(np.mean(rets))}

    def weights(self) -> dict[str, np.ndarray]:
        return {"w1": self.w1, "b1": self.b1, "w2": self.w2, "b2": self.b2, "vw": self.vw, "vb": self.vb}

    def set_weights(self, blob: dict[str, np.ndarray]) -> None:
        self.w1 = np.asarray(blob["w1"], dtype=np.float64)
        self.b1 = np.asarray(blob["b1"], dtype=np.float64)
        self.w2 = np.asarray(blob["w2"], dtype=np.float64)
        self.b2 = np.asarray(blob["b2"], dtype=np.float64)
        self.vw = np.asarray(blob["vw"], dtype=np.float64)
        self.vb = float(blob["vb"])
        self.obs_size = int(self.w1.shape[0])
        self.hidden = int(self.w1.shape[1])
        self.n_actions = int(self.w2.shape[1])

    def grow_obs(self, obs_size: int) -> None:
        """Keep old input weights. New indicator eyes start small and random."""
        need = int(obs_size)
        have = int(self.w1.shape[0])
        if have == need:
            self.obs_size = need
            return
        if have > need:
            gap = have - need
            if have >= 8 + gap:
                self.w1 = np.concatenate([self.w1[:8], self.w1[8 + gap :]], axis=0)
                self.vw = np.concatenate([self.vw[:8], self.vw[8 + gap :]])
            else:
                self.w1 = self.w1[:need]
                self.vw = self.vw[:need]
            self.obs_size = need
            print(f"policy eyes  {have} -> {need}  (dropped old 15m block)")
            return
        rng = np.random.default_rng(7)
        hidden = int(self.w1.shape[1])
        w1 = rng.normal(0, 0.05, (need, hidden)).astype(np.float64)
        w1[:have] = self.w1
        vw = rng.normal(0, 0.05, (need,)).astype(np.float64)
        vw[:have] = self.vw
        self.w1 = w1
        self.vw = vw
        self.obs_size = need
        print(f"policy eyes  {have} -> {need}  (old weights kept)")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            path,
            w1=self.w1,
            b1=self.b1,
            w2=self.w2,
            b2=self.b2,
            vw=self.vw,
            vb=np.array([self.vb]),
        )
        meta = {"obs_size": self.obs_size, "hidden": self.hidden, "n_actions": self.n_actions}
        path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")

    def load(self, path: Path) -> None:
        blob = np.load(path)
        self.w1 = blob["w1"]
        self.b1 = blob["b1"]
        self.w2 = blob["w2"]
        self.b2 = blob["b2"]
        self.vw = blob["vw"]
        self.vb = float(blob["vb"][0])
        self.obs_size = int(self.w1.shape[0])
        self.hidden = int(self.w1.shape[1])
        self.n_actions = int(self.w2.shape[1])
