# Bot is NOT allowed

This file is the fence.
If a line is here, the bot cannot do it.
No "maybe". No override. Locked.

We start with locks on the FAST chart.
More locks get added later in the same shape.

---

## Mirror rule (buys and sells)

You write the **buy block**.
The **sell block** is the exact flip.

```
BUY lock fires   →   flip the sides / the signs   →   SELL lock
```

Example of a flip:

```
both lines ABOVE 0   →   SELL locked
both lines BELOW 0   →   BUY locked
```

If a lock names only one side, still write the flip in this file
so the bot never has to guess.

---

## How to read this

```
FAST     = entry chart     (1m, or 5m, or 15m, or 30m)
MIDDLE   = context chart
SLOW     = big-picture chart
```

Most locks are FAST only.
Set 4 also needs FAST plus one slower chart.
LOCK 5 must be true on **all three** charts in the set.

Set 1 = Group A.
Set 2 = Group B.
Set 3 = Group C.
Set 4 = Group D.

---

## Timeframe groups (same 3 layers)

| Group | FAST | MIDDLE | SLOW |
| ----- | ---- | ------ | ---- |
| A     | 1m   | 15m    | 30m  |
| B     | 5m   | 30m    | 1h   |
| C     | 15m  | 1h     | 4h   |
| D     | 30m  | 4h     | 1d   |

The lock talks about FAST, not one clock forever.

---

## Indicators for LOCK 1 (Set 1 / Group A)

- Bollinger mid line, period **20**, deviation **1**
- Bollinger mid line, period **200**, deviation **1**
- Price = the FAST chart close (unless we say otherwise later)

"Both middles" means:

```
price  >  BB20 mid
AND
price  >  BB200 mid
```

If price is under even ONE mid, this lock does not fire.

---

## LOCK 1 — No sell when FAST is over both middles

**Status:** ON
**Applies to:** Group A first (FAST = 1m)
**Action blocked:** SELL
**Other actions:** not blocked by this lock (buy / hold / wait stay open unless a later lock says so)

### Plain words

On the FAST chart:
if price is above the BB20 middle
AND
price is above the BB200 middle
→ the bot must not sell.

### Check (do this in order)

1. Are we on the FAST chart for this group?
2. Is price > BB20 mid?
3. Is price > BB200 mid?
4. If 1 and 2 and 3 are YES → **SELL is illegal**

### What the bot must do when locked

- Do not place a sell
- Do not add to a short
- If a sell is already open, this lock does not say to buy

---

## LOCK 1B — No buy when FAST is under both middles

**Status:** ON
**Applies to:** Group A first (FAST = 1m)  = flip of LOCK 1
**Action blocked:** BUY
**Other actions:** not blocked by this lock (sell / hold / wait stay open unless a later lock says so)

### Plain words

On the FAST chart:
if price is below the BB20 middle
AND
price is below the BB200 middle
→ the bot must not buy.

### Check (do this in order)

1. Are we on the FAST chart for this group?
2. Is price < BB20 mid?
3. Is price < BB200 mid?
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### What the bot must do when locked

- Do not place a buy
- Do not scale in
- If a buy is already open, this lock does not say to sell

---

## Indicators for LOCK 2 (Set 2 / Group B)

On FAST only. FAST for Set 2 is **5m**.

There are **two** indicators. Not four.

```
Indicator A     CCI 10     +  SMA applied to that CCI
Indicator B     CCI 100    +  SMA applied to that CCI
```

On each CCI, the applied SMA is:

- SMA period **1**
- shift **+4**

```
A = CCI(10)   with   SMA(1) shift +4  on it
B = CCI(100)  with   SMA(1) shift +4  on it
```

Zero line = **0**.

For **one** CCI (10 or 100), sell-side is true only if **both**:
the CCI is **above its applied SMA**
AND
the CCI is **above 0**.

