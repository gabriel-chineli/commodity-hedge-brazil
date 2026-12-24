"""Static charts for part 1. Palette: validated default categorical slots."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd

from .i18n import LANGS, SUFFIX, TITLES as TITLES_BY_LANG, num, number_axis, picker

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

TITLES = TITLES_BY_LANG["en"]


def plot_brl_prices(frames: dict[str, pd.DataFrame], stem: str = "01_price_brl_per_bag") -> list[Path]:
    return [_brl_prices(frames, OUT / f"{stem}{SUFFIX[lang]}.png", lang) for lang in LANGS]


def _brl_prices(frames: dict[str, pd.DataFrame], path: Path, lang: str) -> Path:
    L, names = picker(lang), TITLES_BY_LANG[lang]
    fig, axes = plt.subplots(len(frames), 1, figsize=(10, 3.4 * len(frames)), sharex=True)
    for ax, (c, df) in zip(axes, frames.items()):
        fx0 = num(df["usdbrl"].iloc[0], ".2f", lang)
        ax.plot(df.index, df["brl_bag"], color=C_CMD, lw=2, label=L("Actual BRL price", "Preço efetivo em reais"))
        ax.plot(df.index, df["brl_bag_fx_fixed"], color=C_FX, lw=2,
                label=L(f"If USD/BRL had stayed at {fx0}", f"Se o dólar tivesse ficado em R$ {fx0}"))
        ax.set_title(names.get(c, c) + L(": futures price in BRL per 60 kg bag",
                                         ": preço do futuro em reais por saca de 60 kg"), loc="left", fontsize=11)
        number_axis(ax.yaxis, ",.0f", lang, prefix="R$ ")
        last = df.iloc[-1]
        for col in ("brl_bag", "brl_bag_fx_fixed"):
            ax.annotate("R$ " + num(last[col], ",.0f", lang), (df.index[-1], last[col]),
                        xytext=(4, 0), textcoords="offset points", va="center", color=C_TEXT, fontsize=9)
        ax.legend(frameon=False, loc="upper left", labelcolor=C_TEXT)
    fig.text(0.0, -0.01, L("Source: ICE/CBOT continuous front month via Yahoo Finance, PTAX via BCB SGS 1. "
                           "Gap between lines = FX effect.",
                           "Fonte: primeiro vencimento contínuo da ICE/CBOT via Yahoo Finance, PTAX via SGS 1 do Banco "
                           "Central. Distância entre as linhas = efeito do câmbio."), color=C_TEXT2, fontsize=8)
    fig.tight_layout()
    OUT.mkdir(exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_annual_decomposition(decs: dict[str, pd.DataFrame], stem: str = "02_decomposition_annual") -> list[Path]:
    return [_annual_decomposition(decs, OUT / f"{stem}{SUFFIX[lang]}.png", lang) for lang in LANGS]


def _annual_decomposition(decs: dict[str, pd.DataFrame], path: Path, lang: str) -> Path:
    L, names = picker(lang), TITLES_BY_LANG[lang]
    fig, axes = plt.subplots(len(decs), 1, figsize=(10, 3.4 * len(decs)), sharex=True)
    for ax, (c, d) in zip(axes, decs.items()):
        x = d.index.astype(int)
        cmd, fx = d["commodity"] * 100, d["fx"] * 100
        w = 0.36
        ax.bar(x - w / 2 - 0.02, cmd, width=w, color=C_CMD, label=L("Commodity (USD price)", "Commodity (preço em dólar)"))
        ax.bar(x + w / 2 + 0.02, fx, width=w, color=C_FX, label=L("FX (USD/BRL)", "Câmbio (dólar)"))
        ax.scatter(x, d["total"] * 100, s=46, color=C_TEXT, zorder=3,
                   edgecolor="white", linewidth=2, label=L("Total change in BRL", "Variação total em reais"))
        ax.axhline(0, color=C_TEXT2, lw=0.8)
        ax.set_title(names.get(c, c) + L(": yearly change in BRL price, split by source (log %)",
                                         ": variação anual do preço em reais, por origem (log %)"),
                     loc="left", fontsize=11)
        ax.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:+.0f}%"))
        ax.set_xticks(x)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, loc="upper left", ncol=3, labelcolor=C_TEXT,
               bbox_to_anchor=(0.0, 1.04))
    last = int(list(decs.values())[0].index.max())
    fig.text(0.0, -0.01, L(f"Log changes, so commodity + FX = total exactly. {last} is year to date.",
                           f"Variações em log, então commodity + câmbio = total exato. {last} vai até a última data disponível."),
             color=C_TEXT2, fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path
