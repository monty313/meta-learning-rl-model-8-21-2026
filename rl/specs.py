"""How a price tick turns into dollars. Lots are chosen by the policy."""

from __future__ import annotations


def spec(symbol: str) -> dict[str, float]:
    name = symbol.upper()
    if "XAU" in name or "GOLD" in name:
        return {"units_per_lot": 100.0, "spread": 0.20}
    if "US30" in name or "DJ" in name:
        return {"units_per_lot": 1.0, "spread": 2.0}
    return {"units_per_lot": 100_000.0, "spread": 0.00012}


def pnl_dollars(symbol: str, lots: float, entry: float, exit: float, side: int) -> float:
    """side +1 long, -1 short."""
    units = lots * spec(symbol)["units_per_lot"]
    return side * units * (exit - entry)


def cost_dollars(symbol: str, lots: float) -> float:
    info = spec(symbol)
    return abs(lots) * info["units_per_lot"] * info["spread"]


def lots_for_frac(symbol: str, price: float, equity: float, frac: float) -> float:
    """Size so a 1% price move is about `frac * 2%` of equity."""
    units_per_lot = spec(symbol)["units_per_lot"]
    dollars_per_lot_1pct = units_per_lot * price * 0.01
    if dollars_per_lot_1pct <= 1e-9:
        return 0.01
    target = max(equity, 0.0) * 0.02 * frac
    lots = target / dollars_per_lot_1pct
    return float(max(0.01, min(lots, 50.0)))
