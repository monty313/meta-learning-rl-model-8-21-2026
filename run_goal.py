"""Train the multi-symbol goal bot. Stop anytime. Continue with --resume."""

from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from rl.agent import MaskedPolicy
from rl.config import (
    INITIAL_BALANCE,
    LADDER_GOAL_PCT,
    LADDER_RISK_START,
    LADDER_STUCK_TRIES,
    SETS,
)
from rl.goal_env import (
    OBS_5M,
    OBS_BOOK,
    OBS_HEAD,
    OBS_SET_NEW,
    OBS_SET_OLD,
    OBS_STATE,
    GoalPortfolioEnv,
)
from rl.goal_plots import (
    plot_eod_pct,
    plot_equity,
    plot_goal_hit,
    plot_reward,
    plot_streak,
    write_goal_report,
)
from rl.ladder import reset_risk, tighter_risk
from rl.learn_work import clamp_day_score
from rl.live_io import install_live_page, write_live
from rl.loss_map import append_closed_trades, write_loss_snapshot
from rl.rewards import ensure_file, load_rewards
from rl.universe import load_universe

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RUNS = ROOT / "runs" / "goal"
EOD_CSV = RUNS / "eod.csv"
LADDER_CSV = RUNS / "ladder.csv"
CKPT = RUNS / "policy.npz"
META = RUNS / "checkpoint.json"
RNG_PKL = RUNS / "rng.pkl"
LEARN_CSV = RUNS / "learn.csv"
LEARN_CKPT = RUNS / "learn_policy.npz"
LEARN_META = RUNS / "learn_checkpoint.json"
LEARN_RNG = RUNS / "learn_rng.pkl"
LOSS_CSV = RUNS / "losses.csv"
LOSS_JSON = RUNS / "losses.json"
LOSS_PNG = RUNS / "losses.png"
WEIGH_CSV = RUNS / "weigh.csv"
FIELDS = ["epoch", "day", "goal_pct", "goal_frac", "hit", "breach", "streak", "reward", "equity"]
LEARN_FIELDS = FIELDS + [
    "trade_wr",
    "day_wr",
    "trade_wins",
    "trade_n",
    "max_dd",
    "weigh_n",
    "weigh_against",
    "weigh_align",
    "weigh_deep",
    "weigh_flip",
    "weigh_buy",
    "weigh_sell",
    "cut_loser",
]
LADDER_FIELDS = FIELDS + ["result", "risk_pct", "try_n", "resets", "best_risk"]
WEIGH_FIELDS = [
    "epoch",
    "day",
    "set",
    "side",
    "state_align",
    "state_against",
    "state_deep",
    "state_flip",
    "closed_pnl",
    "against_then_align",
    "bars_against",
]


def _camera_layout(n_symbols: int, n_sets: int) -> dict[str, int]:
    """Eyes e629c0b camera offsets. Old 112-wide obs ends at the book start."""
    book = OBS_HEAD + n_symbols * n_sets * OBS_SET_OLD
    five = book + OBS_BOOK
    think = five + n_symbols * OBS_5M
    total = think + n_symbols * n_sets * OBS_SET_NEW
    return {"book": book, "five": five, "think": think, "total": total}


def _as_obs(obs) -> np.ndarray | None:
    if obs is None:
        return None
    return np.asarray(obs, dtype=np.float64).reshape(-1)


def _set_state_at(
    obs, set_id: int, symbol_i: int, n_symbols: int, n_sets: int
) -> tuple[float, float, float, float] | None:
    """Watch-vs-Anchor one-hot from _set_state cameras. None if pre-camera obs."""
    vec = _as_obs(obs)
    lay = _camera_layout(n_symbols, n_sets)
    if vec is None or vec.size < lay["total"]:
        return None
    try:
        set_i = list(SETS).index(int(set_id))
    except (TypeError, ValueError):
        return None
    start = lay["think"] + (symbol_i * n_sets + set_i) * OBS_SET_NEW
    chunk = vec[start + (OBS_SET_NEW - OBS_STATE) : start + OBS_SET_NEW]
    if chunk.size < OBS_STATE:
        return None
    return (float(chunk[0]), float(chunk[1]), float(chunk[2]), float(chunk[3]))


def _book_open_pnl_npos(obs, n_symbols: int, n_sets: int) -> tuple[float, float] | None:
    """Open-P&L and n_pos cameras. None if pre-camera obs — do not invent."""
    vec = _as_obs(obs)
    lay = _camera_layout(n_symbols, n_sets)
    if vec is None or vec.size < lay["five"]:
        return None
    return float(vec[lay["book"] + 5]), float(vec[lay["book"] + 6])


