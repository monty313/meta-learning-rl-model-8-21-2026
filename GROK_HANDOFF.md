# Team job — make the model learn

**Five people. One job.** If you cannot name the other four and what they are doing, stop and sync.

Owner (not a sixth worker): Mark. He keeps or reverts.  
Repo: https://github.com/monty313/meta-learning-rl-model-8-21-2026  
Local: `C:\Users\C2K\meta-learn-rl-model-mask-2026-08-20`  
Board: `TEAM_STATUS.md` — all five write here. Put your name on your seat.

## The five seats

| # | Seat | Who | Does | Does not |
| - | ---- | --- | ---- | -------- |
| 1 | Captain | Grok Bot (name yourself on the board) | One change at a time. No two people edit the same file. Mask diff = reject. Board stays true. | Write learner code. Train. Touch masks. |
| 2 | Box | Cursor Agent on Mark’s PC | Live trainer, `data/`, `runs/`, resume/kill learn, 2 workers, post the three numbers after a measured epoch | Invent masks. Rewrite `agent.py` while Credit is mid-push. |
| 3 | Credit | Grok Bot | `rl/agent.py` — REINFORCE, gamma, baseline, who feels the +1000 | Masks. Obs. Reward knobs. Train. |
| 4 | Eyes | Grok Bot | `goal_env.py` `_obs` — so the net can see open P&L and the 5m lines it is graded on. Not lock math. | `locks.py`. `MASKS.md`. New locks “as features.” |
| 5 | Score | Grok Bot | When pay attaches (`consume()`, `learn_work.py`, step bonuses). Credit the open/close, not only the last minute. Invented extras may go if you say so. | Change +1000 / +100 streak / −80/−20 (5m+15m) / −2 no-mask / −10 cut unless Mark says. Masks. |

Cloud seats have GitHub only. No US30 cache, no `runs/`. Do not delete Mark’s local policy.

**Loop (all five, do not skip):**

1. All five read `TEAM_STATUS.md` and this file.
2. Captain names the **one** next change and **one** seat that implements.
3. That seat implements. The other four wait or review. No pile-on commits.
4. Push `main`. Everyone pulls.
5. Box trains. After a full epoch (same 247 days), Box writes trade WR / day hit / mean % on the board.
6. All five say keep, revert, or next change from those numbers — not from “reward looked bigger.”

Do not edit `rl/agent.py` and `_obs` in the same commit unless Captain wrote why. Talk through Mark if a seat is silent.

## The job

Make the **policy** actually learn to trade US30.

Success is not “reward went up.” Success is, over full epochs of the **same 247 days**:

1. Trade win rate goes up from ~18–25% and stays up.
2. Day hit rate (+2.5%, no −8% wall) goes up and stays up.
3. Mean day P&L goes from about **−1%** toward **> 0**.

If hits rise and trade wins fall, you failed. That is “tag the day,” not “learn to trade.”

## Hard fence — do not touch masks

**Do not change any mask.**

Do not edit `MASKS.md`.  
Do not add, remove, invert, or “improve” locks in `rl/locks.py`.  
Do not add new lock rules to `BOT_NOT_ALLOWED.md`.  
Do not invent a lock in `goal_env.py`.

If it is not in `MASKS.md`, it is not a lock. Locks 1–8 stay as written.

Wait is always legal. Forced exits still close: EOD, daily goal, daily risk, lock flatten, 10% trade-risk cut.

## What this bot is

- One symbol: **US30**. Cache: `data/cache/universe_US30_400_1min_mmap` (local only, gitignored).
- Clock: 1 minute. 247 days. 27 actions. 112 obs.
- Goal **+2.5%**, risk **−8%**, `stop_day_on_lines`. Flatten and stop on goal. No extra penalty for going over.
- Session (CSV as UTC): London 08–17, NY 13–22. Opens only in session.
- Full lot only. One add only if that door is already net green after fees+spread. `MAX_POSITIONS = 12`.
- Learner: `MaskedPolicy` in `rl/agent.py`. Numpy MLP, **64** hidden, REINFORCE, `lr=0.002`, `entropy_coef=0.03`, `gamma=0.99`. Linear value baseline (`vw`, `vb`). One `update()` per finished day in `run_goal.py` `consume()`.
- Train: `python run_goal.py --learn --resume --days 400 --epochs 200 --plot-every 16 --workers 2`  
  Windows needs `MPLBACKEND=Agg`. Workers: `rl/learn_work.py`. Live: `python serve_goal.py` → http://127.0.0.1:8766/live.html
- Policy on disk (local, gitignored): `runs/goal/learn_policy.npz`. Resume from `learn_checkpoint.json`.

## What is already true (do not re-learn this the hard way)

Epochs 0–23: trade WR stuck **~25%**, day hits **36–41%**, mean day **~−1.9%**. Not learning.

