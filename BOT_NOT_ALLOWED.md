# Bot is NOT allowed

This file is the fence.
If a line is here, the bot cannot do it.
No "maybe". No override. Locked.

We start with buys on the FAST chart.
More locks get added later in the same shape.

---

## How to read this

```
FAST     = entry chart     (1m, or 5m, or 15m, or 30m)
MIDDLE   = context chart
SLOW     = big-picture chart
```

Right now the lock is only on FAST.
MIDDLE and SLOW are not locks yet.

---

## Timeframe groups (same 3 layers)

| Group | FAST | MIDDLE | SLOW |
| ----- | ---- | ------ | ---- |
| A     | 1m   | 15m    | 30m  |
| B     | 5m   | 30m    | 1h   |
| C     | 15m  | 1h     | 4h   |
| D     | 30m  | 4h     | 1d   |

The lock talks about FAST, not "1m" forever.
Group A is the first live group.

---

## Indicators for this lock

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

## LOCK 1 — No buy when FAST is over both middles

**Status:** ON
**Applies to:** Group A first (FAST = 1m)
**Action blocked:** BUY
**Other actions:** not blocked by this lock (sell / hold / wait stay open unless a later lock says so)

### Plain words

On the FAST chart:
if price is above the BB20 middle
AND
price is above the BB200 middle
→ the bot must not buy.

### Check (do this in order)

1. Are we on the FAST chart for this group?
2. Is price > BB20 mid?
3. Is price > BB200 mid?
4. If 1 and 2 and 3 are YES → **BUY is illegal**

### What the bot must do when locked

- Do not place a buy
- Do not scale in
- Do not “buy the dip” if price is still over both middles
- If a buy is already open, this lock does not say to sell (that is a later rule)

---

## Not written yet (do not invent)

- FAST locks for group B, C, D
- No sell rules
- MIDDLE / SLOW locks
- Size / risk / time-of-day locks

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
