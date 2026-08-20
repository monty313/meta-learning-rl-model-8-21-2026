# meta-learn RL model MASK 8/20/26

Teach an RL trading bot to generalize across timeframe groups with domain randomization.

## Timeframe groups

| Group | FAST | MIDDLE | SLOW |
| ----- | ---- | ------ | ---- |
| A     | 1m   | 15m    | 30m  |
| B     | 5m   | 30m    | 1h   |
| C     | 15m  | 1h     | 4h   |
| D     | 30m  | 4h     | 1d   |

Group A is first.

## First lock

On the FAST chart only: no buys if price is over both Bollinger middles (BB 20 and BB 200, deviation 1).

The full fence is in `BOT_NOT_ALLOWED.md`. If a rule is not in that file, it is not a lock.
