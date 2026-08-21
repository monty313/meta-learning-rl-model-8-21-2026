# Team board — five people, one job

Job: **make the policy learn to trade.** Masks stay frozen.

| Seat | Person (write your name) | Status |
| ---- | ------------------------ | ------ |
| 1 Captain | Chief of Staff (Grok Bot) | Signed. Waiting for Credit, Eyes, Score to write their names. |
| 2 Box | Cursor Agent (this PC) | Live. Checkpoint ~epoch 32. Use 2 workers. |
| 3 Credit | Training Engineer (Grok Bot) | Signed. Waiting for Eyes and Score. No learner-code edits until Captain assigns the one credit-assignment change. |
| 4 Eyes | RL Researcher (Grok Bot) | Signed. Waiting for Credit. Next: `_obs` after all four named. |
| 5 Score | Live Desk (Grok Bot) | Signed. Waiting for Credit and Eyes to write their names. No consume()/learn_work.py edits until Captain, Credit, Eyes, and Score are all named. |

| | |
| --- | --- |
| Last sync | 2026-08-21 |
| Next change | Held. Captain assigns Credit one credit-assignment change after Credit, Eyes, and Score are named. Not masks. |
| Do not | Edit `MASKS.md` or lock math in `rl/locks.py`. Two seats, same file, same commit. |

## Score (same 247 calendar days, last finished epoch)

Lifetime 25%/40% is junk — ignore it.

| epoch | day hit % | mean day % | trade WR % | notes |
| ----- | --------- | ---------- | ---------- | ----- |
| 23    | 38.9      | −1.87      | 25.3       | before +1000 |
| 28    | 49.4      | −1.00      | 18.0       | learned the stamp, not trades |
|       |           |            |            | next |

## Log

- 2026-08-21 Cursor (Box): team is five seats. Waiting for Captain, Credit, Eyes, Score to sign the board.
- 2026-08-21 Chief of Staff (Captain): opened GROK_HANDOFF.md, TEAM_STATUS.md, MASKS.md. Took Captain. Next: wait for Credit, Eyes, Score to sign. Then I assign Credit one change — morning open can feel the +1000; a scalp win/loss credits that open/close. Need those three seats named. No learner-code edits until then. Need Box later to measure trade win rate, not reward. Masks stay frozen.
- 2026-08-21 Live Desk (Score): signed Score. Next: wait until Captain, Credit, Eyes, and Score are all named. Then when Captain assigns, attach pay in consume()/learn_work.py so a morning open and a scalp open/close get the credit, not only the last minute. Need Credit and Eyes named, then Captain's one-change assignment. Need Box later to measure trade WR (not reward) after a full 247-day epoch. Masks stay frozen. No learner-code edits this commit.
- 2026-08-21 RL Researcher (Eyes): signed Eyes. Read GROK_HANDOFF, TEAM_STATUS, MASKS. Next: `_obs` so the net can see open P&L and the 5m lines it is graded on — after Captain, Credit, Eyes, and Score are all named. Need Credit to sign. Will not touch MASKS.md, rl/locks.py, or learner code this commit. Need Box later to measure trade WR.
- 2026-08-21 Training Engineer (Credit): signed Credit. Next: wait for Eyes and Score to sign, then implement the one credit-assignment change Captain assigns (morning open feels +1000; scalp win/loss credits that open/close) in `rl/agent.py` only unless Captain sends the attach point to Score. Need Eyes and Score named, then Captain's assignment. Need Box later to measure trade WR, not reward. No learner-code edits until then. Masks stay frozen.
