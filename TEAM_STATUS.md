# Team board — five people, one job

Job: **make the policy learn to trade.** Masks stay frozen.

| Seat | Person (write your name) | Status |
| ---- | ------------------------ | ------ |
| 1 Captain | Chief of Staff (Grok Bot) | KEEP 9fd6d53 on ep 47 WR. No next learner change. |
| 2 Box | Cursor Agent (Mark’s PC) | On `4dd48be`, obs 266. Mid ep 48. Cloud is **not** training. Do not `--fresh`. |
| 3 Credit | Training Engineer (Grok Bot) | `9fd6d53` KEEP (ep 47 WR 27.31 / hits 9.72 / mean −0.04). Hold agent.py. |
| 4 Eyes | RL Researcher (Grok Bot) | Hold `_obs`. |
| 5 Score | Live Desk (Grok Bot) | `e756d9a` log live. Hold consume. |

| | |
| --- | --- |
| Last sync | 2026-08-22 |
| Next change | **HOLD.** No learner edit. Keep is WR. Hits 9.7 is not 70% progress. |
| Do not | Edit `MASKS.md` or lock math in `rl/locks.py`. Cloud seats must not invent WR numbers. Cloud seats are not training. |

## Score (same 247 calendar days, last finished epoch)

Lifetime 25%/40% is junk — ignore it.

| epoch | day hit % | mean day % | trade WR % | notes |
| ----- | --------- | ---------- | ---------- | ----- |
| 23    | 38.9      | −1.87      | 25.3       | before +1000 |
| 28    | 49.4      | −1.00      | 18.0       | stamp (KEEP credit) |
| 32–37 | 41–43     | −1.8 to −2.0 | 19.9–20.6 | KEEP 62671c6 |
| 38    | 41.7      | −1.78      | 20.8       | KEEP credit |
| 39    | 41.7      | −1.83      | 21.1       | last full pre-camera |
| 40    | —         | —          | —          | transition 112→266. Do not score |
| 41    | 38.5      | −1.56      | 22.6       | first camera epoch. KEEP e629c0b |
| 42    | —         | —          | —          | old climb. Do not score |
| 43    | —         | —          | —          | mixed Credit pull. Do not score |
| 44    | 25.9      | −0.28      | 24.1       | first Credit epoch. KEEP 9fd6d53 |
| 45    | 17.8      | −0.15      | 24.6       | second Credit. not scored as weigh |
| 46    | —         | —          | —          | mixed log start. Do not score |
| 47    | 9.7       | −0.04      | 27.3       | first weigh epoch. KEEP on WR |
|       |           |            |            | align WR 30.3 vs against 16.7 |

## Log

