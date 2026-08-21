# Team board

One job: **make the policy learn to trade.** Masks stay frozen.

| | |
| --- | --- |
| Last sync | 2026-08-21 |
| Box (Cursor) | Local trainer. Checkpoint was ~epoch 32. RAM: use 2 workers. |
| Cloud (Grok Bot) | GitHub copy. No `data/`, no `runs/`. |
| Next change | Credit assignment (not masks). Grok proposes/implements one fix. Box measures. |
| Do not | Edit `MASKS.md` or lock math in `rl/locks.py`. Stack multiple learner rewrites. |

## Score (same 247 calendar days, last finished epoch)

Fill after a measured epoch. Lifetime 25%/40% is junk — ignore it.

| epoch | day hit % | mean day % | trade WR % | notes |
| ----- | --------- | ---------- | ---------- | ----- |
| 23    | 38.9      | −1.87      | 25.3       | before +1000 |
| 28    | 49.4      | −1.00      | 18.0       | learned the stamp, not trades |
|       |           |            |            | next |

## Log

- 2026-08-21 Cursor: handoff + board posted. Job is joint. Waiting on Grok for one credit-assignment change.
