"""Small masked softmax policy. REINFORCE + baseline."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from rl.config import HOLD, INITIAL_BALANCE, LADDER_GOAL_PCT, SETS, SIZE_FRACS

# Eyes camera layout (same numbers as rl/goal_env.py). Copied so agent
# does not import goal_env / pandas. Used only to read path A/B at open.
_OBS_HEAD = 8
_OBS_SET_OLD = 26
_OBS_BOOK = 8
_OBS_5M = 10
_OBS_STATE = 4
_OBS_SET_NEW = 34

# _obs header is sin, cos, goal_frac, ... (Eyes cameras append after this).
_GOAL_FRAC_OBS = 2
# Learn locks 2.5% of $10k. obs[2] is marked/goal_cash; scale back to dollars.
_GOAL_CASH = INITIAL_BALANCE * LADDER_GOAL_PCT

# Path-weight on closed_trade_pnl climb (Tier 1). Not day/streak juice.
# Score weigh.csv: state_align = _set_state[0], state_against = _set_state[1] at open.
# A = align-at-open continuation: ×1.0
# B = against-at-open that later wins (stretch cash > 0): ×1.5  (against→align recovery)
# B that still loses: ×1.0  (do not boost dying against)
# Deep / flip / missing cameras: ×1.0 (untagged).
_PATH_A = 1.0
_PATH_B_WIN = 1.5
_PATH_B_LOSS = 1.0


def _n_symbols_from_obs(obs_size: int) -> int | None:
    """Infer n_symbols from Eyes camera width. None if pre-camera / unknown."""
    n_sets = len(SETS)
    per = n_sets * _OBS_SET_OLD + _OBS_5M + n_sets * _OBS_SET_NEW
    rem = int(obs_size) - _OBS_HEAD - _OBS_BOOK
    if per <= 0 or rem <= 0 or rem % per != 0:
        return None
    n_symbols = rem // per
    return n_symbols if n_symbols > 0 else None


def _open_sym_set(action: int, n_symbols: int) -> tuple[int, int] | None:
    """(symbol_i, set_i) for an open action. Same packing as GoalPortfolioEnv.decode."""
    n_sets = len(SETS)
    n_sizes = len(SIZE_FRACS)
    open_start = 2 + int(n_symbols)
    if int(action) < open_start:
        return None
    raw = int(action) - open_start
    raw //= n_sizes
    raw //= 2
    set_i = raw % n_sets
    symbol_i = raw // n_sets
    if not (0 <= symbol_i < n_symbols):
        return None
    return symbol_i, set_i


def _set_state_cameras(
    obs: np.ndarray, symbol_i: int, set_i: int, n_symbols: int
) -> tuple[float, float, float, float] | None:
    """Watch-vs-Anchor one-hot from Eyes _set_state cameras. Same read as Score weigh."""
    n_sets = len(SETS)
    vec = np.asarray(obs, dtype=np.float64).reshape(-1)
    think = _OBS_HEAD + n_symbols * n_sets * _OBS_SET_OLD + _OBS_BOOK + n_symbols * _OBS_5M
    total = think + n_symbols * n_sets * _OBS_SET_NEW
    if vec.size < total:
        return None
    start = think + (symbol_i * n_sets + set_i) * _OBS_SET_NEW
    chunk = vec[start + (_OBS_SET_NEW - _OBS_STATE) : start + _OBS_SET_NEW]
    if chunk.size < _OBS_STATE:
        return None
    return (float(chunk[0]), float(chunk[1]), float(chunk[2]), float(chunk[3]))


def _path_against_at_open(step: dict) -> bool | None:
    """True = B against-at-open, False = A align-at-open, None = not an A/B open."""
    obs = step.get("obs")
    if obs is None:
        return None
    vec = np.asarray(obs, dtype=np.float64).reshape(-1)
    n_symbols = _n_symbols_from_obs(vec.size)
    if n_symbols is None:
        return None
    decoded = _open_sym_set(int(step.get("action", 0)), n_symbols)
    if decoded is None:
        return None
    state = _set_state_cameras(vec, decoded[0], decoded[1], n_symbols)
    if state is None:
        return None
    align, against, _deep, _flip = state
    if against >= 0.5:
        return True
    if align >= 0.5:
        return False
    return None


def _is_open_action(step: dict) -> bool:
    obs = step.get("obs")
    if obs is None:
        return False
    n_symbols = _n_symbols_from_obs(np.asarray(obs).reshape(-1).size)
    if n_symbols is None:
        return False
    return _open_sym_set(int(step.get("action", 0)), n_symbols) is not None


def _path_weight_cash(batch: list[dict], cash: np.ndarray) -> np.ndarray:
    """Scale 9fd6d53 cash by path A/B. Segment = this open until the next open."""
    n = len(batch)
    if n == 0:
        return cash
    opens = [t for t in range(n) if _is_open_action(batch[t])]
    if not opens:
        return cash
    out = cash.copy()
    for i, t0 in enumerate(opens):
        t1 = opens[i + 1] if i + 1 < len(opens) else n
        against = _path_against_at_open(batch[t0])
        if against is None:
            continue
        trade_cash = float(np.sum(cash[t0:t1]))
        if against:
            mult = _PATH_B_WIN if trade_cash > 0.0 else _PATH_B_LOSS
        else:
            mult = _PATH_A
        if mult != 1.0:
            out[t0:t1] *= mult
    return out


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

        Path-weight (Tier 1) scales that same cash after recovery: A
        align-at-open ×1.0; B against-at-open win ×1.5; B loss ×1.0.
        Does not add day-hit / streak / +1000 into G_t.
        """
        n = len(batch)
        cash = np.zeros(n, dtype=np.float64)
        if n < 2:
            return cash
        prev = float(batch[0]["obs"][_GOAL_FRAC_OBS])
        for t in range(n - 1):
            nxt = float(batch[t + 1]["obs"][_GOAL_FRAC_OBS])
            cash[t] = (nxt - prev) * _GOAL_CASH
            prev = nxt
        return _path_weight_cash(batch, cash)

    def assign_trade_credit(self, batch: list[dict], gamma: float = 0.99) -> np.ndarray:
        """Who feels the cash: the open/close, not EOD flatten/wait.

        Semi-MDP / decision-point MC. The scalar is closed_trade_pnl — fee-
        adjusted marked cash — not batch reward. WAIT is intra-option: each
        wait stretch is summed onto the preceding open/close, undiscounted.
        γ hops only across those decisions. +1000 / streak / clamp / slaps
        stay on the env day score and never enter G_t. Wait/flatten steps
        get return 0 so they do not keep a stamp.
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
