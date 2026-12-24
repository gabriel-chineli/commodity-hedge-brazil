"""Volume, liquidity and positioning: can the market absorb the hedge, and who is on the other side?

Sources (free, official where possible):
  * CFTC Commitments of Traders, disaggregated, futures only (publicreporting.cftc.gov, dataset
    72hh-3qpy). Weekly positions as of Tuesday, published Friday. Coffee C = 083731, soybeans = 005602.
  * Front-month daily volume from Yahoo's continuous series (single contract, so it UNDERSTATES total
    exchange volume across all months). Days flagged illiquid by rolls.py are left out.

Outputs (outputs/):
  volume_liquidity.csv            hedge size vs volume and open interest, both commodities
  volume_<c>_positioning.csv      weekly COT + net positions as % of open interest
  volume_<c>_signal.csv           managed-money positioning vs next 13-week futures return
  volume_<c>.png                  volume/open interest and who holds the positions

Run: python -m src.volume [--refresh]
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import requests

from .config import COMMODITIES, START_DATE
from .fetch import HEADERS, RAW, fetch_futures_v2
from .i18n import LANGS, SUFFIX, TITLES, num, number_axis, picker
from .pricing import contracts_for

ROOT = RAW.parents[1]
OUT = ROOT / "outputs"
COT_URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
COT_COLS = {
    "report_date_as_yyyy_mm_dd": "date",
    "open_interest_all": "oi",
    "prod_merc_positions_long": "pm_long", "prod_merc_positions_short": "pm_short",
    "swap_positions_long_all": "swap_long", "swap__positions_short_all": "swap_short",
    "m_money_positions_long_all": "mm_long", "m_money_positions_short_all": "mm_short",
    "other_rept_positions_long": "oth_long", "other_rept_positions_short": "oth_short",
    "nonrept_positions_long_all": "nr_long", "nonrept_positions_short_all": "nr_short",
}


def fetch_cot(commodity: str, refresh: bool = False) -> pd.DataFrame:
    """Weekly disaggregated COT (futures only), cached in data/raw/cot_<c>.csv."""
    path = RAW / f"cot_{commodity}.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    code = COMMODITIES[commodity]["cftc_code"]
    r = requests.get(COT_URL, headers=HEADERS, timeout=60, params={
        "$select": ",".join(COT_COLS),
        "$where": f"cftc_contract_market_code='{code}' AND report_date_as_yyyy_mm_dd>='2014-01-01'",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 10000})
    r.raise_for_status()
    df = pd.DataFrame(r.json()).rename(columns=COT_COLS)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").astype(float).sort_index()
    RAW.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df


def positioning(cot: pd.DataFrame) -> pd.DataFrame:
    """Net positions (long - short) per group, in contracts and as % of open interest."""
    out = cot.copy()
    for g in ("pm", "swap", "mm", "oth", "nr"):
        out[f"{g}_net"] = out[f"{g}_long"] - out[f"{g}_short"]
        out[f"{g}_net_pct_oi"] = out[f"{g}_net"] / out["oi"] * 100
    return out


def liquidity(commodity: str, fut: pd.DataFrame, cot: pd.DataFrame, sacas: float | None = None,
              lookback_days: int = 365) -> dict:
    """Hedge size vs the market, over the last `lookback_days`."""
    sacas = sacas or COMMODITIES[commodity].get("sacas", 10_000)
    since = fut.index[-1] - pd.Timedelta(days=lookback_days)
    liquid = fut.loc[since:].query("~illiquid")["volume"]
    n_exact = contracts_for(sacas, commodity)
    n = max(1, round(n_exact))
    adv = liquid.median()
    oi = cot["oi"].loc[since:].median()
    sacas_per_contract = sacas / n_exact
    return {
        "commodity": commodity,
        "sacas": sacas,
        "hedge_contracts": n,
        "front_month_median_daily_volume": adv,
        "hedge_pct_of_daily_volume": n / adv * 100,
        "open_interest_median": oi,
        "hedge_pct_of_open_interest": n / oi * 100,
        "sacas_per_contract": sacas_per_contract,
        "sacas_at_10pct_of_daily_volume": 0.10 * adv * sacas_per_contract,
        "days_to_hedge_at_10pct_volume": n / (0.10 * adv),
        "illiquid_share_of_days_since_2015": float(fut.loc[START_DATE:, "illiquid"].mean() * 100),
        "window": f"{liquid.index[0].date()} to {liquid.index[-1].date()}",
    }


def mm_signal(pos: pd.DataFrame, fut: pd.DataFrame, weeks: int = 13) -> pd.DataFrame:
    """Does managed-money positioning predict the next ~90 days of futures returns?

    Positions are as of Tuesday and public on Friday, so the return starts on the first trading
    day >= Tuesday + 3 days. Futures = ratio roll-adjusted (no roll gaps). Buckets = quintiles of
    managed-money net % of open interest. Windows overlap: ~n/13 independent observations.
    """
    px = fut["close_adj_ratio"]
    rows = []
    for d, row in pos.loc[START_DATE:].iterrows():
        t0 = px.index.searchsorted(d + pd.Timedelta(days=3))
        t1 = px.index.searchsorted(d + pd.Timedelta(days=3 + 7 * weeks))
        if t1 >= len(px):
            break
        rows.append({"date": d, "mm_net_pct_oi": row["mm_net_pct_oi"],
                     "fwd_ret": px.iloc[t1] / px.iloc[t0] - 1})
    df = pd.DataFrame(rows).set_index("date")
    df["quintile"] = pd.qcut(df["mm_net_pct_oi"], 5, labels=["Q1 most short", "Q2", "Q3", "Q4", "Q5 most long"])
    return df


def signal_summary(sig: pd.DataFrame) -> pd.DataFrame:
    g = sig.groupby("quintile", observed=True)
    out = pd.DataFrame({"mm_net_pct_oi_range": g["mm_net_pct_oi"].agg(lambda s: f"{s.min():.0f} to {s.max():.0f}"),
                        "mean_fwd_13w_ret_pct": g["fwd_ret"].mean() * 100,
                        "hit_rate_up_pct": g["fwd_ret"].apply(lambda s: (s > 0).mean() * 100),
                        "weeks": g.size()})
    out.attrs["corr"] = sig["mm_net_pct_oi"].corr(sig["fwd_ret"])
    out.attrs["independent_obs"] = len(sig) / 13
    return out


def contemporaneous_corr(pos: pd.DataFrame, fut: pd.DataFrame) -> float:
    """Weekly change in managed-money net (% OI) vs same-week futures return (Tue to Tue)."""
    px = fut["close_adj_ratio"].reindex(pos.index, method="ffill")
    return pos["mm_net_pct_oi"].diff().corr(np.log(px).diff())


def plot(commodity: str, fut: pd.DataFrame, pos: pd.DataFrame, liq: dict):
    for lang in LANGS:
        _plot(commodity, fut, pos, liq, lang)


def _plot(commodity: str, fut: pd.DataFrame, pos: pd.DataFrame, liq: dict, lang: str):
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mtick
    from .plots import C_CMD, C_FX, C_TEXT2

    L, name = picker(lang), TITLES[lang][commodity]

    C_GREY = "#8c8c8c"
    fut = fut.loc[START_DATE:]
    pos = pos.loc[START_DATE:]
    fig, ax = plt.subplots(2, 1, figsize=(10, 7.4), sharex=True)
    vol = fut.loc[~fut["illiquid"], "volume"].rolling(20, min_periods=10).median()
    ax[0].plot(vol.index, vol / 1e3, color=C_CMD, lw=1.4, label=L("Front-month daily volume (20-day median)", "Volume diário do primeiro vencimento (mediana de 20 dias)"))
    ax[0].plot(pos.index, pos["oi"] / 1e3, color=C_GREY, lw=1.4, label=L("Open interest, all months (CFTC)", "Contratos em aberto, todos os vencimentos (CFTC)"))
    ax[0].set_ylabel(L("Contracts, thousands", "Contratos, milhares"))
    number_axis(ax[0].yaxis, ",.0f", lang)
    sacas, n = num(liq["sacas"], ",.0f", lang), liq["hedge_contracts"]
    share = num(liq["hedge_pct_of_daily_volume"], ".2g", lang)
    ax[0].set_title(name + L(
        f": market size. A {sacas}-saca hedge = {n} contracts = {share}% of a normal day's front-month volume",
        f": tamanho do mercado. Hedge de {sacas} sacas = {n} contratos = {share}% do volume de um dia normal"),
        loc="left", fontsize=11)
    ax[0].legend(frameon=False, loc="upper right")
    ax[0].set_ylim(0, max(pos["oi"].max(), 1) / 1e3 * 1.25)

    ax[1].plot(pos.index, pos["mm_net_pct_oi"], color=C_FX, lw=1.4, label=L("Managed money (funds)", "Fundos (managed money)"))
    ax[1].plot(pos.index, pos["pm_net_pct_oi"], color=C_CMD, lw=1.4, label=L("Producers, merchants, processors", "Produtores, tradings e indústria"))
    ax[1].axhline(0, color=C_TEXT2, lw=0.6)
    ax[1].set_ylabel(L("Net long, % of open interest", "Posição líquida, % do total em aberto"))
    ax[1].yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax[1].set_title(L("Who holds the other side: commercials are structurally short (hedging), funds swing",
                      "Quem está do outro lado: comerciais ficam vendidos (hedge), fundos oscilam"),
                    loc="left", fontsize=11)
    lo, hi = ax[1].get_ylim()
    ax[1].set_ylim(lo, hi + (hi - lo) * 0.18)
    ax[1].legend(frameon=False, loc="upper center", ncol=2)
    p = OUT / f"volume_{commodity}{SUFFIX[lang]}.png"
    fig.tight_layout(); fig.savefig(p); plt.close(fig)
    return p


def run(refresh: bool = False) -> dict:
    OUT.mkdir(exist_ok=True)
    res, liqs = {}, []
    for c in COMMODITIES:
        fut = fetch_futures_v2(c)
        pos = positioning(fetch_cot(c, refresh))
        liq = liquidity(c, fut, pos)
        sig = mm_signal(pos, fut)
        summ = signal_summary(sig)
        liq["mm_net_vs_fwd_13w_return_corr"] = summ.attrs["corr"]
        liq["mm_net_change_vs_same_week_return_corr"] = contemporaneous_corr(pos, fut)
        liqs.append(liq)
        pos.to_csv(OUT / f"volume_{c}_positioning.csv")
        summ.to_csv(OUT / f"volume_{c}_signal.csv")
        plot(c, fut, pos, liq)
        res[c] = {"liquidity": liq, "signal": summ, "positioning": pos}
    pd.DataFrame(liqs).set_index("commodity").T.to_csv(OUT / "volume_liquidity.csv")
    return res


if __name__ == "__main__":
    out = run(refresh="--refresh" in sys.argv)
    pd.set_option("display.width", 160, "display.float_format", "{:,.3f}".format)
    print(pd.DataFrame({c: v["liquidity"] for c, v in out.items()}))
    for c, v in out.items():
        print(f"\n{c}: managed money net % OI vs next 13 weeks (corr {v['signal'].attrs['corr']:.2f}, "
              f"~{v['signal'].attrs['independent_obs']:.0f} independent obs)\n{v['signal']}")
        last = v["positioning"].iloc[-1]
        print(f"latest {v['positioning'].index[-1].date()}: funds net {last['mm_net_pct_oi']:.1f}% OI, "
              f"commercials net {last['pm_net_pct_oi']:.1f}% OI")
