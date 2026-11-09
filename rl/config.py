"""Sets, actions, and indicator settings from BOT_NOT_ALLOWED.md."""

from __future__ import annotations

SETS = {
    1: {"name": "set1", "fast": "1min", "middle": "15min", "slow": "30min"},
    2: {"name": "set2", "fast": "5min", "middle": "30min", "slow": "1h"},
    3: {"name": "set3", "fast": "15min", "middle": "1h", "slow": "4h"},
    4: {"name": "set4", "fast": "30min", "middle": "4h", "slow": "1D"},
}

# 0 hold / flat, 1 buy / long, 2 sell / short
HOLD, BUY, SELL = 0, 1, 2
ACTION_NAMES = {HOLD: "hold", BUY: "buy", SELL: "sell"}

BB_FAST = 20
BB_SLOW = 200
BB_DEV = 1.0

CCI_FAST = 10
CCI_MID = 30
CCI_SLOW = 100
SMA_SHIFT = 4
# Close-bonus legs only. L1–L8 keep SMA_SHIFT +4. L9's +2 stays L9-only.
RSI_FAST = 4
RSI_SLOW = 14
CLOSE_BONUS_SMA_SHIFT = 2
CLOSE_BONUS_PNL_FRAC = 0.10

LOCK3_SELL_LEVEL = 50.0
LOCK3_BUY_LEVEL = -50.0

# Daily money target (percent of initial balance)
INITIAL_BALANCE = 10_000.0
DAILY_GOAL_PCT = 0.03
DAILY_RISK_PCT = 0.025

# Ladder: easy risk first, then tighten. Fail the wall = start over.
LADDER_GOAL_PCT = 0.025
LADDER_RISK_START = 0.08
LADDER_FINE_AT = 0.03
LADDER_COARSE_STEP = 0.01
LADDER_FINE_STEP = 0.001
LADDER_RISK_FLOOR = 0.001
LADDER_STUCK_TRIES = 100

CCI_BONUS_LEVEL = 100.0
CCI_BONUS_HIGH = 140.0
CCI_BONUS_SMALL = 0.04
CCI_BONUS_BIG = 0.08
WIN_IMPROVE_BONUS = 0.03
GOAL_STREAK_BONUS = 0.45
BREACH_PENALTY = 1.0

SIZE_FRACS = (0.30, 0.60, 1.00)
MAX_POSITIONS = 12
STEP_RULE = "1min"

TRADE_SYMBOLS = ("US30",)

# CSV clock treated as UTC. London 08-17, New York 13-22, overlap 13-17.
LONDON_HOURS = (8, 17)
NY_HOURS = (13, 22)
