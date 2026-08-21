"""Where losing trades come from. Recurring = same pattern on many days."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

FIELDS = ["epoch", "day", "symbol", "set", "side", "session", "hour", "lots", "pnl"]


def append_closed_trades(trades: list[dict], epoch: int, day: str, path: Path) -> None:
    if not trades:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        if not exists:
            writer.writeheader()
        for trade in trades:
            writer.writerow(
                {
                    "epoch": epoch,
                    "day": day,
                    "symbol": trade.get("symbol", ""),
                    "set": trade.get("set", ""),
                    "side": trade.get("side", ""),
                    "session": trade.get("session", ""),
                    "hour": trade.get("hour", ""),
                    "lots": trade.get("lots", ""),
                    "pnl": trade.get("pnl", ""),
                }
            )


def _parse_trade(raw: dict) -> dict | None:
    try:
        return {
            "epoch": int(float(raw["epoch"])),
            "day": raw["day"],
            "symbol": raw["symbol"],
            "set": int(float(raw["set"])),
            "side": raw["side"],
            "session": raw["session"],
            "hour": int(float(raw["hour"] or 0)),
            "lots": float(raw["lots"] or 0),
            "pnl": float(raw["pnl"] or 0),
        }
    except (TypeError, ValueError, KeyError):
        return None


def read_trades(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = _parse_trade(raw)
            if row is not None:
                rows.append(row)
    return rows


class _Acc:
    def __init__(self) -> None:
        self.lost: dict = defaultdict(float)
        self.won: dict = defaultdict(float)
        self.n_loss: dict = defaultdict(int)
        self.n_win: dict = defaultdict(int)
        self.days: dict = defaultdict(set)

    def add(self, key, day: str, pnl: float) -> None:
        self.days[key].add(day)
        if pnl < 0:
            self.lost[key] += -pnl
            self.n_loss[key] += 1
        elif pnl > 0:
            self.won[key] += pnl
            self.n_win[key] += 1

    def dump(self, limit: int | None = None) -> list[dict]:
        total_lost = sum(self.lost.values()) or 1.0
        out = []
        for key in set(self.lost) | set(self.won):
            n_days = len(self.days[key])
            out.append(
                {
                    "key": str(key),
                    "lost": round(self.lost[key], 2),
                    "won": round(self.won[key], 2),
                    "net": round(self.won[key] - self.lost[key], 2),
                    "n_loss": self.n_loss[key],
                    "n_win": self.n_win[key],
                    "days": n_days,
                    "share": round(100.0 * self.lost[key] / total_lost, 1),
                    "score": round(self.lost[key] * n_days, 2),
                }
            )
        out.sort(key=lambda x: (x["score"], x["lost"]), reverse=True)
        if limit is not None:
            return out[:limit]
        return out


class _Sum:
    def __init__(self) -> None:
        self.n_trades = 0
        self.n_loss = 0
        self.n_win = 0
        self.lost_cash = 0.0
        self.won_cash = 0.0
        self.days: set[str] = set()
        self.by_symbol = _Acc()
        self.by_set = _Acc()
        self.by_session = _Acc()
        self.by_side = _Acc()
        self.clusters = _Acc()

    def add(self, row: dict) -> None:
        pnl = float(row["pnl"])
        day = row["day"]
        self.n_trades += 1
        self.days.add(day)
        if pnl < 0:
            self.n_loss += 1
            self.lost_cash += -pnl
        elif pnl > 0:
            self.n_win += 1
            self.won_cash += pnl
        self.by_symbol.add(row["symbol"], day, pnl)
        self.by_set.add(f"set{row['set']}", day, pnl)
        self.by_session.add(row["session"], day, pnl)
        self.by_side.add(row["side"], day, pnl)
        self.clusters.add(f"{row['symbol']}  set{row['set']}  {row['side']}  {row['session']}", day, pnl)

    def dump(self) -> dict:
        return {
            "n_trades": self.n_trades,
            "n_loss": self.n_loss,
            "n_win": self.n_win,
            "lost_cash": round(self.lost_cash, 2),
            "won_cash": round(self.won_cash, 2),
            "n_days": len(self.days),
            "by_symbol": self.by_symbol.dump(),
            "by_set": self.by_set.dump(),
            "by_session": self.by_session.dump(),
            "by_side": self.by_side.dump(),
            "clusters": self.clusters.dump(12),
        }


def _bucket(rows: list[dict], key_fn) -> list[dict]:
    acc = _Acc()
    for row in rows:
        acc.add(key_fn(row), row["day"], row["pnl"])
    return acc.dump()


def summarize(rows: list[dict]) -> dict:
    acc = _Sum()
    for row in rows:
        acc.add(row)
    return acc.dump()


def write_loss_snapshot(trades_path: Path, json_path: Path, png_path: Path | None = None) -> dict:
    all_sum = _Sum()
    epoch_sum = _Sum()
    latest = 0
    if trades_path.exists():
        with trades_path.open("r", encoding="utf-8", newline="") as handle:
            for raw in csv.DictReader(handle):
                row = _parse_trade(raw)
                if row is None:
                    continue
                all_sum.add(row)
                ep = row["epoch"]
                if ep > latest:
                    latest = ep
                    epoch_sum = _Sum()
                if ep == latest:
                    epoch_sum.add(row)
    snap = {
        "all": all_sum.dump(),
        "this_epoch": epoch_sum.dump(),
        "epoch": latest,
    }
    json_path.write_text(json.dumps(snap), encoding="utf-8")
    if png_path is not None:
        plot_losses(png_path, snap["all"])
    return snap


def plot_losses(path: Path, summary: dict) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    panels = (
        (axes[0, 0], summary.get("by_symbol") or [], "Lost $ by symbol"),
        (axes[0, 1], summary.get("by_set") or [], "Lost $ by set"),
        (axes[1, 0], summary.get("by_session") or [], "Lost $ by session"),
        (axes[1, 1], summary.get("clusters") or [], "Recurring clusters (lost $ x days)"),
    )
    for ax, items, title in panels:
        items = items[:8]
        ax.set_title(title)
        if not items:
            ax.set_visible(False)
            continue
        labels = [x["key"] for x in items][::-1]
        values = [x["lost"] if "cluster" not in title.lower() else x["score"] for x in items][::-1]
        ax.barh(labels, values, color="#ff5c5c")
        ax.set_xlabel("dollars" if "cluster" not in title.lower() else "lost $ x days seen")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