def _close_illegal(env: GoalPortfolioEnv, mask) -> bool:
    """L6/L7: close_all / close_symbol masked. Not A_legal={wait} (wait is always legal)."""
    m = np.asarray(mask)
    if m.size == 0:
        return False
    for action in range(1, min(int(env.open_start), int(m.size))):
        spec = env.decode(int(action))
        if spec.get("kind") in ("close_all", "close_symbol") and not bool(m[action]):
            return True
    return False


def _state_onehot(
    state: tuple[float, float, float, float] | None,
) -> tuple[int, int, int, int] | None:
    if state is None:
        return None
    try:
        padded = list(state) + [0.0, 0.0, 0.0, 0.0]
        return (
            int(float(padded[0]) >= 0.5),
            int(float(padded[1]) >= 0.5),
            int(float(padded[2]) >= 0.5),
            int(float(padded[3]) >= 0.5),
        )
    except (TypeError, ValueError):
        return None


def _path_against_then_align(
    states: list[tuple[float, float, float, float] | None],
) -> tuple[int | str, int | str]:
    """Watch-vs-Anchor path after open. Blank if no camera bars. Not an actor input."""
    saw_against = False
    aligned_after = False
    bars_against = 0
    seen = False
    for state in states:
        bits = _state_onehot(state)
        if bits is None:
            continue
        seen = True
        align, against, _deep, _flip = bits
        if against:
            saw_against = True
            bars_against += 1
        elif saw_against and align:
            aligned_after = True
    if not seen:
        return "", ""
    return int(aligned_after), int(bars_against)


def _trade_path_states(
    env: GoalPortfolioEnv,
    batch: list,
    start_i: int,
    set_id: int,
    symbol_i: int,
    symbol: str,
) -> list[tuple[float, float, float, float] | None]:
    """Per-bar _set_state cameras from open through the close action or EOD flatten."""
    n_symbols = int(env.n_symbols)
    n_sets = int(env.n_sets)
    states: list[tuple[float, float, float, float] | None] = []
    for step_i in range(start_i, len(batch)):
        step = batch[step_i]
        states.append(_set_state_at(step.get("obs"), set_id, symbol_i, n_symbols, n_sets))
        if step_i == start_i:
            continue
        try:
            spec = env.decode(int(step.get("action", 0)))
        except (TypeError, ValueError):
            continue
        kind = spec.get("kind")
        if kind == "close_all":
            break
        if kind == "close_symbol" and spec.get("symbol") == symbol:
            break
    return states


def _close_pnl_queues(closed: list) -> dict:
    queues: dict = defaultdict(deque)
    for trade in closed:
        if "pnl" not in trade or trade.get("pnl") in (None, ""):
            continue
        try:
            key = (str(trade.get("symbol", "")), int(trade.get("set")), str(trade.get("side", "")))
        except (TypeError, ValueError):
            continue
        queues[key].append(trade.get("pnl"))
    return queues


def weigh_and_cut_loser(
    env: GoalPortfolioEnv, batch: list, closed: list
) -> tuple[dict, list[dict]]:
    """Logging only. Reads batch obs/mask/action. Does not write reward."""
    n_symbols = int(env.n_symbols)
    n_sets = int(env.n_sets)
    queues = _close_pnl_queues(closed)
    opens: list[dict] = []
    cut_loser = 0
    against = align = deep = flip = buy = sell = 0
    for step_i, step in enumerate(batch):
        obs = step.get("obs")
        mask = step.get("mask")
        action = int(step.get("action", 0))
        spec = env.decode(action)
        cams = _book_open_pnl_npos(obs, n_symbols, n_sets)
        if cams is not None:
            open_pnl, n_pos = cams
            if n_pos > 0.0 and open_pnl < 0.0 and _close_illegal(env, mask):
                cut_loser += 1
        if spec.get("kind") != "open":
            continue
        side = "buy" if int(spec.get("side", 0)) > 0 else "sell"
        set_id = int(spec.get("set_id", 0))
        symbol = str(spec.get("symbol", ""))
        try:
            symbol_i = env.symbols.index(spec.get("symbol"))
        except ValueError:
            symbol_i = 0
        state = _set_state_at(obs, set_id, symbol_i, n_symbols, n_sets)
        if state is None:
            a0: int | str = ""
            a1: int | str = ""
            a2: int | str = ""
            a3: int | str = ""
        else:
            a0, a1, a2, a3 = (int(val >= 0.5) for val in state)
            align += a0
            against += a1
            deep += a2
            flip += a3
        if side == "buy":
            buy += 1
        else:
            sell += 1
        key = (symbol, set_id, side)
        pnl = ""
        if queues[key]:
            pnl = queues[key].popleft()
        path_ata, path_bars = _path_against_then_align(
            _trade_path_states(env, batch, step_i, set_id, symbol_i, symbol)
        )
        opens.append(
            {
                "set": set_id,
                "side": side,
                "state_align": a0,
                "state_against": a1,
                "state_deep": a2,
                "state_flip": a3,
                "closed_pnl": pnl,
                "against_then_align": path_ata,
                "bars_against": path_bars,
            }
        )
    summary = {
        "weigh_n": len(opens),
        "weigh_against": against,
        "weigh_align": align,
        "weigh_deep": deep,
        "weigh_flip": flip,
        "weigh_buy": buy,
        "weigh_sell": sell,
        "cut_loser": cut_loser,
    }
    return summary, opens


