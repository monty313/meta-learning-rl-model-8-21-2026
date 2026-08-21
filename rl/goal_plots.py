"""End-of-day pictures for the 3% / -2.5% goal run."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from rl.plots import _smooth
from rl.config import DAILY_GOAL_PCT, DAILY_RISK_PCT


def plot_eod_pct(path: Path, pcts: list[float]) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(pcts, color="#6aa0ff", lw=1.6)
    ax.axhline(100.0 * DAILY_GOAL_PCT, color="#3cff8a", lw=2, label="goal +3%")
    ax.axhline(-100.0 * DAILY_RISK_PCT, color="#ff5c5c", lw=2, label="risk -2.5%")
    ax.axhline(0, color="#888888", lw=1)
    ax.set_title("End of day  (% of starting pot)")
    ax.set_xlabel("trading day")
    ax.set_ylabel("day P&L %")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_goal_hit(
    path: Path,
    hits: list[int],
    breaches: list[int],
    trade_wrs: list[float] | None = None,
) -> None:
    h = _smooth([100.0 * x for x in hits], 21)
    b = _smooth([100.0 * x for x in breaches], 21)
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(h, color="#3cff8a", lw=3, label="won days (target, no breach)")
    ax.plot(b, color="#ff5c5c", lw=3, label="hit the risk wall")
    if trade_wrs:
        ax.plot(_smooth(trade_wrs, 21), color="#ffb020", lw=3, label="won trades")
    ax.set_ylim(0, 100)
    ax.set_title("Won trades and won days")
    ax.set_xlabel("trading day")
    ax.set_ylabel("percent (smooth)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_streak(path: Path, streaks: list[int]) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(streaks, color="#ffb020", lw=2.4)
    ax.set_title("Days in a row that hit the goal")
    ax.set_xlabel("trading day")
    ax.set_ylabel("streak")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_equity(path: Path, equity: list[float], initial: float) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(equity, color="#3cff8a" if equity and equity[-1] >= initial else "#ff5c5c", lw=2.4)
    ax.axhline(initial, color="#888888", lw=1)
    ax.set_title("Account after each day")
    ax.set_xlabel("trading day")
    ax.set_ylabel("dollars")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_reward(path: Path, rewards: list[float]) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(rewards, color="#6aa0ff", alpha=0.35)
    ax.plot(_smooth(rewards, 21), color="#3cff8a", lw=3)
    ax.axhline(0, color="#888888", lw=1)
    ax.set_title("Day reward  (mostly % of the 3% goal)")
    ax.set_xlabel("trading day")
    ax.set_ylabel("reward")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def write_goal_report(path: Path, lines: list[str], images: list[Path]) -> None:
    """Always write the live 30-second dashboard. Numbers come from eod.csv."""
    _ = lines, images
    template = Path(__file__).resolve().parent / "live_report.html"
    path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
