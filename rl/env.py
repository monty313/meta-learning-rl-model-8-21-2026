"""One-bar trading env. Illegal buy/sell are removed from the action set."""

from __future__ import annotations

import numpy as np
import pandas as pd

from rl.config import BUY, HOLD, SELL
from rl.locks import precompute_masks

FEATURE_KEYS = [
    "fast_close",
    "fast_bb20_mid",
    "fast_bb200_mid",
    "fast_cci10",
    "fast_cci100",
    "fast_cci10_sma",
    "fast_cci100_sma",
    "fast_high_sma",
    "fast_low_sma",
    "mid_close",
    "mid_cci10",
    "mid_cci100",
    "mid_cci10_sma",
    "mid_cci100_sma",
    "mid_high_sma",
    "mid_low_sma",
    "slow_close",
    "slow_cci10",
    "slow_cci100",
    "slow_cci10_sma",
    "slow_cci100_sma",
    "slow_high_sma",
    "slow_low_sma",
]


def _safe_div(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    return num / np.where(np.abs(den) < 1e-12, 1.0, den)


class MaskedTradeEnv:
    def __init__(
        self,
        frames: dict[int, pd.DataFrame],
        pip: float,
        episode_len: int = 256,
        cost_pips: float = 1.0,
        set_ids: tuple[int, ...] | None = None,
    ) -> None:
        self.frames = frames
        self.pip = pip
        self.episode_len = episode_len
        self.cost = cost_pips * pip
        self.set_ids = set_ids or tuple(sorted(frames))
        self.packed: dict[int, dict[str, np.ndarray]] = {}
        for set_id, df in frames.items():
            buy_ok, sell_ok, hits = precompute_masks(df, set_id)
            store = {c: df[c].to_numpy(dtype=np.float64) for c in FEATURE_KEYS if c in df.columns}
            store["buy_ok"] = buy_ok.astype(np.bool_)
            store["sell_ok"] = sell_ok.astype(np.bool_)
            store["ret"] = np.diff(store["fast_close"], prepend=store["fast_close"][:1])
            for name, flag in hits.items():
                store[f"hit_{name}"] = flag.astype(np.bool_)
            self.packed[set_id] = store
        self.obs_size = 16
        self.set_id = int(self.set_ids[0])
        self.i = 0
        self.end = 0
        self.pos = 0.0
        self.equity = 0.0

    def _obs(self) -> np.ndarray:
        d = self.packed[self.set_id]
        i = self.i
        fc = d["fast_close"][i]
        bb_w = np.abs(d["fast_bb20_mid"][i] - d["fast_bb200_mid"][i]) + self.pip
        obs = np.array(
            [
                _safe_div(np.array([fc - d["fast_bb20_mid"][i]]), np.array([bb_w]))[0],
                _safe_div(np.array([fc - d["fast_bb200_mid"][i]]), np.array([bb_w]))[0],
                np.tanh(d["fast_cci10"][i] / 100.0),
                np.tanh(d["fast_cci100"][i] / 100.0),
                np.tanh(d["fast_cci10_sma"][i] / 100.0),
                np.tanh(d["fast_cci100_sma"][i] / 100.0),
                np.tanh((fc - d["fast_high_sma"][i]) / (self.pip * 20)),
                np.tanh((fc - d["fast_low_sma"][i]) / (self.pip * 20)),
                np.tanh(d["mid_cci10"][i] / 100.0),
                np.tanh(d["mid_cci100"][i] / 100.0),
                np.tanh((d["mid_close"][i] - d["mid_high_sma"][i]) / (self.pip * 20)),
                np.tanh(d["slow_cci10"][i] / 100.0),
                np.tanh(d["slow_cci100"][i] / 100.0),
                np.tanh((d["slow_close"][i] - d["slow_high_sma"][i]) / (self.pip * 20)),
                self.pos,
                np.tanh(d["ret"][i] / (self.pip * 10)),
            ],
            dtype=np.float32,
        )
        return np.nan_to_num(obs, nan=0.0, posinf=0.0, neginf=0.0)

    def mask(self) -> np.ndarray:
        d = self.packed[self.set_id]
        out = np.ones(3, dtype=np.bool_)
        out[BUY] = bool(d["buy_ok"][self.i])
        out[SELL] = bool(d["sell_ok"][self.i])
        out[HOLD] = True
        return out

    def lock_hits_at(self, i: int | None = None) -> dict[str, bool]:
        d = self.packed[self.set_id]
        i = self.i if i is None else i
        return {k[4:]: bool(v[i]) for k, v in d.items() if k.startswith("hit_")}

    def reset(self, set_id: int | None = None, rng: np.random.Generator | None = None) -> tuple[np.ndarray, np.ndarray]:
        rng = rng or np.random.default_rng()
        self.set_id = int(set_id if set_id is not None else rng.choice(self.set_ids))
        n = len(self.packed[self.set_id]["fast_close"])
        max_start = max(1, n - self.episode_len - 2)
        self.i = int(rng.integers(0, max_start))
        self.end = min(self.i + self.episode_len, n - 1)
        self.pos = 0.0
        self.equity = 0.0
        return self._obs(), self.mask()

    def step(self, action: int) -> tuple[np.ndarray, float, bool, dict]:
        m = self.mask()
        if action == BUY and not m[BUY]:
            action = HOLD
        if action == SELL and not m[SELL]:
            action = HOLD

        target = {HOLD: 0.0, BUY: 1.0, SELL: -1.0}[action]
        d = self.packed[self.set_id]
        nxt = self.i + 1
        move = d["fast_close"][nxt] - d["fast_close"][self.i]
        turn = abs(target - self.pos) * self.cost
        reward = (self.pos * move) - turn
        self.pos = target
        self.equity += reward
        self.i = nxt
        done = self.i >= self.end
        info = {
            "set_id": self.set_id,
            "equity": self.equity,
            "action": action,
            "buy_ok": bool(d["buy_ok"][self.i - 1]),
            "sell_ok": bool(d["sell_ok"][self.i - 1]),
            "hits": self.lock_hits_at(self.i - 1),
        }
        return self._obs(), float(reward / (self.pip * 10.0)), done, info