def _widen_csv(path: Path, fields: list[str]) -> None:
    if not path.exists():
        return
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        old = list(reader.fieldnames or [])
        rows = list(reader)
    if old == fields:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_eod() -> list[dict]:
    if not EOD_CSV.exists():
        return []
    with EOD_CSV.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def append_eod(row: dict, path: Path = EOD_CSV, fields: list[str] | None = None) -> None:
    keys = fields or FIELDS
    exists = path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys, extrasaction="ignore")
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def ensure_live_server() -> None:
    """Training can open the HUD itself so the page is not a blank 404."""
    try:
        from rl.live_io import open_live_browser
        from serve_goal import start_in_background

        start_in_background()
        open_live_browser()
    except Exception as exc:
        print(f"live server not started: {exc}")
        try:
            from rl.live_io import open_live_browser

            open_live_browser()
        except Exception:
            pass


def save_ckpt(
    policy: MaskedPolicy,
    env: GoalPortfolioEnv,
    rng: np.random.Generator,
    epoch: int,
    day_i: int,
    extra: dict | None = None,
    ckpt: Path = CKPT,
    meta_path: Path = META,
    rng_path: Path = RNG_PKL,
) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    policy.save(ckpt)
    rng_path.write_bytes(pickle.dumps(rng.bit_generator.state))
    payload = {
        "epoch": epoch,
        "day_i": day_i,
        "goal_streak": env.goal_streak,
        "win_streak": env.win_streak,
        "last_win": env.last_win,
        "equity": env.equity,
    }
    if extra:
        payload.update(extra)
    meta_path.write_text(json.dumps(payload), encoding="utf-8")


def load_ckpt(
    policy: MaskedPolicy,
    env: GoalPortfolioEnv,
    rng: np.random.Generator,
    ckpt: Path = CKPT,
    meta_path: Path = META,
    rng_path: Path = RNG_PKL,
) -> tuple[int, int]:
    if not ckpt.exists() or not meta_path.exists():
        return 0, 0
    policy.load(ckpt)
    policy.grow_obs(env.obs_size)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    env.goal_streak = int(meta.get("goal_streak", 0))
    env.win_streak = int(meta.get("win_streak", 0))
    env.last_win = meta.get("last_win")
    if env.last_win is not None:
        env.last_win = float(env.last_win)
    env.equity = float(meta.get("equity", INITIAL_BALANCE))
    if rng_path.exists():
        rng.bit_generator.state = pickle.loads(rng_path.read_bytes())
    print(f"resume epoch {meta.get('epoch')}  day {meta.get('day_i')}  equity {env.equity:.2f}")
    return int(meta.get("epoch", 0)), int(meta.get("day_i", 0))


def refresh_plots(rows: list[dict]) -> None:
    if not rows:
        return
    pcts = [float(r["goal_pct"]) for r in rows]
    hits = [int(float(r["hit"])) for r in rows]
    breaches = [int(float(r["breach"])) for r in rows]
    streaks = [int(float(r["streak"])) for r in rows]
    rewards = [float(r["reward"]) for r in rows]
    equity = [float(r["equity"]) for r in rows]
    trade_wrs = []
    if rows and rows[0].get("trade_wr") not in (None, ""):
        trade_wrs = [100.0 * float(r["trade_wr"]) for r in rows]
    plot_eod_pct(RUNS / "eod_pct.png", pcts)
    plot_goal_hit(RUNS / "hit_rate.png", hits, breaches, trade_wrs or None)
    plot_streak(RUNS / "streak.png", streaks)
    plot_reward(RUNS / "reward.png", rewards)
    plot_equity(RUNS / "equity.png", equity, INITIAL_BALANCE)
    n = len(rows)
    hit_n = sum(hits)
    br_n = sum(breaches)
    last_tw = int(float(rows[-1]["trade_wins"])) if rows[-1].get("trade_wins") not in (None, "") else 0
    last_tn = int(float(rows[-1]["trade_n"])) if rows[-1].get("trade_n") not in (None, "") else 0
    trade_line = (
        f"Won trades: {last_tw} / {last_tn}  ({100.0 * last_tw / last_tn:.1f}%)"
        if last_tn
        else "Won trades: none yet"
    )
    write_goal_report(
        RUNS / "report.html",
        [
            f"Days trained: {n}",
            f"Won days (target, no breach): {hit_n}  ({100.0 * hit_n / n:.1f}%)",
            trade_line,
            f"Days that hit the risk wall: {br_n}  ({100.0 * br_n / n:.1f}%)",
            f"Last day P&amp;L: {pcts[-1]:+.2f}%",
            f"Last streak: {streaks[-1]}",
            f"Account: ${equity[-1]:,.0f}",
        ],
        [
            RUNS / "eod_pct.png",
            RUNS / "hit_rate.png",
            RUNS / "streak.png",
            RUNS / "reward.png",
            RUNS / "equity.png",
        ],
    )