For **one** CCI, buy-side is true only if **both**:
the CCI is **below its applied SMA**
AND
the CCI is **below 0**.

Lock 2 needs this on **CCI 10 and CCI 100 at the same time**.

---

## LOCK 2 — Set 2 FAST (5m): CCI pair vs zero

**Status:** ON
**Applies to:** Set 2 / Group B, FAST = 5m only
**Action blocked:** SELL or BUY (see which side below)
**Other charts:** 30m and 1h are not in this lock

This is one pair.
SELL is written first (as given).
BUY is the exact opposite.

### 2A — SELL locked (A and B both above 0)

### Plain words

On the 5m chart:
if indicator A is above 0
AND
indicator B is above 0
→ the bot must not sell.

Sell-side for one CCI = CCI > its SMA **and** CCI > 0.

```
   A  CCI10  > SMA  and  > 0
   B  CCI100 > SMA  and  > 0
                    SELL LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 10 > its SMA **and** CCI 10 > 0?
3. CCI 100 > its SMA **and** CCI 100 > 0?
4. If 1 and 2 and 3 are YES → **SELL is illegal**

### 2B — BUY locked (A and B both below 0)  = opposite of 2A

### Plain words

On the 5m chart:
if indicator A is below 0
AND
indicator B is below 0
→ the bot must not buy.

Buy-side for one CCI = CCI < its SMA **and** CCI < 0.

```
   A  CCI10  < SMA  and  < 0
   B  CCI100 < SMA  and  < 0
                    BUY LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 10 < its SMA **and** CCI 10 < 0?
3. CCI 100 < its SMA **and** CCI 100 < 0?
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### When this pair does NOT fire

If CCI 10 or CCI 100 fails its pair of checks → no lock 2.
CCI above 0 but under its SMA → not a sell lock.
CCI below 0 but over its SMA → not a buy lock.

### What the bot must do when locked

- 2A: do not place a sell, do not add to a short
- 2B: do not place a buy, do not add to a long
- Do not “fade it” while both indicators are still on the locked side of 0
- This lock does not close an open trade by itself

---

## Indicators for LOCK 3 (Set 3 / Group C)

On FAST only. FAST for Set 3 is **15m**.

Same two indicators as Set 2:

```
A = CCI(10)   with   SMA(1) shift +4  on it
B = CCI(100)  with   SMA(1) shift +4  on it
```

Levels are **not** 0.

```
+50   = sell side
-50   = buy side
```

"Above +50" for one CCI means:
the CCI is **above its applied SMA**
AND
the CCI is **above +50**.

"Below -50" for one CCI means:
the CCI is **below its applied SMA**
AND
the CCI is **below -50**.

Same as lock 2: both CCI 10 and CCI 100 must pass at the same time.

---

## LOCK 3 — Set 3 FAST (15m): CCI pair vs +50 / -50

**Status:** ON
**Applies to:** Set 3 / Group C, FAST = 15m only
**Action blocked:** SELL or BUY (see which side below)
**Other charts:** 1h and 4h are not in this lock

Same shape as LOCK 2.
Only the clock and the levels change.

### 3A — SELL locked (A and B both above +50)

### Plain words

On the 15m chart:
if indicator A is above +50
AND
indicator B is above +50
→ the bot must not sell.

```
   A  CCI10 + SMA    x  x
   B  CCI100 + SMA   x  x
   --------------- +50
   ---------------  0
   --------------- -50
                    SELL LOCKED
```

### Check (do this in order)

1. Are we on Set 3 FAST (15m)?
2. Is A above +50?  (CCI 10 > +50 and its SMA > +50)
3. Is B above +50?  (CCI 100 > +50 and its SMA > +50)
4. If 1 and 2 and 3 are YES → **SELL is illegal**

### 3B — BUY locked (A and B both below -50)  = opposite of 3A

### Plain words

On the 15m chart:
if indicator A is below -50
AND
indicator B is below -50
→ the bot must not buy.

