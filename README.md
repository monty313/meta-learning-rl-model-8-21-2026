# meta-learn RL model MASK 8/20/26

Teach an RL trading bot to generalize across timeframe groups with domain randomization.

## Timeframe groups

| Group | FAST | MIDDLE | SLOW |
| ----- | ---- | ------ | ---- |
| A     | 1m   | 15m    | 30m  |
| B     | 5m   | 30m    | 1h   |
| C     | 15m  | 1h     | 4h   |
| D     | 30m  | 4h     | 1d   |

The full fence is in `BOT_NOT_ALLOWED.md`. If a rule is not in that file, it is not a lock.

## Quick train (see how it learns)

Price files go in `data/` (already downloaded from Drive).

```
python download_data.py
python run_quick.py
```

Pictures open here: `runs/quick/report.html`

Goal run (3% / day, risk -2.5%, many symbols, resume anytime):

```
python run_goal.py
python run_goal.py --resume
```

Live page (intra-day + reward sliders): http://127.0.0.1:8766/live.html

```
python serve_goal.py
python run_goal.py --resume
```
