"""Carry and cash: what the 90-day hedge simulation leaves out (plan items 2.5 and 2.6).

1. Financing the stock. The firm pays for the physical on day t and only gets the money back
   when it sells on T, so it carries the position value at CDI:
        financing_pct = (1 + cdi_t) ** business_days - 1         (cost, % of position)
2. Forward points on the dollar leg. Selling USD forward at t locks
        F = PTAX_t * (1 + i_brl) / (1 + i_usd)
   instead of the spot PTAX used in the hedge simulation. With Brazilian rates far above US
   rates, F > spot: the short dollar earns the interest differential on its notional:
        fwd_points_pct = USD notional * PTAX_t * ((1 + i_brl) / (1 + i_usd) - 1) / position value
   This is cash and carry: the hedged firm pays CDI on the stock but earns most of it back on
   the short dollar. The unhedged firm only pays.
   Both rates are the ones known on day t (the firm locks 90-day funding and the forward that
   day), so carry is known in advance and barely changes the variance; it moves the average.
3. Margin calls. Futures are settled daily. A short hedge loses cash every day prices rise,
   while the physical gain only turns into cash when the stock is sold on T. For each window:
        ICE/CBOT leg: -n * contract size * daily change (USD) * PTAX of that day
        dollar leg (as a B3 dollar future, also settled daily): -USD notional * daily PTAX change
   The largest cumulative outflow before T is the cash the treasury must have on hand.
   Initial margin is left out (exchanges only publish today's levels, not their history).

Rates: CDI = Banco Central SGS series 12 (daily rate, % per business day). USD rate = 13-week
US Treasury bill yield (Yahoo ^IRX). SOFR only starts in April 2018 and its official source
(NY Fed) is not reachable from this pipeline; the 3-month bill covers the whole sample and
matches the 90-day horizon. The SOFR - T-bill spread is a few basis points.

Run: python -m src.carry  (needs outputs/<c>_hedge_windows.csv and basis_<c>_daily.csv)
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import requests

from .config import COMMODITIES
from .fetch import HEADERS, RAW, ROOT, _yahoo_chart
from .hedge import prepare_panel
from .i18n import LANGS, SUFFIX, TITLES, picker

OUT = ROOT / "outputs"
CDI_SERIES = 12
USD_RATE_TICKER = "^IRX"
EVENTS = {"2021 frost": ("2021-06-01", "2021-12-31"), "2024-25 rally": ("2024-01-01", "2025-06-30")}


def fetch_cdi(refresh: bool = False) -> pd.Series:
    """CDI, % per business day (SGS 12). Cached in data/raw/cdi.csv."""
    path = RAW / "cdi.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    frames = []
    for y in range(2014, date.today().year + 1):
        r = requests.get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{CDI_SERIES}/dados",
                         params={"formato": "json", "dataInicial": f"01/01/{y}", "dataFinal": f"31/12/{y}"},
                         headers=HEADERS, timeout=30)
        r.raise_for_status()
        frames.append(pd.DataFrame(r.json()))
    df = pd.concat(frames, ignore_index=True)
    s = pd.Series(df["valor"].astype(float).values, index=pd.to_datetime(df["data"], format="%d/%m/%Y"),
                  name="cdi_pct_day")
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.index.name = "date"
    RAW.mkdir(parents=True, exist_ok=True)
    s.to_csv(path)
    return s


def fetch_usd_rate(refresh: bool = False) -> pd.Series:
    """13-week T-bill yield, % per year (Yahoo ^IRX). Cached in data/raw/usd_3m.csv."""
    path = RAW / "usd_3m.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    s = _yahoo_chart(USD_RATE_TICKER, "2014-06-01")["close"].rename("usd_3m_pct")
    RAW.mkdir(parents=True, exist_ok=True)
    s.to_csv(path)
    return s


def _on(s: pd.Series, dates) -> np.ndarray:
    """Value of s on each date, last available before or on it."""
    return s.reindex(s.index.union(pd.DatetimeIndex(dates))).ffill().reindex(pd.DatetimeIndex(dates)).values


def carry(res: pd.DataFrame, panel: pd.DataFrame, cdi: pd.Series, usd: pd.Series) -> pd.DataFrame:
    """Per window: financing cost, forward points, and results net of carry (all % of position)."""
    t, T = res.index, pd.DatetimeIndex(res["end_date"])
    bd = np.busday_count(t.values.astype("datetime64[D]"), T.values.astype("datetime64[D]"))
    cdi_t = _on(cdi, t) / 100
    usd_t = _on(usd, t) / 100
    i_brl = (1 + cdi_t) ** bd - 1
    i_usd = usd_t * (T - t).days.values / 360          # money-market convention
    n, n_full, sacas = res.attrs["contracts"], res.attrs["contracts_exact"], res.attrs["sacas"]
    fut_brl_t = panel["fut_brl"].reindex(t).values      # real futures price at t, BRL/saca
    usd_notional_brl = n / n_full * sacas * fut_brl_t   # USD notional of n contracts, at PTAX_t
    fwd = usd_notional_brl * ((1 + i_brl) / (1 + i_usd) - 1) / res["notional_brl"].values
    out = pd.DataFrame({"i_brl": i_brl, "i_usd": i_usd, "financing_pct": -i_brl, "fwd_points_pct": fwd,
                        "usd_notional_vs_position": usd_notional_brl / res["notional_brl"].values}, index=t)
    out["unhedged_net_pct"] = res["unhedged_pct"].values - i_brl
    out["hedge_futures_net_pct"] = res["hedge_futures_pct"].values - i_brl
    out["hedge_fut_fx_net_pct"] = res["hedge_fut_fx_pct"].values - i_brl + fwd
    return out


def margin_path(res: pd.DataFrame, panel: pd.DataFrame, commodity: str) -> pd.DataFrame:
    """Largest cumulative cash outflow from daily settlement before the stock is sold, per window.
    Positive numbers = cash the firm had to put up."""
    size = COMMODITIES[commodity]["contract_size"]
    n = res.attrs["contracts"]
    p = panel
    dF = p["fut_adj"].diff().fillna(0).values                    # US cents, roll gaps removed
    ptax = p["ptax"].values
    G = np.cumsum(dF * ptax)                                      # running sum of daily USD moves at that day's PTAX
    pos = {d: i for i, d in enumerate(p.index)}
    rows = []
    for t, T, f0 in zip(res.index, res["end_date"], p["fut_cents"].reindex(res.index).values):
        i, j = pos[t], pos[pd.Timestamp(T)]
        fut_cash = -n * size / 100 * (G[i:j + 1] - G[i])           # BRL, short futures
        usd_notional = n * size * f0 / 100
        fx_cash = -usd_notional * (ptax[i:j + 1] - ptax[i])         # BRL, short dollar future
        both = fut_cash + fx_cash
        rows.append((t, -min(fut_cash.min(), 0), -min(both.min(), 0),
                     int(np.argmin(both)) if both.min() < 0 else 0))
    out = pd.DataFrame(rows, columns=["date", "max_draw_futures_brl", "max_draw_fut_fx_brl", "day_of_max_draw"])
    out = out.set_index("date")
    out["max_draw_futures_pct"] = out["max_draw_futures_brl"] / res["notional_brl"].values
    out["max_draw_fut_fx_pct"] = out["max_draw_fut_fx_brl"] / res["notional_brl"].values
    return out


def summarize(res: pd.DataFrame, c: pd.DataFrame, m: pd.DataFrame) -> dict:
    from .hedge import PERIODS, variance_reduction
    def vr_net(df):
        return 1 - df["hedge_fut_fx_net_pct"].var() / df["unhedged_net_pct"].var()
    out = {
        "financing_mean_pct": c["financing_pct"].mean(),
        "financing_cost_mean_pct": -c["financing_pct"].mean(),
        "fwd_points_mean_pct": c["fwd_points_pct"].mean(),
        "cdi_annual_mean": ((1 + c["i_brl"]) ** (365 / 90) - 1).mean(),
        "usd_notional_vs_position": c["usd_notional_vs_position"].mean(),
        "mean_unhedged_pct": res["unhedged_pct"].mean(),
        "mean_hedged_pct": res["hedge_fut_fx_pct"].mean(),
        "mean_unhedged_net_pct": c["unhedged_net_pct"].mean(),
        "mean_hedged_net_pct": c["hedge_fut_fx_net_pct"].mean(),
        "vr_fut_fx": variance_reduction(res, "hedge_fut_fx"),
        "vr_fut_fx_net": vr_net(c),
        "margin_median_pct": m["max_draw_fut_fx_pct"].median(),
        "margin_p95_pct": m["max_draw_fut_fx_pct"].quantile(0.95),
        "margin_max_pct": m["max_draw_fut_fx_pct"].max(),
        "margin_max_brl": m["max_draw_fut_fx_brl"].max(),
        "margin_max_date": str(m["max_draw_fut_fx_pct"].idxmax().date()),
        "margin_futures_only_p95_pct": m["max_draw_futures_pct"].quantile(0.95),
        "margin_share_windows_any_call": float((m["max_draw_fut_fx_brl"] > 0).mean()),
    }
    for name, (lo, hi) in PERIODS.items():
        sel = (c.index >= (lo or "1900")) & (c.index < (hi or "2100"))
        out[f"mean_unhedged_net_pct_{name}"] = c.loc[sel, "unhedged_net_pct"].mean()
        out[f"mean_hedged_net_pct_{name}"] = c.loc[sel, "hedge_fut_fx_net_pct"].mean()
        out[f"financing_mean_pct_{name}"] = c.loc[sel, "financing_pct"].mean()
        out[f"fwd_points_mean_pct_{name}"] = c.loc[sel, "fwd_points_pct"].mean()
    for name, (lo, hi) in EVENTS.items():
        sel = m.loc[lo:hi]
        out[f"margin_max_pct_{name}"] = sel["max_draw_fut_fx_pct"].max()
        out[f"margin_max_brl_{name}"] = sel["max_draw_fut_fx_brl"].max()
    return out


def by_year(c: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    g = pd.concat([c, m], axis=1).groupby(c.index.year)
    return pd.DataFrame({"financing_pct": g["financing_pct"].mean(), "fwd_points_pct": g["fwd_points_pct"].mean(),
                         "margin_median_pct": g["max_draw_fut_fx_pct"].median(),
                         "margin_max_pct": g["max_draw_fut_fx_pct"].max(),
                         "margin_max_brl": g["max_draw_fut_fx_brl"].max()})


EVENTS_PT = {"2021 frost": "geada de 2021", "2024-25 rally": "alta de 2024-25"}


def plot(commodity: str, res: pd.DataFrame, m: pd.DataFrame):
    for lang in LANGS:
        _plot(commodity, res, m, lang)


def _plot(commodity: str, res: pd.DataFrame, m: pd.DataFrame, lang: str):
    L = picker(lang)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    try:
        from .plots import C_CMD as C_UN, C_FX as C_HG
    except ImportError:
        C_UN, C_HG = "#257de0", "#d62728"
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.fill_between(m.index, 0, m["max_draw_fut_fx_pct"], color=C_HG, alpha=0.35, lw=0,
                    label=L("Largest cash outflow before the stock is sold (margin calls)",
                            "Maior saída de caixa antes da venda do estoque (chamadas de margem)"))
    ax.plot(res.index, res["unhedged_pct"].clip(lower=0), color=C_UN, lw=0.8,
            label=L("Gain on the physical, received only at sale", "Ganho no físico, recebido só na venda"))
    for name, (lo, hi) in EVENTS.items():
        ax.axvspan(pd.Timestamp(lo), pd.Timestamp(hi), color="grey", alpha=0.08)
        ax.text(pd.Timestamp(lo), ax.get_ylim()[1] * 0.95 if ax.get_ylim()[1] else 0, L(name, EVENTS_PT[name]), fontsize=8, color="grey",
                va="top")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylabel(L("% of position value", "% do valor da posição"))
    n = res.attrs["contracts"]
    ax.set_title(TITLES[lang][commodity] + L(
        f": cash needed for margin calls on the hedge ({n} contracts + dollar), by start date",
        f": caixa para chamadas de margem do hedge ({n} contratos + dólar), por data de início"))
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    ax.set_ylim(bottom=0)
    fig.tight_layout()
    p = OUT / f"{commodity}_margin{SUFFIX[lang]}.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def run(commodity: str, res: pd.DataFrame | None = None, panel: pd.DataFrame | None = None,
        save: bool = True, refresh: bool = False) -> dict:
    from .hedge import load_panel, simulate
    if panel is None:
        panel = load_panel(commodity)
    panel = prepare_panel(panel, commodity) if "fut_brl" not in panel else panel
    if res is None:
        res = simulate(panel, commodity)
    cdi, usd = fetch_cdi(refresh), fetch_usd_rate(refresh)
    c = carry(res, panel, cdi, usd)
    m = margin_path(res, panel, commodity)
    summ = summarize(res, c, m)
    yearly = by_year(c, m)
    if save:
        OUT.mkdir(exist_ok=True)
        pd.Series(summ, name=commodity).to_csv(OUT / f"{commodity}_carry_summary.csv")
        yearly.to_csv(OUT / f"{commodity}_carry_by_year.csv")
        plot(commodity, res, m)
    return {"summary": summ, "by_year": yearly, "carry": c, "margin": m}


if __name__ == "__main__":
    import sys
    refresh = "--refresh" in sys.argv
    pd.set_option("display.float_format", "{:,.4f}".format)
    for com in COMMODITIES:
        out = run(com, refresh=refresh)
        print(com)
        print(pd.Series(out["summary"]))
        print(out["by_year"])
