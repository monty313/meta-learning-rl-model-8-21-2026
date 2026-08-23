"""Windows-safe workers: one process per CPU, one day per job."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from rl.live_io import write_live

_WORKER: dict = {}


def clamp_day_score(batch: list, passed: bool) -> float:
    """Won day cannot be negative. Lost day cannot be positive."""
    if not batch:
        return 0.0
    total = float(sum(float(step["reward"]) for step in batch))
    if passed and total < 0.0:
        batch[-1]["reward"] = float(batch[-1]["reward"]) - total
        total = 0.0
    elif (not passed) and total > 0.0:
        batch[-1]["reward"] = float(batch[-1]["reward"]) - total
        total = 0.0
    return total


def _one_thread() -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["NUMEXPR_NUM_THREADS"] = "1"
    os.environ["MPLBACKEND"] = "Agg"


def learn_worker_init(data_dir: str, days: int) -> None:
    _one_thread()
    from rl.config import LADDER_GOAL_PCT, LADDER_RISK_START
    from rl.goal_env import GoalPortfolioEnv
    from rl.universe import load_universe

    env = GoalPortfolioEnv(load_universe(Path(data_dir), days=int(days)))
    env.simple_learn = True
    env.one_size = True
    env.stop_day_on_lines = True
    env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
    _WORKER["env"] = env


def learn_worker_day(job: dict) -> dict:
    from rl.agent import MaskedPolicy
    from rl.config import LADDER_GOAL_PCT, LADDER_RISK_START

    env = _WORKER["env"]
    env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
    policy = MaskedPolicy(env.obs_size, hidden=64, n_actions=env.n_actions)
    policy.entropy_coef = 0.03
    policy.set_weights(job["weights"])
    rng = np.random.default_rng(int(job["seed"]))
    obs, mask = env.reset_day(int(job["day_i"]))
    batch = []
    info = {}
    bar = 0
    while True:
        action, logp, value = policy.act(obs, mask, rng)
        nxt, reward, done, info = env.step(action)
        if done or bar % 64 == 0:
            write_live(
                info,
                int(job.get("epoch", 0)),
                extra={
                    "mode": "learn",
                    "goal_line_pct": 100.0 * LADDER_GOAL_PCT,
                    "risk_line_pct": 100.0 * LADDER_RISK_START,
                    "day_i": int(job["day_i"]),
                    "n_days": int(job.get("n_days", 0)),
                    "result": "learn",
                    "trade_wins": int(info.get("day_trade_wins") or 0),
                    "trade_n": int(info.get("day_trade_n") or 0),
                },
                persist=False,
            )
        batch.append(
            {
                "obs": obs,
                "mask": mask,
                "action": action,
                "reward": reward,
                "bonus": float(info.get("step_bonus", 0.0)),
                "value": value,
                "logp": logp,
                "close_bonus": info.get("close_bonus"),
            }
        )
        obs, mask = nxt, env.mask()
        bar += 1
        if done:
            break
    info = dict(info)
    passed = bool(info.get("goal_hit")) and not bool(info.get("breached"))
    if passed:
        for step in batch:
            step["reward"] = float(step["reward"]) + float(step.get("bonus", 0.0))
    info["reward"] = clamp_day_score(batch, passed)
    return {"day_i": int(job["day_i"]), "batch": batch, "info": info}