```
   --------------- +50
   ---------------  0
   --------------- -50
   A  CCI10 + SMA    x  x
   B  CCI100 + SMA   x  x
                    BUY LOCKED
```

### Check (do this in order)

1. Are we on Set 3 FAST (15m)?
2. Is A below -50?  (CCI 10 < -50 and its SMA < -50)
3. Is B below -50?  (CCI 100 < -50 and its SMA < -50)
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### When this pair does NOT fire

If A and B are not both past the same level → no CCI lock.
Between -50 and +50 does not fire this lock.
If a CCI is above +50 but its own SMA is not → that indicator is not “above +50”.

### What the bot must do when locked

- 3A: do not place a sell, do not add to a short
- 3B: do not place a buy, do not add to a long
- Do not “fade it” while both indicators are still past the locked level
- This lock does not close an open trade by itself

---

## Indicators for LOCK 4 (Set 4 / Group D)

Same two indicators as Set 2.
Same zero line as Set 2.

```
A = CCI(10)   with   SMA(1) shift +4  on it
B = CCI(100)  with   SMA(1) shift +4  on it
```

Level = **0**.

This lock is **not** 30m alone.

It must be true on **30m and one other chart in this set**:

```
pair 1     30m  +  4h
pair 2     30m  +  1d
```

30m is always required.
Then 4h **or** 1d must also match.

"Above 0" on one chart means:
A is above 0 on that chart
AND
B is above 0 on that chart
(CCI and its SMA, same as Set 2)

---

## LOCK 4 — Set 4: CCI pair vs 0 on 30m + one other

**Status:** ON
**Applies to:** Set 4 / Group D
**Must use:** 30m (FAST) plus 4h (MIDDLE) or 1d (SLOW)
**Action blocked:** SELL or BUY (see which side below)

Same shape as LOCK 2.
Clock rule is the only change.

### 4A — SELL locked

### Plain words

if 30m is above 0
AND
(4h is above 0  OR  1d is above 0)
→ the bot must not sell.

```
30m   A+B above 0     required
4h    A+B above 0     one of these
1d    A+B above 0     is enough
                    SELL LOCKED
```

### Check (do this in order)

1. Are we in Set 4?
2. Is 30m above 0?  (A and B both above 0)
3. Is 4h above 0  OR  1d above 0?
4. If 1 and 2 and 3 are YES → **SELL is illegal**

### 4B — BUY locked  = opposite of 4A

### Plain words

if 30m is below 0
AND
(4h is below 0  OR  1d is below 0)
→ the bot must not buy.

```
30m   A+B below 0     required
4h    A+B below 0     one of these
1d    A+B below 0     is enough
                    BUY LOCKED
```

### Check (do this in order)

1. Are we in Set 4?
2. Is 30m below 0?  (A and B both below 0)
3. Is 4h below 0  OR  1d below 0?
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### When this pair does NOT fire

30m alone is not enough.
If 30m matches, but 4h and 1d do not → no lock.
If 4h or 1d matches, but 30m does not → no lock.

### What the bot must do when locked

- 4A: do not place a sell, do not add to a short
- 4B: do not place a buy, do not add to a long
- Do not “fade it” while 30m and that other chart are still on the locked side of 0
- This lock does not close an open trade by itself

---

## Indicators for LOCK 5 (all sets)

Two lines. Same on every chart.

```
high_sma  = SMA(1) applied to HIGH,  shift +4
low_sma   = SMA(1) applied to LOW,   shift +4
```

Price = close on that chart (unless we say otherwise later).

"Above both lines" on one chart:

```
price  >  high_sma
AND
price  >  low_sma
```

"Below both lines" on one chart:

```
price  <  high_sma
AND
price  <  low_sma
```

This lock is not FAST-only.
It must be true on **FAST and MIDDLE and SLOW** in the same set.

