# meta-learning-rl-model-8-21-2026 — IRAC handoff (2026-10-17)

## Issue
Meta-RL bot generalizing across timeframe groups A-D with domain randomization; goal 3%/day at -2.5% risk.
Central question: Policy not learning: keep ep47 WR 27.31%, mean -0.04; TEAM_STATUS says 'Hits 9.7 is not 70% progress'.

## Rule
BOT_NOT_ALLOWED.md (only locks), MASKS.md, rl/locks.py frozen. Doctrine: scalping-only; 5m CCI 30/100 burst entry; 1R=0.25% equity; max 4 concurrent; daily floor -3R; pyramid winners OK, add-to-losers banned.

## Application
28 commits, last 93124a4 2026-08-21; GitHub push 2026-09-06. TEAM_STATUS.md: 'HOLD. No learner edit.' Keep 9fd6d53. e756d9a score log. GROK_HANDOFF.md present. Tests in tests/ (not run).

## Conclusion
Status: stalled. Blocked on learner design (HOLD). Doctrine 3%/day goal conflicts with -3R floor.
Next: 1) Decide next learner change. 2) Align goal with 1R=0.25%.
