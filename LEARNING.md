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

Wait is legal unless LOCK 9 fires. It is not always legal.

Set 2 FAST 5m only.
A = CCI(30) with SMA(1) shift +2
B = CCI(100) with SMA(1) shift +2
Same idiom as L7: one side passes only if CCI vs its SMA AND CCI vs the level.

```
one_above(cci, sma) = (cci > sma) and (cci > +100)
one_below(cci, sma) = (cci < sma) and (cci < −100)
fire_up = one_above(A) and one_above(B)
fire_dn = one_below(A) and one_below(B)
L9_fire = fire_up or fire_dn
```

When it fires: WAIT is illegal. L9 does not block buy, sell, or close. L9 does not invert into a buy or sell signal.

Off (not a fire):

- missing / not finite series
- equal line (`cci == sma`)
- one CCI failing its pair
- if applying L9 would make `A_legal` empty → L9 is off (do not crash). If the set without wait is empty, leave wait legal.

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
