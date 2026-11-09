# How the policy may learn

`MASKS.md` is the lock source of truth. If a rule is not in `MASKS.md`, it is not a lock. Do not add, invert, or soften locks to make training easier.

---

## The mask is a hard constraint

Feasible set is `A_legal(s)` only. You do not trade a lock violation for return.

Exploration (entropy, ε, noise) is applied **after** the mask, never before. Sampling an illegal action to “see what happens” is illegal.

---

## What stays illegal while it learns

**Open (L1–L5 and L8 as written)**

- Buy-lock → buy and scale-in illegal.
- Sell-lock → sell and add-to-short illegal.
- A lock never tells you to take the other side.

**Close (L6 and L7 as written)**

- L6: 5m SMA(1) > SMA(1)+2 → close-buy illegal; the flip → close-sell illegal.
- L7: CCI 30 and 100 both > their SMA(1)+1 and > +50 → close-buy illegal; the flip vs −50 → close-sell illegal.
- Equal lines or one CCI failing its pair → that lock is **off**, not inverted.

**Wait (L9 as written)**

Wait is legal unless LOCK 9 fires **and** `A_legal` without wait is non-empty. It is not always legal.

L9 is one wait mask. `L9_fire = 5m_clause OR pair_up OR pair_dn`.
Every CCI in this lock is vs **its applied SMA(1) shift +2**. Both CCI 30 and CCI 100 must pass on that chart.

```
# Set 2 FAST 5m (i-10) — own clause
fire_up = CCI 30 > its applied SMA(1) shift +2 and CCI 30 > +100
          and CCI 100 > its applied SMA(1) shift +2 and CCI 100 > +100
fire_dn = CCI 30 < its applied SMA(1) shift +2 and CCI 30 < −100
          and CCI 100 < its applied SMA(1) shift +2 and CCI 100 < −100
5m_clause = fire_up or fire_dn

# 1m+15m pair (AND). 1m alone or 15m alone does not fire wait.
# Set 1 FAST 1m (i-2), no level
1m_up = CCI 30 > its applied SMA(1) shift +2
        and CCI 100 > its applied SMA(1) shift +2
1m_dn = CCI 30 < its applied SMA(1) shift +2
        and CCI 100 < its applied SMA(1) shift +2
# Set 3 FAST 15m (i-30)
15m_up = CCI 30 > its applied SMA(1) shift +2 and CCI 30 > +50
         and CCI 100 > its applied SMA(1) shift +2 and CCI 100 > +50
15m_dn = CCI 30 < its applied SMA(1) shift +2 and CCI 30 < −50
         and CCI 100 < its applied SMA(1) shift +2 and CCI 100 < −50
pair_up = 1m_up AND 15m_up
pair_dn = 1m_dn AND 15m_dn
```

If it fires: WAIT is illegal. L9 does not block buy, sell, or close. L9 does not invert.
Sides labeled “for buys” / “for sells” still only mask wait.

Off per chart: missing / not finite; equal line (CCI == its applied SMA(1) shift +2); one CCI failing its pair.
If 1m or 15m is off, the pair is off.
If applying L9 would empty `A_legal`, L9 is off and wait stays.

**Unknown**

- Missing series does not fire a lock.
- Do not impute BB, CCI, or SMA to force a fire or a pass.
- Not ready = off.

**Forced exits are not locks**

EOD, daily goal, daily risk, lock flatten, 10% trade-risk cut still execute. They are not a reason to drop L6/L7/L9. They are not exploration.

---

## What the learner may explore

- **Wait** is legal except when L9 fires and some other action remains in `A_legal`.
- **Legal opens:** buy only when no buy-lock hits; sell only when no sell-lock hits. If both sides are legal, the policy may choose. If neither is, and L9 is off, wait.
- **Legal closes:** learned close of a long only when L6/L7 do not block close-buy; learned close of a short only when they do not block close-sell.

---

## What may not count as learning

Score order stays: **trade WR, then day hits, then mean P&L — not reward.**

Keep or revert from **trade WR**, not from reward.
