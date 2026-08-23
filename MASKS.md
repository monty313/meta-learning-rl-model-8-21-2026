# Masks in use

If it is not in this file, it is not a mask.
Code: `rl/locks.py`

Sets:

| Set | FAST | MIDDLE | SLOW |
| --- | ---- | ------ | ---- |
| 1 | 1m | 15m | 30m |
| 2 | 5m | 30m | 1h |
| 3 | 15m | 1h | 4h |
| 4 | 30m | 4h | 1d |

Applied SMA on a CCI or high/low = SMA(1) shift +4 (the value from 4 bars ago).

---

## LOCK 1 — Set 1 FAST (1m) Bollinger mids

BB mid 20 and BB mid 200. Price = 1m close.

- Price above both mids → **no sell**
- Price below both mids → **no buy**

If price is not beyond both mids, this lock is off.

---

## LOCK 2 — Set 2 FAST (5m) CCI pair vs 0

CCI 10 and CCI 100, each vs its applied SMA, and vs 0.
Both CCIs must pass. If one fails, this lock is off.

- CCI > its SMA **and** CCI > 0, on both 10 and 100 → **no sell**
- CCI < its SMA **and** CCI < 0, on both 10 and 100 → **no buy**

---

## LOCK 3 — Set 3 FAST (15m) CCI pair vs +50 / −50

Same CCI pair as lock 2. Levels are +50 and −50.

- CCI > its SMA **and** CCI > +50, on both 10 and 100 → **no sell**
- CCI < its SMA **and** CCI < −50, on both 10 and 100 → **no buy**

---

## LOCK 4 — Set 4 CCI pair vs 0 on 30m plus 4h or 1d

Same CCI-vs-SMA-and-0 test as lock 2.

- 30m no-sell **and** (4h no-sell **or** 1d no-sell) → **no sell**
- 30m no-buy **and** (4h no-buy **or** 1d no-buy) → **no buy**

30m alone is not enough. 4h or 1d alone is not enough.

---

## LOCK 5 — All sets, all three charts, shifted high / low

high_sma = high shifted +4  
low_sma = low shifted +4  
Price = close on that chart.

Must be true on FAST and MIDDLE and SLOW in that set.

- Price above both lines on all three → **no sell**
- Price below both lines on all three → **no buy**

If one of the three charts fails, this lock is off.

---

## LOCK 6 — 5m SMA(1) vs SMA(1) shift +2 (close)

5m close = SMA period 1. Shift +2 = two 5m bars ago.

- SMA(1) **above** SMA(1)+2 → **no close buy**
- SMA(1) **below** SMA(1)+2 → **no close sell**

If the two lines are equal, or 5m is not ready, this lock is off.

Wait is still allowed. End of day, daily goal, daily risk, lock flatten, and the 10% trade-risk cut can still close.

---

## LOCK 7 — 5m CCI 30 and 100 vs SMA(1)+1 and +50 / −50 (close)

Applied SMA = SMA(1) shift +1 (the CCI from one 5m bar ago).
Both CCIs must pass. If one fails, this lock is off.

- CCI > its SMA **and** CCI > +50, on both 30 and 100 → **no close buy**
- CCI < its SMA **and** CCI < −50, on both 30 and 100 → **no close sell**

---

## LOCK 8 — 5m CCI 10 and 100 vs 0 (open)

5m only. No SMA. Both CCIs must pass. If one fails, this lock is off.

- CCI 10 > 0 **and** CCI 100 > 0 → **no sell**
- CCI 10 < 0 **and** CCI 100 < 0 → **no buy**

---

## LOCK 9 — wait (three FAST clauses, SMA(1) shift +2)

One lock. Wait is illegal if **any** clause fires **and** `A_legal` without wait is non-empty.
If applying L9 would empty `A_legal`, L9 is off and wait stays.
L9 does not block buy, sell, or close. L9 does not invert.

A = CCI(30). B = CCI(100). Both CCIs must pass on that clause. One fail = that clause is off.

**Clause 1 — Set 2 FAST 5m** (shift +2 = `i-10`)

```
fire_up = both CCI (cci > sma and cci > +100)
fire_dn = both CCI (cci < sma and cci < −100)
```

**Clause 2 — Set 1 FAST 1m** (shift +2 = `i-2`)

```
fire_up = both CCI (cci > sma)   # no level
fire_dn = both CCI (cci < sma)   # no level
```

**Clause 3 — Set 3 FAST 15m** (shift +2 = `i-30`)

```
fire_up = both CCI (cci > sma and cci > +50)
fire_dn = both CCI (cci < sma and cci < −50)
```

Off per clause:

- missing / not finite series
- equal line (`cci == sma`)
- one CCI failing its pair