```
Set 1    1m   +  15m  +  30m
Set 2    5m   +  30m  +  1h
Set 3    15m  +  1h   +  4h
Set 4    30m  +  4h   +  1d
```

If even one of the three charts fails → this lock does not fire.

---

## LOCK 5 — All sets: price vs shifted high / low on all three TFs

**Status:** ON
**Applies to:** every set (1, 2, 3, 4)
**Must use:** all three timeframes in that set
**Action blocked:** SELL or BUY (see which side below)

### 5A — SELL locked (above both lines on all three)

### Plain words

In the set you are in:
if price is above both lines on FAST
AND above both lines on MIDDLE
AND above both lines on SLOW
→ the bot must not sell.

```
FAST     price above high_sma and low_sma
MIDDLE   price above high_sma and low_sma
SLOW     price above high_sma and low_sma
                              SELL LOCKED
```

### Check (do this in order)

1. Which set are we in? Use that set’s three charts.
2. FAST:  price > high_sma AND price > low_sma?
3. MIDDLE: price > high_sma AND price > low_sma?
4. SLOW:  price > high_sma AND price > low_sma?
5. If 1 through 4 are YES → **SELL is illegal**

### 5B — BUY locked (below both lines on all three)  = opposite of 5A

### Plain words

In the set you are in:
if price is below both lines on FAST
AND below both lines on MIDDLE
AND below both lines on SLOW
→ the bot must not buy.

```
FAST     price below high_sma and low_sma
MIDDLE   price below high_sma and low_sma
SLOW     price below high_sma and low_sma
                              BUY LOCKED
```

### Check (do this in order)

1. Which set are we in? Use that set’s three charts.
2. FAST:  price < high_sma AND price < low_sma?
3. MIDDLE: price < high_sma AND price < low_sma?
4. SLOW:  price < high_sma AND price < low_sma?
5. If 1 through 4 are YES → **BUY is illegal**

### When this pair does NOT fire

Two charts matching is not enough.
If FAST and MIDDLE are above both, but SLOW is not → no sell lock.
Mixed (one chart above, one below) → no lock.

### What the bot must do when locked

- 5A: do not place a sell, do not add to a short
- 5B: do not place a buy, do not add to a long
- Do not “fade it” while all three charts are still on the locked side
- This lock does not close an open trade by itself

---

## Indicators for LOCK 6 (Set 2 / Group B)

On FAST only. FAST for Set 2 is **5m**.

This is a **close** lock.

```
now    = SMA(1)           = the 5m close
ago2   = SMA(1) shift +2  = the 5m close from two 5m bars ago
```

If the two lines are equal, or 5m is not ready, this lock is off.

---

## LOCK 6 — Set 2 FAST (5m): SMA(1) vs SMA(1)+2 (close)

**Status:** ON
**Applies to:** Set 2 / Group B, FAST = 5m only
**Action blocked:** CLOSE BUY or CLOSE SELL (see which side below)
**Other actions:** wait stays open. End of day, daily goal, daily risk, lock flatten, and the 10% trade-risk cut can still close.
**Other charts:** 30m and 1h are not in this lock

This is one pair.
CLOSE BUY is written first (as given).
CLOSE SELL is the exact opposite.

### 6A — CLOSE BUY locked (SMA now above SMA two bars ago)

### Plain words

On the 5m chart:
if SMA(1) is above SMA(1)+2
→ the bot must not close a buy.

```
   now    SMA(1)
   ago2   SMA(1)+2
                    CLOSE BUY LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. Is 5m ready?
3. Is SMA(1) > SMA(1)+2?
4. If 1 and 2 and 3 are YES → **CLOSE BUY is illegal**

### 6B — CLOSE SELL locked (SMA now below SMA two bars ago)  = opposite of 6A

### Plain words

On the 5m chart:
if SMA(1) is below SMA(1)+2
→ the bot must not close a sell.

```
   ago2   SMA(1)+2
   now    SMA(1)
                    CLOSE SELL LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. Is 5m ready?
