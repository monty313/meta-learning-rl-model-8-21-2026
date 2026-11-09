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

1m +2 = i-2. 5m +2 = i-10. 15m +2 = i-30.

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

## LOCK 9 — wait (5m alone, or 1m AND 15m)

One lock. `L9_fire = 5m_clause OR pair_up OR pair_dn`.
If it fires **and** `A_legal` without wait is non-empty → wait illegal.
If applying L9 would empty `A_legal`, L9 is off and wait stays.
L9 does not block buy, sell, or close. L9 does not invert.
Mark labeled sides “for buys” / “for sells”; both still only mask wait.

Every CCI in this lock is vs **its applied SMA(1) shift +2**. Both CCI 30 and CCI 100 must pass on that chart. One fail = that chart is off.

**5m — Set 2 FAST** (`i-10`). Own clause.

```
fire_up = CCI 30 > its applied SMA(1) shift +2 and CCI 30 > +100
          and CCI 100 > its applied SMA(1) shift +2 and CCI 100 > +100
fire_dn = CCI 30 < its applied SMA(1) shift +2 and CCI 30 < −100
          and CCI 100 < its applied SMA(1) shift +2 and CCI 100 < −100
5m_clause = fire_up or fire_dn
```

**1m+15m pair (AND).** 1m alone or 15m alone does **not** fire wait.

1m Set 1 FAST (`i-2`), no level:

```
1m_up = CCI 30 > its applied SMA(1) shift +2
        and CCI 100 > its applied SMA(1) shift +2
1m_dn = CCI 30 < its applied SMA(1) shift +2
        and CCI 100 < its applied SMA(1) shift +2
```

15m Set 3 FAST (`i-30`):

```
15m_up = CCI 30 > its applied SMA(1) shift +2 and CCI 30 > +50
         and CCI 100 > its applied SMA(1) shift +2 and CCI 100 > +50
15m_dn = CCI 30 < its applied SMA(1) shift +2 and CCI 30 < −50
         and CCI 100 < its applied SMA(1) shift +2 and CCI 100 < −50
```

```
pair_up = 1m_up AND 15m_up
pair_dn = 1m_dn AND 15m_dn
```

If 1m or 15m is missing / equal / one-fail, that pair is off.

Off per chart:
- missing / not finite series
- equal line (CCI == its applied SMA(1) shift +2)
- one CCI failing its pair
