"""Small masked softmax policy. REINFORCE + baseline."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from rl.config import HOLD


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

    def update(self, batch: list[dict]) -> dict[str, float]:
        """One REINFORCE step on a finished episode."""
        rewards = np.array([b["reward"] for b in batch], dtype=np.float64)
        rets = np.zeros_like(rewards)
        run = 0.0
        gamma = 0.99
        for t in range(len(rewards) - 1, -1, -1):
            run = rewards[t] + gamma * run
            rets[t] = run

        gw1 = np.zeros_like(self.w1)
        gb1 = np.zeros_like(self.b1)
        gw2 = np.zeros_like(self.w2)
        gb2 = np.zeros_like(self.b2)
        gvw = np.zeros_like(self.vw)
        gvb = 0.0

        for b, Gt in zip(batch, rets):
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