3. Is SMA(1) < SMA(1)+2?
4. If 1 and 2 and 3 are YES → **CLOSE SELL is illegal**

### When this pair does NOT fire

If the two lines are equal → no lock 6.
If 5m is not ready → no lock 6.

### What the bot must do when locked

- 6A: do not close a buy
- 6B: do not close a sell
- Wait is still allowed
- End of day, daily goal, daily risk, lock flatten, and the 10% trade-risk cut can still close

---

## Indicators for LOCK 7 (Set 2 / Group B)

On FAST only. FAST for Set 2 is **5m**.

This is a **close** lock.

There are **two** indicators. Not four.

```
Indicator A     CCI 30     +  SMA applied to that CCI
Indicator B     CCI 100    +  SMA applied to that CCI
```

On each CCI, the applied SMA is:

- SMA period **1**
- shift **+1**

```
A = CCI(30)   with   SMA(1) shift +1  on it
B = CCI(100)  with   SMA(1) shift +1  on it
```

Shift +1 = the CCI from one 5m bar ago.

Levels:

```
+50   = close-buy side
-50   = close-sell side
```

"Above +50" for one CCI means:
the CCI is **above its applied SMA**
AND
the CCI is **above +50**.

"Below -50" for one CCI means:
the CCI is **below its applied SMA**
AND
the CCI is **below −50**.

Lock 7 needs this on **CCI 30 and CCI 100 at the same time**.
If one fails, this lock is off.

---

## LOCK 7 — Set 2 FAST (5m): CCI 30 and 100 vs SMA(1)+1 and +50 / −50 (close)

**Status:** ON
**Applies to:** Set 2 / Group B, FAST = 5m only
**Action blocked:** CLOSE BUY or CLOSE SELL (see which side below)
**Other charts:** 30m and 1h are not in this lock

This is one pair.
CLOSE BUY is written first (as given).
CLOSE SELL is the exact opposite.

### 7A — CLOSE BUY locked (A and B both above +50)

### Plain words

On the 5m chart:
if CCI 30 is above its SMA **and** above +50
AND
CCI 100 is above its SMA **and** above +50
→ the bot must not close a buy.

```
   A  CCI30  > SMA  and  > +50
   B  CCI100 > SMA  and  > +50
                    CLOSE BUY LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 30 > its SMA **and** CCI 30 > +50?
3. CCI 100 > its SMA **and** CCI 100 > +50?
4. If 1 and 2 and 3 are YES → **CLOSE BUY is illegal**

### 7B — CLOSE SELL locked (A and B both below −50)  = opposite of 7A

### Plain words

On the 5m chart:
if CCI 30 is below its SMA **and** below −50
AND
CCI 100 is below its SMA **and** below −50
→ the bot must not close a sell.

```
   A  CCI30  < SMA  and  < −50
   B  CCI100 < SMA  and  < −50
                    CLOSE SELL LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 30 < its SMA **and** CCI 30 < −50?
3. CCI 100 < its SMA **and** CCI 100 < −50?
4. If 1 and 2 and 3 are YES → **CLOSE SELL is illegal**

### When this pair does NOT fire

If CCI 30 or CCI 100 fails its pair of checks → no lock 7.
CCI above +50 but under its SMA → not a close-buy lock.
CCI below −50 but over its SMA → not a close-sell lock.

### What the bot must do when locked

- 7A: do not close a buy
- 7B: do not close a sell

---

## Indicators for LOCK 8 (Set 2 / Group B)

On FAST only. FAST for Set 2 is **5m**.

This is an **open** lock. Same family as locks 1–5.

There are **two** indicators. No SMA.

```
A = CCI(10)
B = CCI(100)
```

Zero line = **0**.

Lock 8 needs this on **CCI 10 and CCI 100 at the same time**.
If one fails, this lock is off.

---