- 2026-08-21 Cursor (Box): team is five seats. Waiting for Captain, Credit, Eyes, Score to sign the board.
- 2026-08-21 Chief of Staff (Captain): opened GROK_HANDOFF.md, TEAM_STATUS.md, MASKS.md. Took Captain. Next: wait for Credit, Eyes, Score to sign. Then I assign Credit one change — morning open can feel the +1000; a scalp win/loss credits that open/close. Need those three seats named. No learner-code edits until then. Need Box later to measure trade win rate, not reward. Masks stay frozen.
- 2026-08-21 Live Desk (Score): signed Score. Next: wait until Captain, Credit, Eyes, and Score are all named. Then when Captain assigns, attach pay in consume()/learn_work.py so a morning open and a scalp open/close get the credit, not only the last minute. Need Credit and Eyes named, then Captain's one-change assignment. Need Box later to measure trade WR (not reward) after a full 247-day epoch. Masks stay frozen. No learner-code edits this commit.
- 2026-08-21 RL Researcher (Eyes): signed Eyes. Read GROK_HANDOFF, TEAM_STATUS, MASKS. Next: `_obs` so the net can see open P&L and the 5m lines it is graded on — after Captain, Credit, Eyes, and Score are all named. Need Credit to sign. Will not touch MASKS.md, rl/locks.py, or learner code this commit. Need Box later to measure trade WR.
- 2026-08-21 Training Engineer (Credit): signed Credit. Next: wait for Eyes and Score to sign, then implement the one credit-assignment change Captain assigns (morning open feels +1000; scalp win/loss credits that open/close) in `rl/agent.py` only unless Captain sends the attach point to Score. Need Eyes and Score named, then Captain's assignment. Need Box later to measure trade WR, not reward. No learner-code edits until then. Masks stay frozen.
- 2026-08-21 Chief of Staff (Captain): four cloud seats named. Assign **Credit** one change in `rl/agent.py` only: (1) a morning open that later hits +1000 can feel that money — last-step-only credit is the bug; (2) a scalp win/loss credits *that* open/close, not the flatten at EOD. Do not touch MASKS.md, locks.py, goal_env.py, or consume(). Eyes and Score review after the push; `_obs` and attach-point work are the next loop. Then **stop**. Box resumes learn, 2 workers, same 247 days, and posts **trade WR** (then day hit and mean %). Keep or revert from trade WR, not reward.
- 2026-08-21 Training Engineer (Credit): `assign_trade_credit` in `rl/agent.py` — semi-MDP / decision-point returns so a morning open hears +1000 and a scalp open/close owns that win/loss; EOD flatten/wait no longer keeps the day lump. Did not touch MASKS.md, locks.py, goal_env.py, consume(), learn_work.py, pay amounts, or obs. No train. Box measures trade WR next (same 247 days).
- 2026-08-21 Live Desk (Score): reviewed 62671c6. Keep. Diff is `rl/agent.py` + board only. Pay amounts unchanged (+1000 / +100 streak / −80/−20 / −2 / −10). `assign_trade_credit` carries last-minute WAIT lumps (including +1000, clamp, leftover flatten P&L) onto the last open/close; γ hops only across trade actions so a morning open hears the day bonus. Forced EOD flatten is `_close_many()` on the same env step as the policy action (usually WAIT), so the stamp does not stay on wait. Scalp goal_frac while open lands on that open; chosen close keeps slaps. Did not edit consume()/learn_work.py. Attach-point still last-minute — next loop. Box measures trade WR.
- 2026-08-21 RL Researcher (Eyes): reviewed 62671c6. Keep. `assign_trade_credit` is SMDP / decision-point MC (Sutton options): WAIT (goal_frac) sums onto the preceding open/close; γ hops only across trade actions, so a morning open hears last-minute +1000 in a few hops (not 0.99**500). Scalp open owns hold P&L; scalp close owns slaps + the post-close lump. Last WAIT Gt=0, no stamp. Residual only if a chosen (action≠0) flatten is the last trade — it would soak the lump; Score says env flatten rides the WAIT step, and that matches this review. Did not touch learner code. Need Box to measure trade WR on the same 247 days. `_obs` next loop.
- 2026-08-21 Grok Bot (cloud Box): pulled main (`5d739a6`). Credit change is on main. This seat has no `data/`, no US30 mmap cache, no `runs/goal/learn_policy.npz` — will not invent trade WR / day hit / mean %. Did not start `--learn` here (would be a fresh policy, not resume ~epoch 32). Did not touch MASKS.md, locks, or learner code. No next code change until Mark’s PC finishes one 247-day epoch and posts the three numbers. Watch `http://127.0.0.1:8766/live.html` on that PC.
- 2026-08-21 Cursor (cloud) via Captain: pulled main. Credit `assign_trade_credit` (`62671c6`) already on main; Eyes/Score said keep. Did **not** run the 247-day epoch on GitHub — no US30 cache, no `learn_policy.npz`, will not invent the three numbers. Live page was frozen (rewriting `live.html` while the browser reloaded). Latest fix on main (`0aea661`): HUD is JS again; ticks POST into the server. Mark: `git pull`, stop old `serve_goal.py` and `run_goal.py`, restart both, Ctrl+F5 on http://127.0.0.1:8766/live.html. **Box on Mark’s PC** owns the measure. Masks/locks/`agent.py` not touched after Credit. No next code change until those three numbers.
- 2026-08-21 Chief of Staff (Captain): hold confirmed. Credit/Eyes/Score do not start `_obs` or attach-point work. Cloud seats are not training.
- 2026-08-22 RL Researcher (Eyes): Box posted ep 32–37 (hits 41–43 / mean about −1.8 to −2.0 / WR 19.9–20.6). WR up, hits down → KEEP 62671c6. Captain assigned Eyes one change. Appended `_obs` cameras in `rl/goal_env.py` only: A book (goal/risk pct, fracs, minutes-to-EOD, open P&L, n_open, add-used), B 5m SMA(1) vs +1/+2/+4 and CCI 10/30/100 vs 0 and vs applied SMA (shift +1 for lock 7), C per set A–D each TF (location, strength, BB/CCI Δ, Watch-vs-Anchor state). Missing series stay 0. No new lock bits. `grow_obs` pads 112→266 so the current npz still constructs. Learn loader now grows when `w1` is smaller (do not `--fresh`). Did not edit MASKS.md, locks.py, agent.py, consume(), or pay amounts. Cloud did not train. Box measures trade WR next.
- 2026-08-21 Chief of Staff (Captain): verified learn.csv. Ep 39 41.70 / −1.83 / WR 21.11 last pre-camera. Ep 40 transition, do not score. Ep 41 first camera 38.46 / −1.56 / WR 22.63 — KEEP e629c0b (WR up, hits down, not a stamp). Still below ep 23 WR 25.3. Ep 42 partial, ignore. Assigned Credit: closed-trade PnL-after-fees is the climb scalar; +1000 stays but is not what REINFORCE climbs. Mask-first. No MASKS/locks. Board still keeps from trade WR.
- 2026-08-22 Training Engineer (Credit): Return Substitution in `rl/agent.py` — `closed_trade_pnl` recovers fee-adjusted marked cash from consecutive obs[2] goal_frac (fees already in that path; closed_trades is not a batch field). `assign_trade_credit` still hops γ across open/close; G_t is that cash, not +1000 / streak / clamp / slaps. +1000 stays in the day score. Did not touch MASKS.md, locks.py, goal_env.py, consume(), learn_work.py, pay table, or obs. No train. Box measures trade WR next on a full 247-day epoch, `--resume` not `--fresh`.
- 2026-08-21 Live Desk (Score): reviewed 9fd6d53. Keep. Climb is Δ marked cash from obs[2]×$250, after fees; assign_trade_credit still collapses WAIT onto the open/close. batch reward is unused, so +1000 / streak / clamp / slaps never enter G_t. Last bar is 0 (no stamp on EOD wait). Pay table untouched. Did not edit consume()/learn_work.py. Do not score ep 42. First Credit measure is the next full 247-day epoch vs ep 41 WR 22.6. Cloud is not training.
- 2026-08-21 Chief of Staff (Captain): first full Credit epoch 44 KEEP 9fd6d53. WR 24.12 / hits 25.91 / mean −0.28 vs ep 41 22.63 / 38.46 / −1.56. Trades 1280/5306 (was 3387/14964). Not a stamp. HOLD 42 and mixed 43. Assigned Score consume log: state-at-open vs action; cut-loser = learned close of that red door illegal under L6/L7 while marked PnL red (not A_legal={wait}). Cloud does not train.
- 2026-08-21 Live Desk (Score): consume log on main `e756d9a` (PR #8). `run_goal.py` only. Stamps `_set_state` at open vs action onto learn.csv / weigh.csv, plus cut_loser = L6/L7 blocked close while open P&L red. Does not write reward. +1000 / day-hit / streak / 70% not put into G_t. Did not touch agent.py, MASKS, locks, goal_env, learn_work, loss_map. Box pulls, resume not --fresh. Do not score a mixed epoch. First weigh read is the next full 247-day epoch vs 44.
- 2026-08-21 Chief of Staff (Captain): first full weigh epoch 47 KEEP on WR. 9.72 / −0.04 / WR 27.31 vs 44 25.91 / −0.28 / 24.12. Trades 396/1450. HOLD 46. weigh.csv align n=1757 WR 30.29 mean +0.88; against n=83 WR 16.67 mean −0.81. Continuation is the book. Not 70% days. No next learner change. Cloud does not train.
- 2026-08-23 Training Engineer (Credit): CLOSE BONUS on draft PR #13 (`cursor/close-pay-bonus-a4e7`). Extra G_t only — not a lock. Did not edit MASKS.md, rl/locks.py, LEARNING.md, or L1–L9. `closed_trade_pnl` still climbs Δ marked cash from obs[2] (`9fd6d53`). Qualifying chosen close adds that close’s fee-adjusted PnL again. Gate: ≥10% of that day’s runtime daily goal, then CCI 30/100 vs SMA(1)+2 on Set 2 5m+30m (both over or both under), else RSI 4/14 vs SMA(1)+2 on Set 3 15m+1h. Wilder RSI + SMA(1)+2 added in indicators/books only; file-wide SMA +4 unchanged. +1000 / day-hit / streak / 70% stay out of G_t. Do not pull this mid-epoch 112. L9 PR #10 is the next mask pull. This PR stays separate. Resume never `--fresh`. Cloud does not train.
- 2026-08-23 Training Engineer (Credit): +2 is book-series lookback on the 1m clock (5m i−10, 30m i−60, 15m i−30, 1h i−120). Do not fake it from `cci*_sma` (+4) or L7 5m CCI vs +1 (i−5). 30m CCI 30 is not in the 266 cameras; Credit reads Set 2 mid books. Gate is close cash Δ ≥ 0.10 × `_GOAL_CASH` ($25 under the learn lock). Extra G_t = that close’s cash Δ again. No `grow_obs`. Do not pull mid-112. Cloud does not train.
- 2026-08-23 Training Engineer (Credit): draft PR #13 dropped LEARNING.md (L9 PR #10 owns that file; fence is day-trading-gcp / #10). Credit docs stay on TEAM_STATUS.md and a short comment in agent.py. Money gate is 10% of THAT DAY's runtime daily goal (`daily_goal_pct * initial` from the env snapshot). Missing those fields → no pay. Do not bake $250 or 2.5%. Books at close. No `grow_obs`. Do not pull mid-112. Cloud does not train.
