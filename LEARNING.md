# How the policy may learn

`MASKS.md` is the lock source of truth. If a rule is not in `MASKS.md`, it is not a lock. Do not add, invert, or soften locks to make training easier.

---

## CLOSE BONUS — a pay Mark wrote, not a lock

This is not LOCK 9 and not a tenth lock. Do not put it in `MASKS.md`. L1–L9 fire math stays as written. L9 is the next mask pull (PR #10), not this file.

Credit reads the gate from the **books at the close bar**, same encoding as L9. **No cameras. No `grow_obs`. Eyes stays off this.** Do not pull mid-112. Resume, never `--fresh`.

A chosen close pays only if **both** are true:

1. **Money gate.** That close’s fee-adjusted PnL is at least **10% of THAT DAY’s runtime daily goal** (`daily_goal_pct * initial_balance`). Not a baked 2.5%. Losers do not qualify.
2. **Book path at the close bar** — CCI first; RSI only if CCI is off.

**CCI path (check first)** — Set 2 FAST 5m **and** Set 2 MIDDLE 30m together. CCI 30 and CCI 100, each vs now−2 bars on the 1-min master (`fast_cci30` / `fast_cci100` at `i` and `i-10`; `mid_cci30` / `mid_cci100` at `i` and `i-60`). Both over on 5m **and** both over on 30m, or both under on 5m **and** both under on 30m. One fail / equal / missing / not finite = that chart off. If 5m or 30m is off, CCI path is off.

Do not use L7’s +1 (`i-5`). Do not use file-wide `cci*_sma` (+4). Do not fake +2 from those.

**RSI path (else)** — only if CCI path is off. Set 3 FAST 15m **and** Set 3 MIDDLE 1h. Wilder RSI 4 and RSI 14, each vs applied SMA(1) shift +2 (`i-30` / `i-120`). Same both-over or both-under rule. RSI series live in indicators / books only — not an obs grow.

**Pay.** Keep the `9fd6d53` climb (fee-adjusted marked cash from `obs[2]`). Extra `G_t` is that close’s cash Δ again. Implemented in `closed_trade_pnl` / `assign_trade_credit`. Do not stamp the day. Wait / flatten still get 0. `+1000` / day-hit / streak / 70% stay out of `G_t`.

---

## The mask is a hard constraint

Feasible set is `A_legal(s)` only. You do not trade a lock violation for return.

Exploration (entropy, ε, noise) is applied **after** the mask, never before.

---

## What may not count as learning

Score order stays: **trade WR, then day hits, then mean P&L — not reward.**

Keep or revert from **trade WR**, not from reward. Cloud does not train.