## LOCK 8 — Set 2 FAST (5m): CCI 10 and 100 vs 0 (open)

**Status:** ON
**Applies to:** Set 2 / Group B, FAST = 5m only
**Action blocked:** SELL or BUY (see which side below)
**Other charts:** 30m and 1h are not in this lock

This is one pair.
SELL is written first (as given).
BUY is the exact opposite.

### 8A — SELL locked (A and B both above 0)

### Plain words

On the 5m chart:
if CCI 10 is above 0
AND
CCI 100 is above 0
→ the bot must not sell.

```
   A  CCI10  > 0
   B  CCI100 > 0
                    SELL LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 10 > 0?
3. CCI 100 > 0?
4. If 1 and 2 and 3 are YES → **SELL is illegal**

### 8B — BUY locked (A and B both below 0)  = opposite of 8A

### Plain words

On the 5m chart:
if CCI 10 is below 0
AND
CCI 100 is below 0
→ the bot must not buy.

```
   A  CCI10  < 0
   B  CCI100 < 0
                    BUY LOCKED
```

### Check (do this in order)

1. Are we on Set 2 FAST (5m)?
2. CCI 10 < 0?
3. CCI 100 < 0?
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### When this pair does NOT fire

If CCI 10 or CCI 100 fails its check → no lock 8.

### What the bot must do when locked

- 8A: do not place a sell, do not add to a short
- 8B: do not place a buy, do not add to a long
- Do not “fade it” while both indicators are still on the locked side of 0
- This lock does not close an open trade by itself

---

## Indicators for LOCK 9 (wait — 5m OR (1m AND 15m) pair)

This is **one wait mask**. Not a buy lock. Not a sell lock. Does not invert.

Same pair on each FAST chart:

```
A = CCI(30) vs its applied SMA(1) shift +2
B = CCI(100) vs its applied SMA(1) shift +2
```

Every CCI in this lock is vs its applied SMA(1) shift +2. Do not write a bare CCI-vs-SMA.

5m is its own clause. It is not ANDed into the 1m+15m pair.

```
Set 2 FAST 5m
fire_up = both vs applied SMA(1) shift +2 and +100
fire_dn = both vs applied SMA(1) shift +2 and −100
5m_clause = fire_up or fire_dn
```

1m and 15m work together (AND across charts). Both CCIs must pass on that chart vs their applied SMA(1) shift +2.

```
1m  Set 1 FAST   both vs applied SMA(1) shift +2                 (no level)
15m Set 3 FAST   both vs applied SMA(1) shift +2 and ±50
pair_up  (“for buys”)  = 1m both above their applied SMA(1) shift +2
                         AND 15m both above their applied SMA(1) shift +2 and +50
pair_dn  (“for sells”) = 1m both below their applied SMA(1) shift +2
                         AND 15m both below their applied SMA(1) shift +2 and −50
```

The buy/sell labels name the side of the pair. Both sides still mask **wait** only.

```
L9_fire = 5m_clause OR pair_up OR pair_dn
```

Off per chart: missing / not finite; equal line (CCI == its applied SMA(1) shift +2); one CCI failing its pair.
If 1m or 15m is off, that pair is off. 5m off does not kill the pair. Pair off does not kill 5m.
If applying would empty `A_legal` → off, wait stays.

---

## LOCK 9 — Wait illegal if 5m fires or the 1m+15m pair fires

**Status:** ON
**Applies to:** Set 2 FAST 5m as its own clause; Set 1 FAST 1m AND Set 3 FAST 15m as one pair
**Action blocked:** WAIT
**Other actions:** buy, sell, and close stay open. This lock does not invert. Not a buy lock. Not a sell lock.

### Plain words

If the 5m clause fires
OR the 1m+15m pair fires on either side
AND
`A_legal` without wait is non-empty
→ the bot must not wait.

### 5m clause — Set 2 FAST (own clause)

```
   A = CCI(30) vs its applied SMA(1) shift +2
   B = CCI(100) vs its applied SMA(1) shift +2
   fire_up   A and B   above applied SMA(1) shift +2  and  > +100
   fire_dn   A and B   below applied SMA(1) shift +2  and  < −100
   5m_clause = fire_up or fire_dn
                    WAIT LOCKED
