"""Train a small masked RL bot and write progress pictures."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from rl.agent import MaskedPolicy
from rl.config import ACTION_NAMES, SETS
from rl.data import find_csv_files, load_all_sets, load_m1, pip_size, symbol_from_path
from rl.env import MaskedTradeEnv
from rl.plots import plot_actions, plot_equity, plot_locks, plot_mask_rate, plot_reward, write_report

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RUNS = ROOT / "runs" / "quick"


def pick_csv(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.exists():
            raise FileNotFoundError(path)
        return path
    files = find_csv_files(DATA)
    if not files:
        raise FileNotFoundError(
            f"No CSV in {DATA}. Put the Drive files there or run: python download_data.py"
        )
    preferred = [p for p in files if "EURUSD" in p.name.upper()]
    return (preferred or files)[0]


def run_episode(env: MaskedTradeEnv, policy: MaskedPolicy, rng: np.random.Generator, train: bool) -> dict:
    obs, mask = env.reset(rng=rng)
    batch = []
    actions: list[int] = []
    hit_counter: Counter[str] = Counter()
    buy_blocked = 0
    sell_blocked = 0
    steps = 0
    while True:
        action, logp, value = policy.act(obs, mask, rng)
        next_obs, reward, done, info = env.step(action)
        batch.append({"obs": obs, "mask": mask, "action": action, "reward": reward, "value": value, "logp": logp})
        actions.append(info["action"])
        for name, fired in info["hits"].items():
            if fired:
                hit_counter[name] += 1
        buy_blocked += int(not info["buy_ok"])
        sell_blocked += int(not info["sell_ok"])
        steps += 1
        obs, mask = next_obs, env.mask()
        if done:
            break
    stats = {}
    if train:
        stats = policy.update(batch)
    pip_equity = env.equity / env.pip
    return {
        "reward": float(sum(b["reward"] for b in batch)),
        "equity_pips": float(pip_equity),
        "set_id": env.set_id,
        "actions": actions,
        "hits": hit_counter,
        "buy_block_pct": 100.0 * buy_blocked / max(steps, 1),
        "sell_block_pct": 100.0 * sell_blocked / max(steps, 1),
        "steps": steps,
        **stats,
    }


def eval_curve(env: MaskedTradeEnv, policy: MaskedPolicy, rng: np.random.Generator, set_id: int) -> list[float]:
    obs, mask = env.reset(set_id=set_id, rng=rng)
    curve = [0.0]
    while True:
        action, _, _ = policy.act(obs, mask, rng)
        obs, _, done, info = env.step(action)
        mask = env.mask()
        curve.append(info["equity"] / env.pip)
        if done:
            break
    return curve


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--csv", default=None)
    p.add_argument("--episodes", type=int, default=180)
    p.add_argument("--episode-len", type=int, default=256)
    p.add_argument("--days", type=int, default=400, help="use last N days, 0 = all")
    args = p.parse_args()

    RUNS.mkdir(parents=True, exist_ok=True)
    csv_path = pick_csv(args.csv)
    symbol = symbol_from_path(csv_path)
    print(f"file   {csv_path.name}")
    print(f"symbol {symbol}")

    m1 = load_m1(csv_path)
    if args.days and args.days > 0:
        start = m1.index.max() - pd_timed(args.days)
        m1 = m1.loc[m1.index >= start]
    print(f"M1 bars {len(m1):,}   {m1.index.min()} -> {m1.index.max()}")

    frames = load_all_sets(m1)
    env = MaskedTradeEnv(frames, pip=pip_size(symbol), episode_len=args.episode_len)
    policy = MaskedPolicy(env.obs_size)
    rng = np.random.default_rng(7)

    rewards = []
    buy_pct = []
    sell_pct = []
    all_actions: list[int] = []
    all_hits: Counter[str] = Counter()
    by_set: Counter[int] = Counter()

    print("training (locks ON)...")
    for ep in range(1, args.episodes + 1):
        out = run_episode(env, policy, rng, train=True)
        rewards.append(out["reward"])
        buy_pct.append(out["buy_block_pct"])
        sell_pct.append(out["sell_block_pct"])
        all_actions.extend(out["actions"])
        all_hits.update(out["hits"])
        by_set[out["set_id"]] += 1
        if ep == 1 or ep % 15 == 0 or ep == args.episodes:
            print(
                f"  ep {ep:3d}/{args.episodes}  set {out['set_id']}  "
                f"reward {out['reward']:+7.3f}  pips {out['equity_pips']:+8.1f}  "
                f"buy-lock {out['buy_block_pct']:.0f}%  sell-lock {out['sell_block_pct']:.0f}%"
            )

    policy.save(RUNS / "policy.npz")

    eval_set = 2 if 2 in frames else int(next(iter(frames)))
    curve = eval_curve(env, policy, np.random.default_rng(21), eval_set)

    plot_reward(RUNS / "reward.png", rewards)
    plot_equity(RUNS / "equity.png", curve, f"One eval run  (set {eval_set}  {SETS[eval_set]['fast']})")
    plot_locks(RUNS / "locks.png", dict(all_hits), total=max(len(all_actions), 1))
    plot_actions(RUNS / "actions.png", all_actions)
    plot_mask_rate(RUNS / "mask_rate.png", buy_pct, sell_pct)

    early = float(np.mean(rewards[:20])) if rewards else 0.0
    late = float(np.mean(rewards[-20:])) if rewards else 0.0
    lines = [
        f"Symbol: {symbol}",
        f"Episodes: {args.episodes}",
        f"Early reward (first 20): {early:+.3f}",
        f"Late reward (last 20): {late:+.3f}",
        f"Sets used: {dict(by_set)}",
        f"Lock hits: {dict(all_hits)}",
        "Daily target / daily risk inputs are not in this first run.",
    ]
    write_report(RUNS / "report.html", [
        RUNS / "reward.png",
        RUNS / "equity.png",
        RUNS / "locks.png",
        RUNS / "actions.png",
        RUNS / "mask_rate.png",
    ], lines)

    print("")
    print("pictures:")
    print(f"  {RUNS / 'report.html'}")
    for name in ("reward.png", "equity.png", "locks.png", "actions.png", "mask_rate.png"):
        print(f"  {RUNS / name}")
    print(f"early {early:+.3f}   late {late:+.3f}")


def pd_timed(days: int):
    import pandas as pd

    return pd.Timedelta(days=days)


if __name__ == "__main__":
    main()
