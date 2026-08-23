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

## LOCK 9 — 5m CCI 30 and 100 vs SMA(1)+2 and +100 / −100 (wait)

Set 2 FAST 5m only.
A = CCI(30) with SMA(1) shift +2 (the CCI from two 5m bars ago).
B = CCI(100) with SMA(1) shift +2.
Same idiom as L7: one side passes only if CCI vs its SMA **and** CCI vs the level.
Both CCIs must pass. If one fails, this lock is off.

```
one_above(cci, sma) = (cci > sma) and (cci > +100)
one_below(cci, sma) = (cci < sma) and (cci < −100)
fire_up = one_above(A) and one_above(B)
fire_dn = one_below(A) and one_below(B)
L9_fire = fire_up or fire_dn
```

- fire_up → **no wait**
- fire_dn → **no wait**

Off (not a fire):

- missing / not finite series
- equal line (`cci == sma`)
- one CCI failing its pair
- if applying L9 would make `A_legal` empty → L9 is off (do not crash). If the set without wait is empty, leave wait legal.

This lock does not block buy, sell, or close. It does not invert into a buy or sell signal.

---

## LOCK 10 — 1m CCI 30 and 100 vs SMA(1)+2 (wait)

Set 1 FAST 1m only.
A = CCI(30) with SMA(1) shift +2 (the CCI from two 1m bars ago).
B = CCI(100) with SMA(1) shift +2.
Both CCIs must pass. If one fails, this lock is off.
No level. Above only. No downside flip.

```
one_above(cci, sma) = (cci > sma)
fire = one_above(A) and one_above(B)
```

- fire → **no wait**

Off (not a fire):

- missing / not finite series
- equal line (`cci == sma`)
- one CCI failing its pair
- if applying this wait-mask would make `A_legal` empty → off (do not crash). If the set without wait is empty, leave wait legal.

This lock does not block buy, sell, or close. It does not invert into a buy or sell signal.

---

## LOCK 11 — 15m CCI 30 and 100 vs SMA(1)+2 and +50 (wait)

Set 3 FAST 15m only.
A = CCI(30) with SMA(1) shift +2 (the CCI from two 15m bars ago).
B = CCI(100) with SMA(1) shift +2.
Same idiom as L7 on the upside only: CCI vs its SMA **and** CCI vs +50.
Both CCIs must pass. If one fails, this lock is off.
No downside flip.

```
one_above(cci, sma) = (cci > sma) and (cci > +50)
fire = one_above(A) and one_above(B)
```

- fire → **no wait**

Off (not a fire):

- missing / not finite series
- equal line (`cci == sma`)
- one CCI failing its pair
- if applying this wait-mask would make `A_legal` empty → off (do not crash). If the set without wait is empty, leave wait legal.

This lock does not block buy, sell, or close. It does not invert into a buy or sell signal.

Wait is illegal if L9 or L10 or L11 fires **and** some other action remains in `A_legal`.