def rollout_day(
    env: GoalPortfolioEnv,
    policy: MaskedPolicy,
    rng: np.random.Generator,
    day_i: int,
    epoch: int = 0,
    live: bool = True,
) -> tuple[list, dict]:
    obs, mask = env.reset_day(day_i)
    batch = []
    info = {}
    bar = 0
    while True:
        action, logp, value = policy.act(obs, mask, rng)
        nxt, reward, done, info = env.step(action)
        if live and (done or bar % 8 == 0):
            write_live(info, epoch, extra=getattr(env, "hud", None))
        batch.append(
            {"obs": obs, "mask": mask, "action": action, "reward": reward, "value": value, "logp": logp}
        )
        obs, mask = nxt, env.mask()
        bar += 1
        if done:
            break
    return batch, info | {"reward": float(sum(b["reward"] for b in batch))}


def run_day(env: GoalPortfolioEnv, policy: MaskedPolicy, rng: np.random.Generator, day_i: int, epoch: int = 0) -> dict:
    batch, info = rollout_day(env, policy, rng, day_i, epoch, live=True)
    policy.update(batch)
    return info


def _ladder_hud(day_i: int, n_days: int, risk_pct: float, try_n: int, resets: int, best_risk: float, result: str) -> dict:
    return {
        "mode": "ladder",
        "goal_line_pct": 100.0 * LADDER_GOAL_PCT,
        "risk_line_pct": 100.0 * risk_pct,
        "try_n": try_n,
        "stuck_n": LADDER_STUCK_TRIES,
        "resets": resets,
        "best_risk_pct": 100.0 * best_risk,
        "day_i": day_i,
        "n_days": n_days,
        "result": result,
    }


def run_ladder(args) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    ensure_file()
    install_live_page()
    ensure_live_server()
    print("LADDER  goal +2.5%   risk starts -8%")
    print("pass the day -> next day, tighter risk")
    print("hit the risk wall -> back to day 1 and 8% risk")
    print("same day 100 times with no pass -> loop that day again until it passes")
    print("watch  http://127.0.0.1:8766/live.html")
    universe = load_universe(DATA, days=args.days)
    env = GoalPortfolioEnv(universe)
    env.stop_day_on_lines = True
    policy = MaskedPolicy(env.obs_size, hidden=64, n_actions=env.n_actions)
    rng = np.random.default_rng(11)
    day_i = 0
    risk_pct = reset_risk()
    try_n = 0
    resets = 0
    best_risk = risk_pct
    attempt = 0
    if args.resume and CKPT.exists():
        load_ckpt(policy, env, rng)
        if META.exists():
            meta = json.loads(META.read_text(encoding="utf-8"))
            if meta.get("mode") == "ladder":
                day_i = int(meta.get("day_i", 0))
                risk_pct = float(meta.get("risk_pct", reset_risk()))
                try_n = int(meta.get("try_n", 0))
                if try_n >= LADDER_STUCK_TRIES:
                    try_n = 0
                resets = int(meta.get("resets", 0))
                best_risk = float(meta.get("best_risk", risk_pct))
                attempt = int(meta.get("epoch", 0))
                print(
                    f"resume ladder  day {day_i}  risk {100 * risk_pct:.1f}%  "
                    f"try {try_n}  resets {resets}"
                )
            else:
                print("using saved policy, ladder starts at day 1 / 8% risk")
    n_days = len(env.days)
    day_i = day_i % max(n_days, 1)
    print(f"symbols {env.symbols}")
    print(f"days    {n_days}    actions {env.n_actions}")

    rows = read_csv_rows(LADDER_CSV)

    def persist(next_day: int) -> None:
        save_ckpt(
            policy,
            env,
            rng,
            attempt,
            next_day,
            extra={
                "mode": "ladder",
                "risk_pct": risk_pct,
                "try_n": try_n,
                "resets": resets,
                "best_risk": best_risk,
            },
        )

    try:
        while True:
            try_n += 1
            env.lock_money(LADDER_GOAL_PCT, risk_pct)
            env.hud = _ladder_hud(day_i, n_days, risk_pct, try_n, resets, best_risk, "trying")
            info = run_day(env, policy, rng, day_i, attempt)
            passed = bool(info["goal_hit"]) and not bool(info["breached"])
            failed = bool(info["breached"])
            no_trade = int(info.get("n_trades", 0)) <= 0
            if passed:
                result = "PASS"
            elif failed:
                result = "FAIL"
            elif no_trade:
                result = "SKIP"
            else:
                result = "TRY"
            env.hud = _ladder_hud(day_i, n_days, risk_pct, try_n, resets, best_risk, result)
            write_live(info, attempt, extra=env.hud)
            row = {
                "epoch": attempt,
                "day": info["day"],
                "goal_pct": f"{info['goal_pct']:.4f}",
                "goal_frac": f"{info['goal_frac']:.4f}",
                "hit": int(passed),
                "breach": int(failed),
                "streak": info["goal_streak"],
                "reward": f"{info['reward']:.4f}",
                "equity": f"{info['equity']:.2f}",
                "result": result,
                "risk_pct": f"{100.0 * risk_pct:.3f}",
                "try_n": try_n,
                "resets": resets,
                "best_risk": f"{100.0 * best_risk:.3f}",
            }
            append_eod(row, path=LADDER_CSV, fields=LADDER_FIELDS)
            rows.append(row)
            print(
                f"  {result:4}  {info['day']}  {info['goal_pct']:+.2f}%  "
                f"risk {100.0 * risk_pct:.1f}%  try {try_n}/{LADDER_STUCK_TRIES}  "
                f"day {day_i + 1}/{n_days}  resets {resets}"
            )
            attempt += 1
            if passed:
                old = risk_pct
                risk_pct = tighter_risk(risk_pct)
                best_risk = min(best_risk, risk_pct)
                try_n = 0
                day_i = (day_i + 1) % n_days
                print(f"       next risk {100.0 * old:.1f}% -> {100.0 * risk_pct:.1f}%")
            elif failed:
                print("       FAIL wall - back to day 1 and 8% risk")
                day_i = 0
                risk_pct = reset_risk()
                try_n = 0
                resets += 1
            elif no_trade:
                print("       no trades - skip this calendar day, same risk")
                try_n = 0
                day_i = (day_i + 1) % n_days
            elif try_n >= LADDER_STUCK_TRIES:
                print(
                    f"       loop again  {info['day']}  100 tries, no pass  "
                    f"same day until it passes  risk {100.0 * risk_pct:.1f}%"
                )
                try_n = 0
            persist(day_i)
            if attempt == 1 or attempt % max(args.plot_every, 1) == 0:
                refresh_plots(rows)
    except KeyboardInterrupt:
        persist(day_i)
        refresh_plots(rows)
        print("saved  stopped.  continue with:  python run_goal.py --ladder --resume")

    refresh_plots(rows)
    print(f"done   {RUNS / 'report.html'}")


