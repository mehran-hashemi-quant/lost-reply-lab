"""Draws images/damage.png."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lostreply import SafeClient  # noqa: E402
from lostreply.experiment import CLIENTS, run  # noqa: E402

INK, MUTED, GRID, BAD, GOOD = "#1a1a19", "#6b6a64", "#e8e6df", "#c9c7bf", "#2a62c9"
ORDERS = 20000


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.edgecolor": GRID, "xtick.color": MUTED, "ytick.color": INK, "axes.labelcolor": MUTED})
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.9), width_ratios=[1.15, 1])
    names = list(CLIENTS)
    values = [run(k, ORDERS).too_much for k in CLIENTS.values()]
    a.barh(names, values, height=0.5, color=[BAD, BAD, GOOD])
    for i, v in enumerate(values):
        a.text(v + 40, i, f"{v:,}", va="center", weight="bold")
    a.invert_yaxis()
    a.set_xlim(0, max(values) * 1.15)
    a.set_xticks([])
    a.set_title("Orders executed too much, of 20,000", loc="left", weight="bold", fontsize=12.5, pad=12)
    waits = list(range(5, 34, 1))
    b.plot(waits, [run(SafeClient, ORDERS, settle=w).too_much for w in waits], color=GOOD, lw=2.4)
    b.axvline(26, color=MUTED, lw=1, ls=(0, (3, 3)))
    b.text(25.5, 700, "slowest possible\nexecution is listed", ha="right", va="center", color=MUTED)
    b.set_title("The safe client, if it waits less", loc="left", weight="bold", fontsize=12.5, pad=12)
    b.set_xlabel("seconds waited, counted from the send")
    b.set_ylim(0)
    b.grid(axis="y", color=GRID, lw=0.8)
    b.tick_params(axis="y", colors=MUTED)
    for ax in (a, b):
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0)
    a.spines["bottom"].set_visible(False)
    fig.tight_layout(w_pad=3)
    fig.savefig(ROOT / "images" / "damage.png", dpi=150, facecolor="white")


if __name__ == "__main__":
    main()
