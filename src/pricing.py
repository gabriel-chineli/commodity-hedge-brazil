r"""Convert exchange quotes to BRL per 60 kg bag and split BRL moves into
commodity vs FX contributions.

Identity used for the decomposition (exact in log terms):
    P_brl = P_usd * k * FX
    ln(P_brl_t / P_brl_0) = ln(P_usd_t / P_usd_0) + ln(FX_t / FX_0)
                            \______ commodity ____/   \___ FX ___/
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import COMMODITIES  # re-exported for other modules

__all__ = ["COMMODITIES", "brl_per_saca", "contracts_for", "build_prices",
           "annual_decomposition", "variance_decomposition", "period_decomposition"]


def brl_per_saca(futures_quote, usdbrl, commodity: str):
    """Exchange quote (USc/lb or USc/bu) x conversion factor x USD/BRL = BRL per 60 kg bag."""
    return futures_quote * COMMODITIES[commodity]["to_usd_per_bag"] * usdbrl


def contracts_for(sacas: float, commodity: str) -> float:
    """Exact (fractional) number of futures contracts that cover `sacas` bags.
    Coffee: 10k bags = 1,322,774 lb / 37,500 = 35.27 contracts. Soy: 10k bags = 22,046 bu / 5,000 = 4.41."""
    cfg = COMMODITIES[commodity]
    per_bag = 100 * cfg["to_usd_per_bag"]  # lb or bu per bag
    return sacas * per_bag / cfg["contract_size"]


def build_prices(commodity: str, futures_usc: pd.Series, usdbrl: pd.Series,
                 v2: pd.DataFrame | None = None) -> pd.DataFrame:
    """Daily frame on futures trading days.

    futures_usc is the raw front month (real price level). If v2 (fetch.fetch_futures_v2 frame)
    is given, its roll-adjusted closes are kept: `usc_adj` (additive, for hedge P&L) and
    `usc_adj_ratio` (ratio, for returns). variance_decomposition then uses the ratio series so
    contract-switch gaps don't count as volatility.
    Level-based stats (period/annual decomposition, BRL price charts) keep the raw price:
    the price level of the front contract on each date is a real price.

    Assumption: each futures settle is paired with the PTAX of the same date.
    On Brazilian holidays (no PTAX) the last available PTAX is carried forward.
    US holidays (no futures settle) are simply skipped.
    """
    cfg = COMMODITIES[commodity]
    fx = usdbrl.reindex(futures_usc.index.union(usdbrl.index)).ffill().reindex(futures_usc.index)
    df = pd.DataFrame({"usc": futures_usc, "usdbrl": fx}).dropna()
    if v2 is not None:
        df["usc_adj"] = v2["close_adj"].reindex(df.index)
        df["usc_adj_ratio"] = v2["close_adj_ratio"].reindex(df.index)
    df["usd_bag"] = df["usc"] * cfg["to_usd_per_bag"]
    df["brl_bag"] = brl_per_saca(df["usc"], df["usdbrl"], commodity)
    # counterfactual: BRL price had the dollar stayed at its first-day level
    df["brl_bag_fx_fixed"] = df["usd_bag"] * df["usdbrl"].iloc[0]
    df["r_cmd"] = np.log(df["usd_bag"]).diff()
    df["r_fx"] = np.log(df["usdbrl"]).diff()
    df["r_brl"] = df["r_cmd"] + df["r_fx"]
    df.attrs["commodity"] = commodity
    return df


def annual_decomposition(df: pd.DataFrame) -> pd.DataFrame:
    """Per calendar year: log change of the BRL price split into commodity and FX.

    Values are log points (x100 ~ %). The two parts add up exactly to the total.
    The last year is year-to-date.
    """
    g = df[["r_cmd", "r_fx", "r_brl"]].groupby(df.index.year).sum()
    g.columns = ["commodity", "fx", "total"]
    g["total_pct"] = np.expm1(g["total"])  # simple % change for readability
    g.index.name = "year"
    return g


def variance_decomposition(df: pd.DataFrame, freq: str = "W-FRI") -> pd.Series:
    """How much of BRL price variance comes from commodity, FX and their covariance.

    var(r_brl) = var(r_cmd) + var(r_fx) + 2 cov(r_cmd, r_fx)
    Uses weekly log returns to dampen the PTAX vs futures-settle timing mismatch.
    """
    cmd = "usc_adj_ratio" if "usc_adj_ratio" in df else "usd_bag"   # v2: roll-adjusted returns
    w = np.log(df[[cmd, "usdbrl"]].resample(freq).last()).diff().dropna()
    rc, rf = w[cmd], w["usdbrl"]
    rb = rc + rf
    v = rb.var()
    ann = np.sqrt(52)
    return pd.Series({
        "vol_brl_ann": rb.std() * ann,
        "vol_commodity_ann": rc.std() * ann,
        "vol_fx_ann": rf.std() * ann,
        "corr_commodity_fx": rc.corr(rf),
        "share_commodity": rc.var() / v,
        "share_fx": rf.var() / v,
        "share_covariance": 2 * rc.cov(rf) / v,
    })


def period_decomposition(df: pd.DataFrame) -> pd.Series:
    """Whole-sample change, start to end."""
    a, b = df.iloc[0], df.iloc[-1]
    cmd = np.log(b["usd_bag"] / a["usd_bag"])
    fx = np.log(b["usdbrl"] / a["usdbrl"])
    return pd.Series({
        "start": df.index[0].date(), "end": df.index[-1].date(),
        "brl_bag_start": a["brl_bag"], "brl_bag_end": b["brl_bag"],
        "usd_bag_start": a["usd_bag"], "usd_bag_end": b["usd_bag"],
        "usdbrl_start": a["usdbrl"], "usdbrl_end": b["usdbrl"],
        "logchg_commodity": cmd, "logchg_fx": fx, "logchg_total": cmd + fx,
        "fx_share_of_total": fx / (cmd + fx),
    })


def roll_jump_candidates(df: pd.DataFrame, z: float = 4.0) -> pd.DataFrame:
    """Flag days with outsized futures moves. Many of these are Yahoo roll splices
    rather than real price moves (documented v1 limitation)."""
    r = df["r_cmd"]
    s = r.rolling(60, min_periods=20).std().shift(1)
    flag = (r.abs() > z * s)
    return df.loc[flag, ["usc", "r_cmd"]]