def run_learn(args) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    ensure_file()
    install_live_page()
    ensure_live_server()
    print("LEARN  all days, one try each, then next day")
    print("clock   every 1 minute until target or risk")
    print("point   green closes do not pay in learn")
    print("pass    +1000 if the day hits +2.5%")
    print("streak  +100 extra for each consecutive hit day")
    print("miss    no bonuses  (penalties still count)")
    print("sign    won day cannot go below 0   lost day cannot go above 0")
    print("draw    won day quieter than last 5  +80   quieter than last 20  +200")
    print("mark    keep last minute  (only rebase if a slider moves the goal)")
    print("close   5m SMA1 vs +1  -8   vs +4  -2")
    print("close   5m and 15m SMA1 vs +1  -80   vs +4  -20   (on top of 5m)")
    print("goal    hit +2.5% then flatten and stop  (no extra penalty if over)")
    print("cut     one door down 10% of daily risk  auto-close  -10")
    print("mask    open while a lock is on, close green above today's avg win  +80")
    print("mask    open with no lock on  -2")
    print("cci     30 and 100 beyond ±50 on 1m and 15m, close above avg win  +8")
    print("sit     off in learn  (it was bigger than winning the day)")
    print("session opens only in London or New York; wait/close always ok")
    print("mask    illegal actions + off-session opens")
    print("hold    if a lock shuts that side, that trade is closed")
    print("lock 6  5m SMA1 above +2  no close buy;  below +2  no close sell")
    print("lock 7  5m CCI30+100 above SMA+1 and +50  no close buy;  below -50  no close sell")
    print("lock 8  5m CCI10+100 both below 0  no buy;  both above 0  no sell")
    print("eyes    every set, every TF: CCI, BB, SMA lines")
    print("lock 1  above both BB mids -> no sell;  below both -> no buy")
    print("hands   full lot only    one add only if that door is already green after fees")
    print("add     one add if the door is already green  (does not pay in learn)")
    print("pair    US30 only")
    print("watch  http://127.0.0.1:8766/live.html")
    universe = load_universe(DATA, days=args.days)
    env = GoalPortfolioEnv(universe)
    env.simple_learn = True
    env.one_size = True
    env.stop_day_on_lines = True
    env.lock_money(LADDER_GOAL_PCT, LADDER_RISK_START)
    policy = MaskedPolicy(env.obs_size, hidden=64, n_actions=env.n_actions)
    policy.entropy_coef = 0.03
    rng = np.random.default_rng(11)
    start_epoch, start_day = (0, 0)
    if args.fresh:
        old = RUNS / "old_policy"
        old.mkdir(parents=True, exist_ok=True)
        for path in (LEARN_CKPT, LEARN_META, LEARN_RNG, LEARN_CSV, LOSS_CSV, LOSS_JSON, LOSS_PNG):
            if path.exists():
                dest = old / path.name
                dest.write_bytes(path.read_bytes())
                path.unlink()
        print("fresh policy  all eyes random  (old learn files in runs/goal/old_policy)")
        rows_reset = True
    elif LEARN_CKPT.exists() and LEARN_META.exists():
        blob = np.load(LEARN_CKPT)
        if blob["w2"].shape[1] == env.n_actions and blob["w1"].shape[0] <= env.obs_size:
            start_epoch, start_day = load_ckpt(policy, env, rng, LEARN_CKPT, LEARN_META, LEARN_RNG)
            rows_reset = False
        else:
            print("US30 only  old multi-pair policy does not fit  new random weights")
            rows_reset = False
    elif args.resume and CKPT.exists():
        policy.load(CKPT)
        policy.grow_obs(env.obs_size)
        print("warm start from ladder/goal policy, learn loop starts at day 1")
    print("lock 1  above both BB mids -> no sell; below both -> no buy")
    n_days = len(env.days)
    print(f"symbols {env.symbols}")
    print(f"days    {n_days}    actions {env.n_actions}  (full lot only)")
    print(f"eyes    {env.obs_size} numbers  (all TFs)")
    print(f"epochs  {args.epochs}")
    write_live(
        {
            "day": "starting",
            "marked_pct": 0.0,
            "goal_pct": 0.0,
            "goal_frac": 0.0,
            "risk_frac": 0.0,
            "n_pos": 0,
            "bar": 0,
            "bars": 0,
            "equity": INITIAL_BALANCE,
            "trades": [],
        },
        start_epoch,
        extra={
            "mode": "learn",
            "goal_line_pct": 100.0 * LADDER_GOAL_PCT,
            "risk_line_pct": 100.0 * LADDER_RISK_START,
            "day_i": start_day,
            "n_days": n_days,
            "result": "starting",
        },
    )
    rows = read_csv_rows(LEARN_CSV)
    _widen_csv(LEARN_CSV, LEARN_FIELDS)
    _widen_csv(WEIGH_CSV, WEIGH_FIELDS)
    trade_wins = 0
    trade_n = 0
    if rows and rows[-1].get("trade_wins") not in (None, ""):
        trade_wins = int(float(rows[-1]["trade_wins"]))
        trade_n = int(float(rows[-1]["trade_n"] or 0))
    dd_hist = []
    for old in rows:
        raw = old.get("max_dd")
        if raw not in (None, ""):
            dd_hist.append(float(raw))

    def persist(epoch: int, day_i: int) -> None:
        save_ckpt(
            policy,
            env,
            rng,
            epoch,
            day_i,
            extra={"mode": "learn"},
            ckpt=LEARN_CKPT,
            meta_path=LEARN_META,
            rng_path=LEARN_RNG,
        )

    workers = max(1, int(getattr(args, "workers", 16) or 16))
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MPLBACKEND"] = "Agg"
    print(f"workers {workers}   (one day per CPU)")
    print("first worker load is slow, then it stays fast")

    def consume(epoch: int, day_i: int, info: dict, batch: list) -> None:
        nonlocal trade_wins, trade_n
        passed = bool(info["goal_hit"]) and not bool(info["breached"])
        today_dd = float(info.get("max_dd", 0.0))
        knobs = load_rewards()
        if passed and batch:
            streak_pay = float(knobs.get("day_streak_bonus", 100.0)) * int(env.goal_streak)
            if streak_pay:
                batch[-1]["reward"] = float(batch[-1]["reward"]) + streak_pay
            if len(dd_hist) >= 5 and today_dd > max(dd_hist[-5:]):
                pay5 = float(knobs.get("dd_best_5_bonus", 80.0))
                batch[-1]["reward"] = float(batch[-1]["reward"]) + pay5
            if len(dd_hist) >= 20 and today_dd > max(dd_hist[-20:]):
                pay20 = float(knobs.get("dd_best_20_bonus", 200.0))
                batch[-1]["reward"] = float(batch[-1]["reward"]) + pay20
        dd_hist.append(today_dd)
        info["reward"] = clamp_day_score(batch, passed)
        if passed:
            env.goal_streak += 1
        else:
            env.goal_streak = 0
        info["goal_streak"] = env.goal_streak
        policy.update(batch)
        env.hud = {
            "mode": "learn",
            "goal_line_pct": 100.0 * LADDER_GOAL_PCT,
            "risk_line_pct": 100.0 * LADDER_RISK_START,
            "day_i": day_i,
            "n_days": n_days,
            "result": "learn",
        }
        closed = info.get("closed_trades") or []
        stamp, weigh_rows = weigh_and_cut_loser(env, batch, closed)
        trade_n += len(closed)
        trade_wins += sum(1 for t in closed if float(t.get("pnl", 0.0)) > 0)
        day_n = len(rows) + 1
        day_wins = sum(int(float(r["hit"])) for r in rows) + int(passed)
        trade_wr = (trade_wins / trade_n) if trade_n else 0.0
        day_wr = (day_wins / day_n) if day_n else 0.0
        info["trade_win_rate"] = trade_wr
        info["day_win_rate"] = day_wr
        info["trade_wins"] = trade_wins
        info["trade_n"] = trade_n
        info["day_wins"] = day_wins
        info["day_n"] = day_n
        write_live(info, epoch, extra=env.hud)
        row = {
            "epoch": epoch,
            "day": info["day"],
            "goal_pct": f"{info['goal_pct']:.4f}",
            "goal_frac": f"{info['goal_frac']:.4f}",
            "hit": int(passed),
            "breach": int(info["breached"]),
            "streak": info["goal_streak"],
            "reward": f"{info['reward']:.4f}",
            "equity": f"{info['equity']:.2f}",
            "trade_wr": f"{trade_wr:.4f}",
            "day_wr": f"{day_wr:.4f}",
            "trade_wins": trade_wins,
            "trade_n": trade_n,
            "max_dd": f"{today_dd:.4f}",
            "weigh_n": stamp["weigh_n"],
            "weigh_against": stamp["weigh_against"],
            "weigh_align": stamp["weigh_align"],
            "weigh_deep": stamp["weigh_deep"],
            "weigh_flip": stamp["weigh_flip"],
            "weigh_buy": stamp["weigh_buy"],
            "weigh_sell": stamp["weigh_sell"],
            "cut_loser": stamp["cut_loser"],
        }
        append_eod(row, path=LEARN_CSV, fields=LEARN_FIELDS)
        rows.append(row)
        append_closed_trades(closed, epoch, info["day"], LOSS_CSV)
        for item in weigh_rows:
            append_eod(
                {"epoch": epoch, "day": info["day"], **item},
                path=WEIGH_CSV,
                fields=WEIGH_FIELDS,
            )
        print(
            f"  ep {epoch} day {day_i + 1}/{n_days}  {info['day']}  "
            f"{info['goal_pct']:+.2f}%  hit {int(passed)}  "
            f"breach {int(info['breached'])}  streak {env.goal_streak}  "
            f"trades {trade_wins}/{trade_n} ({100.0 * trade_wr:.0f}%)  "
            f"days {day_wins}/{day_n} ({100.0 * day_wr:.0f}%)  "
            f"rew {float(info.get('reward', 0.0)):+.1f}  "
            f"$ {info['equity']:.0f}"
        )
        print(
            f"  weigh {stamp['weigh_n']} open  {stamp['weigh_against']} against  "
            f"{stamp['weigh_align']} align  cut-loser {stamp['cut_loser']}"
        )

    try:
        from rl.learn_work import learn_worker_day, learn_worker_init

        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=learn_worker_init,
            initargs=(str(DATA), int(args.days)),
        ) as pool:
            for epoch in range(start_epoch, args.epochs):
                first = start_day if epoch == start_epoch else 0
                env.equity = INITIAL_BALANCE
                day_i = first
                while day_i < n_days:
                    chunk = list(range(day_i, min(day_i + workers, n_days)))
                    weights = policy.weights()
                    jobs = [
                        {
                            "day_i": d,
                            "n_days": n_days,
                            "epoch": epoch,
                            "seed": 11_000 + epoch * 10_000 + d,
                            "weights": weights,
                        }
                        for d in chunk
                    ]
                    write_live(
                        {
                            "day": f"sim {chunk[0] + 1}-{chunk[-1] + 1}",
                            "marked_pct": 0.0,
                            "goal_pct": 0.0,
                            "goal_frac": 0.0,
                            "risk_frac": 0.0,
                            "n_pos": 0,
                            "bar": 0,
                            "bars": 0,
                            "equity": INITIAL_BALANCE,
                            "trades": [],
                        },
                        epoch,
                        extra={
                            "mode": "learn",
                            "goal_line_pct": 100.0 * LADDER_GOAL_PCT,
                            "risk_line_pct": 100.0 * LADDER_RISK_START,
                            "day_i": chunk[0],
                            "n_days": n_days,
                            "result": "simulating",
                        },
                    )
                    results = list(pool.map(learn_worker_day, jobs))
                    results.sort(key=lambda r: r["day_i"])
                    for item in results:
                        consume(epoch, item["day_i"], item["info"], item["batch"])
                    persist(epoch, chunk[-1] + 1)
                    if chunk[-1] + 1 == n_days or (chunk[-1] + 1) % max(args.plot_every, 1) == 0:
                        try:
                            write_loss_snapshot(LOSS_CSV, LOSS_JSON, LOSS_PNG)
                        except MemoryError:
                            print("loss map skipped  (out of ram)")
                        refresh_plots(rows)
                    day_i = chunk[-1] + 1
                start_day = 0
                persist(epoch + 1, 0)
                refresh_plots(rows)
                try:
                    write_loss_snapshot(LOSS_CSV, LOSS_JSON, LOSS_PNG)
                except MemoryError:
                    print("loss map skipped  (out of ram)")
                print(f"epoch {epoch} done")
    except KeyboardInterrupt:
        persist(start_epoch, 0)
        refresh_plots(rows)
        try:
            write_loss_snapshot(LOSS_CSV, LOSS_JSON, LOSS_PNG)
        except MemoryError:
            print("loss map skipped  (out of ram)")
        print("saved  stopped.  continue with:  python run_goal.py --learn --resume")

    refresh_plots(rows)
    try:
        write_loss_snapshot(LOSS_CSV, LOSS_JSON, LOSS_PNG)
    except MemoryError:
        print("loss map skipped  (out of ram)")
    print(f"done   {RUNS / 'report.html'}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=400)
    p.add_argument("--epochs", type=int, default=200)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--fresh", action="store_true", help="new random policy, do not load learn weights")
    p.add_argument("--plot-every", type=int, default=1)
    p.add_argument("--ladder", action="store_true", help="2.5% goal, 8% risk, tighten after each pass")
    p.add_argument("--learn", action="store_true", help="all days, simple reward, one try each")
    p.add_argument("--workers", type=int, default=16, help="CPU workers for --learn")
    args = p.parse_args()

    RUNS.mkdir(parents=True, exist_ok=True)
    ensure_file()
    install_live_page()
    ensure_live_server()
    if args.learn:
        run_learn(args)
        return
    if args.ladder:
        run_ladder(args)
        return
    print("goal  +3%   risk  -2.5%   start  $10,000")
    print("tweak rewards live at  http://127.0.0.1:8766/live.html")
    print("lots  dynamic    trades  many symbols at once")
    universe = load_universe(DATA, days=args.days)
    env = GoalPortfolioEnv(universe)
    policy = MaskedPolicy(env.obs_size, hidden=64, n_actions=env.n_actions)
    rng = np.random.default_rng(11)
    start_epoch, start_day = (0, 0)
    if args.resume:
        start_epoch, start_day = load_ckpt(policy, env, rng)
    n_days = len(env.days)
    print(f"symbols {env.symbols}")
    print(f"days    {n_days}    actions {env.n_actions}")
    print(f"pictures {RUNS / 'report.html'}")
    print("stop the run anytime, then:  python run_goal.py --resume")

    rows = read_eod()
    try:
        for epoch in range(start_epoch, args.epochs):
            first = start_day if epoch == start_epoch else 0
            if first == 0:
                env.equity = INITIAL_BALANCE
            for day_i in range(first, n_days):
                info = run_day(env, policy, rng, day_i, epoch)
                row = {
                    "epoch": epoch,
                    "day": info["day"],
                    "goal_pct": f"{info['goal_pct']:.4f}",
                    "goal_frac": f"{info['goal_frac']:.4f}",
                    "hit": int(info["goal_hit"]),
                    "breach": int(info["breached"]),
                    "streak": info["goal_streak"],
                    "reward": f"{info['reward']:.4f}",
                    "equity": f"{info['equity']:.2f}",
                }
                append_eod(row)
                rows.append(row)
                if day_i == first or (day_i + 1) % args.plot_every == 0 or day_i + 1 == n_days:
                    save_ckpt(policy, env, rng, epoch, day_i + 1)
                    refresh_plots(rows)
                    print(
                        f"  ep {epoch} day {day_i + 1}/{n_days}  {info['day']}  "
                        f"{info['goal_pct']:+.2f}%  hit {int(info['goal_hit'])}  "
                        f"breach {int(info['breached'])}  streak {info['goal_streak']}  "
                        f"$ {info['equity']:.0f}"
                    )
            start_day = 0
            save_ckpt(policy, env, rng, epoch + 1, 0)
            refresh_plots(rows)
            print(f"epoch {epoch} done")
    except KeyboardInterrupt:
        save_ckpt(policy, env, rng, start_epoch, 0)
        refresh_plots(rows)
        print("saved  stopped.  continue with: python run_goal.py --resume")

    refresh_plots(rows)
    print(f"done   {RUNS / 'report.html'}")


if __name__ == "__main__":
    main()