After goal pay became **+1000** and **+100 per consecutive hit day** (epochs 25–28):

| epoch | day hits | mean day | trade WR |
| ----- | -------- | -------- | -------- |
| 23    | 39%      | −1.87%   | 25%      |
| 25    | 46%      | −1.05%   | 21%      |
| 26    | 47%      | −0.83%   | 20%      |
| 27    | 50%      | −0.90%   | 18%      |
| 28    | 49%      | −1.00%   | 18%      |

It learned the **stamp** (finish the day). Trade skill got worse. Mean day still red because misses still dump −5% to −8%.

Last local checkpoint seen: about **epoch 32**. Lifetime 25%/40% is a pile of old trades — ignore it. Compare **same calendar days** across epochs.

RAM is tight. 16 and 8 workers OOM. 4 workers died shipping day batches. Prefer **2 workers**. Loss map must stream (already fixed once). Do not load all of `losses.csv` into a list.

## Why it does not learn trades (fix these, not masks)

1. **Score is not money.** Hitting +$250 is `+1.0` on `goal_frac`. One close into 5m+15m momentum is **−88**. Three slaps wipe a perfect day. The gradient is “don’t eat slaps,” then after +1000 it became “make the last step look like a win.”
2. **Credit is on the last door.** +1000, +100×streak, drawdown +80/+200, and `clamp_day_score` all land on the **last** step. `γ=0.99` over 400–800 minutes: a morning open barely hears EOD. Many `hit 1  rew +0.0` days were clamp stuffing a plus onto flatten/wait.
3. **Blind to the test.** Obs has no open P&L, no 5m SMA(1) vs +1/+2/+4, no CCI30. Locks 6–7 and the close slaps fire on lines the net cannot see.
4. **REINFORCE + huge raw returns.** Z-score was removed (Mark never asked for it). A −3000 day buries a +200 day. Entropy keeps it twitching.

## Pay in learn now (`simple_learn`)

Money path: `goal_frac` delta each bar.  
**+1000** day pass. **+100 × consecutive prior hits** (day 1 = 1000, day 2 = 1100, …).  
Miss: no bonuses; penalties still count.  
Won day cannot finish below 0; lost day cannot finish above 0 (`clamp_day_score`).  
Won + quieter than last 5 `worst_pnl`: +80. Quieter than last 20: +200 more.  
Close slaps: 5m SMA1 vs +1 **−8**, vs +4 **−2**; if 15m agrees, **−80 / −20** on top.  
Open/add with no lock on that set: **−2**.  
Mask-green close (lock on, green, above today’s avg win): **+80** — Mark did not write this.  
CCI 30+100 extreme on 1m and 15m, close above avg win: **+8** — Mark did not write this.  
10% of daily risk auto-close: **−10**.  
Sit tax **off** in learn. Green +1 and add +40 **do not pay** in learn.  
**−0.5** if no trades that day.

You may change **how credit is assigned** and **what the net sees** so the score teaches trades. You may not change the eight locks. Ask Mark before deleting a pay rule he asked for (+1000, +100 streak, −80/−20 when 5m and 15m agree, −2 no-mask open, −10 risk cut, miss = no bonuses). Invented extras (+80 mask-green, +8 CCI, 5m-only −8/−2, clamp, lock-flatten-as-close) are fair game if you say so in the commit.

## What you may change

- `rl/agent.py` — credit, baseline, gamma, normalize **returns** only if you can say why (Mark rejected per-day z-score of the return vector as an unasked trick; a different, named method is ok if it teaches trades).
- `rl/goal_env.py` / `rl/learn_work.py` / `run_goal.py` — when bonuses attach (not only last step), what goes in obs, worker RAM.
- `rl/rewards.py` knobs only if they serve “learn to trade,” and you write what you changed.

## What you must not change

- Any lock / mask / `MASKS.md` / lock math in `rl/locks.py`
- New symbols, new sets, new timeframes
- “Full lot only” / one add if already green
- Inventing new locks “to help it learn”

## First joint task

1. **All five** pull `main`. Write your name on your seat in `TEAM_STATUS.md`.
2. **Captain** assigns Credit the first change: a morning open that makes the day can feel the money / +1000; a scalp win/loss credits **that** open/close. No masks.
3. **Credit** implements in `rl/agent.py` only (or Score if the attach point is `consume()` — Captain picks one). Push. Board update.
4. **Eyes** and **Score** review. If they want a follow-up, it is the *next* loop, not this commit.
5. **Box** confirms no `MASKS.md` / `locks.py` diff. Resumes learn, 2 workers. Posts the three numbers.
6. **All five** keep or revert.

Five lines to Mark: who sat which seat, what changed, what was not touched, who trains, which number must move first (**trade WR**, not reward).