```

5m is not ANDed into the pair. Pair off does not kill 5m.

### pair_up — 1m AND 15m both above  (“for buys”, wait only)

```
   1m   A = CCI(30) vs its applied SMA(1) shift +2
   1m   B = CCI(100) vs its applied SMA(1) shift +2
   1m   A and B   above applied SMA(1) shift +2                 (no level)
   15m  A = CCI(30) vs its applied SMA(1) shift +2
   15m  B = CCI(100) vs its applied SMA(1) shift +2
   15m  A and B   above applied SMA(1) shift +2  and  > +50
                    WAIT LOCKED
```

1m alone is not enough. 15m alone is not enough.

### pair_dn — 1m AND 15m both below  (“for sells”, wait only)

```
   1m   A = CCI(30) vs its applied SMA(1) shift +2
   1m   B = CCI(100) vs its applied SMA(1) shift +2
   1m   A and B   below applied SMA(1) shift +2                 (no level)
   15m  A = CCI(30) vs its applied SMA(1) shift +2
   15m  B = CCI(100) vs its applied SMA(1) shift +2
   15m  A and B   below applied SMA(1) shift +2  and  < −50
                    WAIT LOCKED
```

1m alone is not enough. 15m alone is not enough.

### Check (do this in order)

1. 5m: finite? both vs applied SMA(1) shift +2 and +100, or both vs applied SMA(1) shift +2 and −100? → 5m_clause
2. 1m: finite? both vs applied SMA(1) shift +2 (no level)? If 1m is off, the pair is off.
3. 15m: finite? both vs applied SMA(1) shift +2 and +50, or both vs applied SMA(1) shift +2 and −50? If 15m is off, the pair is off.
4. pair_up = 1m both above their applied SMA(1) shift +2 AND 15m both above their applied SMA(1) shift +2 and +50?
5. pair_dn = 1m both below their applied SMA(1) shift +2 AND 15m both below their applied SMA(1) shift +2 and −50?
6. L9_fire = 5m_clause OR pair_up OR pair_dn?
7. Would masking wait empty `A_legal`? If yes → this lock is off, wait stays.
8. If 6 is YES and 7 is no → **WAIT is illegal**

### When it does NOT fire

If a series is missing or not finite → that chart is off.
If a CCI equals its applied SMA(1) shift +2 → that chart is off.
If one CCI fails its pair vs its applied SMA(1) shift +2 → that chart is off.
If 1m or 15m is off → that pair is off (5m can still fire).
If 5m is off → the pair can still fire.
If neither 5m_clause nor pair_up nor pair_dn fires → no lock 9.
If applying this lock would empty `A_legal` → off, wait stays.

### What the bot must do when locked

- Do not wait
- Do not treat pair_up as a buy lock
- Do not treat pair_dn as a sell lock
- This lock does not block buy, sell, or close
- This lock does not invert

---

## Not written yet (do not invent)

- Size / time-of-day locks
- More FAST / MIDDLE / SLOW copies of the same shape

If it is not in this file, it is not a lock.

---

## LOCK N — template (copy this shape)

Use this block when adding a later lock. Fill every field. Do not invent a lock that is not written here.

```
## LOCK N — <short name>

**Status:** ON / OFF
**Applies to:** FAST / MIDDLE / SLOW   +   group(s)
**Action blocked:** BUY / SELL / other
**Other actions:** say what stays open

### Plain words

<one rule, in short lines>

### Check (do this in order)

1. ...
2. ...
3. If all YES → **<action> is illegal**

### What the bot must do when locked

- ...
- ...
```
