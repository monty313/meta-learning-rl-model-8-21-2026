"""Simple high-contrast progress pictures."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update(
    {
        "figure.facecolor": "#111111",
        "axes.facecolor": "#1b1b1b",
        "axes.edgecolor": "#888888",
        "axes.labelcolor": "#f2f2f2",
        "text.color": "#f2f2f2",
        "xtick.color": "#dddddd",
        "ytick.color": "#dddddd",
        "axes.grid": True,
        "grid.color": "#333333",
        "font.size": 13,
        "axes.titlesize": 18,
        "axes.labelsize": 14,
    }
)


def _smooth(y: list[float], win: int = 15) -> np.ndarray:
    arr = np.asarray(y, dtype=np.float64)
    if len(arr) < 3:
        return arr
    w = min(win, max(1, len(arr) // 3))
    if w % 2 == 0:
        w += 1
    k = np.ones(w) / w
    return np.convolve(arr, k, mode="same")


def plot_reward(path: Path, rewards: list[float]) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(rewards, color="#6aa0ff", alpha=0.35, label="each episode")
    ax.plot(_smooth(rewards), color="#3cff8a", lw=3, label="smooth")
    ax.axhline(0, color="#888888", lw=1)
    ax.set_title("Did the bot get better?")
    ax.set_xlabel("episode")
    ax.set_ylabel("reward")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_equity(path: Path, equity: list[float], title: str) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    color = "#3cff8a" if (equity and equity[-1] >= 0) else "#ff5c5c"
    ax.plot(equity, color=color, lw=2.5)
    ax.axhline(0, color="#888888", lw=1)
    ax.set_title(title)
    ax.set_xlabel("bar")
    ax.set_ylabel("pips of P&L (approx)")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_locks(path: Path, counts: dict[str, int], total: int) -> None:
    names = list(counts)
    vals = [100.0 * counts[k] / max(total, 1) for k in names]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(names, vals, color="#ffb020")
    ax.set_title("How often each lock fired")
    ax.set_xlabel("percent of bars")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_actions(path: Path, actions: list[int]) -> None:
    labels = ["hold", "buy", "sell"]
    counts = [actions.count(i) for i in range(3)]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(labels, counts, color=["#888888", "#3cff8a", "#ff5c5c"])
    ax.set_title("What the bot chose")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_mask_rate(path: Path, buy_block: list[float], sell_block: list[float]) -> None:
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(_smooth(buy_block, 11), color="#3cff8a", lw=3, label="buy locked %")
    ax.plot(_smooth(sell_block, 11), color="#ff5c5c", lw=3, label="sell locked %")
    ax.set_ylim(0, 100)
    ax.set_title("How much of the day is locked")
    ax.set_xlabel("episode")
    ax.set_ylabel("percent")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def write_report(path: Path, images: list[Path], lines: list[str]) -> None:
    blocks = []
    for img in images:
        if img.exists():
            blocks.append(f'<img src="{img.name}" alt="{img.stem}" />')
    body = "<br/>".join(lines)
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/>
<title>RL mask progress</title>
<style>
  body {{ background:#111; color:#f2f2f2; font-family: Segoe UI, Arial, sans-serif;
         max-width: 980px; margin: 24px auto; font-size: 20px; line-height: 1.45; }}
  h1 {{ font-size: 34px; }}
  img {{ width: 100%; margin: 16px 0; border: 1px solid #333; }}
  .note {{ color:#bbb; font-size: 18px; }}
</style></head>
<body>
<h1>How the bot is learning</h1>
<p class="note">Locks are hard. Buy / sell cannot fire when the fence says no.</p>
<p>{body}</p>
{"".join(blocks)}
</body></html>
"""
    path.write_text(html, encoding="utf-8")
