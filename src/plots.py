"""Static charts for part 1. Palette: validated default categorical slots."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

C_CMD = "#257de0"   # slot 1 blue: commodity
C_FX = "#d62728"    # red: FX
C_TEXT = "#191919"
C_TEXT2 = "#666666"
C_GRID = "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": C_GRID, "axes.labelcolor": C_TEXT2,
    "xtick.color": C_TEXT2, "ytick.color": C_TEXT2, "axes.titlecolor": C_TEXT,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": C_GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.dpi": 110, "savefig.dpi": 160, "savefig.bbox": "tight",
})

TITLES = {"coffee": "Arabica coffee", "soy": "Soybeans"}


def plot_brl_prices(frames: dict[str, pd.DataFrame], fname: str = "01_price_brl_per_bag.png"):
    fig, axes = plt.subplots(len(frames), 1, figsize=(10, 3.4 * len(frames)), sharex=True)
    for ax, (c, df) in zip(axes, frames.items()):
        ax.plot(df.index, df["brl_bag"], color=C_CMD, lw=2, label="Actual BRL price")
        ax.plot(df.index, df["brl_bag_fx_fixed"], color=C_FX, lw=2,
                label=f"If USD/BRL had stayed at {df['usdbrl'].iloc[0]:.2f}")
        ax.set_title(f"{TITLES.get(c, c)}: futures price in BRL per 60 kg bag", loc="left", fontsize=11)
        ax.yaxis.set_major_formatter(mtick.StrMethodFormatter("R$ {x:,.0f}"))
        last = df.iloc[-1]
        ax.annotate(f"R$ {last['brl_bag']:,.0f}", (df.index[-1], last["brl_bag"]),
                    xytext=(4, 0), textcoords="offset points", va="center", color=C_TEXT, fontsize=9)
        ax.annotate(f"R$ {last['brl_bag_fx_fixed']:,.0f}", (df.index[-1], last["brl_bag_fx_fixed"]),
                    xytext=(4, 0), textcoords="offset points", va="center", color=C_TEXT, fontsize=9)
        ax.legend(frameon=False, loc="upper left", labelcolor=C_TEXT)
    fig.text(0.0, -0.01, "Source: ICE/CBOT continuous front month via Yahoo Finance, PTAX via BCB SGS 1. "
             "Gap between lines = FX effect.", color=C_TEXT2, fontsize=8)
    fig.tight_layout()
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / fname)
    plt.close(fig)
    return OUT / fname


def plot_annual_decomposition(decs: dict[str, pd.DataFrame], fname: str = "02_decomposition_annual.png"):
    fig, axes = plt.subplots(len(decs), 1, figsize=(10, 3.4 * len(decs)), sharex=True)
    for ax, (c, d) in zip(axes, decs.items()):
        x = d.index.astype(int)
        cmd, fx = d["commodity"] * 100, d["fx"] * 100
        w = 0.36
        ax.bar(x - w / 2 - 0.02, cmd, width=w, color=C_CMD, label="Commodity (USD price)")
        ax.bar(x + w / 2 + 0.02, fx, width=w, color=C_FX, label="FX (USD/BRL)")
        ax.scatter(x, d["total"] * 100, s=46, color=C_TEXT, zorder=3,
                   edgecolor="white", linewidth=2, label="Total change in BRL")
        ax.axhline(0, color=C_TEXT2, lw=0.8)
        ax.set_title(f"{TITLES.get(c, c)}: yearly change in BRL price, split by source (log %)",
                     loc="left", fontsize=11)
        ax.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:+.0f}%"))
        ax.set_xticks(x)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, loc="upper left", ncol=3, labelcolor=C_TEXT,
               bbox_to_anchor=(0.0, 1.04))
    last = int(list(decs.values())[0].index.max())
    fig.text(0.0, -0.01, f"Log changes, so commodity + FX = total exactly. {last} is year to date.",
             color=C_TEXT2, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / fname)
    plt.close(fig)
    return OUT / fname
