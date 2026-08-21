"""Risk ladder: pass a day, tighten risk. Hit the wall, start over."""

from __future__ import annotations

from rl.config import (
    LADDER_COARSE_STEP,
    LADDER_FINE_AT,
    LADDER_FINE_STEP,
    LADDER_RISK_FLOOR,
    LADDER_RISK_START,
)


def tighter_risk(risk_pct: float) -> float:
    """8% → 7% → … → 3%, then 2.9%, 2.8%, … down to the floor."""
    risk = float(risk_pct)
    if risk > LADDER_FINE_AT + 1e-12:
        return max(LADDER_FINE_AT, round(risk - LADDER_COARSE_STEP, 6))
    return max(LADDER_RISK_FLOOR, round(risk - LADDER_FINE_STEP, 6))


def reset_risk() -> float:
    return float(LADDER_RISK_START)
