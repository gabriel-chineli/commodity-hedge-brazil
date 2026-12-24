"""Part 3: does a short futures hedge reduce the risk of holding physical coffee/soy?

Scenario: a Brazilian firm buys `sacas` of physical on day t and sells them on day t+90
(calendar days). Position size per commodity is in config (coffee 10,000 sacas, soy 1,000,000 =
one Panamax cargo). We run this for every possible start date and compare:

  unhedged        P&L = sacas * (S_T - S_t)                      S = CEPEA spot, BRL/saca
  hedge_futures   + short N futures at t, bought back at T.      N = round(h * exact contracts)
                  Futures P&L is in USD and converted at PTAX on T, so FX risk stays open.
  hedge_fut_fx    + short N futures AND short the USD notional of those N contracts (DOL/NDF),
                  approximated as -(N / exact) * sacas * (F_brl_T - F_brl_t). Executable: whole
                  contracts. Ignores forward points (CDI - SOFR carry).
  hedge_fut_fx_exact  same with the fractional (theoretical) number of contracts.

Whatever the hedge leaves is the change in basis (spot - futures in BRL).

Risk is measured on the result as a % of the position value at the start of each window
(columns *_pct). In BRL, the variance grows with the square of the price level, so coffee at
R$2,000+/saca (2021-2026) would swamp 2015-2020 at R$450-600. Every headline number is the % version,
and also reported separately for windows starting 2015-2020 and 2021-2026. The BRL version is
kept in the summary (variance_reduction_brl) for comparison.

v2 (roll fix): futures P&L uses the roll-adjusted series (`usc_adj`, see rolls.py), so the
calendar spread on Yahoo's contract-switch days is no longer counted as hedge P&L. The FX leg
still uses the real (unadjusted) futures price as notional. run(..., futures="v1") reproduces
the old numbers for comparison.
"""
from __future__ import annotations

import argparse
from math import ceil, floor
from pathlib import Path

import numpy as np
import pandas as pd

try:                      # works both as `python -m src.hedge` and from notebooks with src/ on path
    from .config import COMMODITIES, STUDY_END
    from .i18n import LANGS, SUFFIX, TITLES, num, number_axis, picker
    from .pricing import contracts_for
    from .rounding import half_up
except ImportError:
    from config import COMMODITIES, STUDY_END
    from i18n import LANGS, SUFFIX, TITLES, num, number_axis, picker
    from pricing import contracts_for
    from rounding import half_up

OUT = Path(__file__).resolve().parents[1] / "outputs"

SPLIT = "2021-01-01"
PERIODS = {"2015-2020": (None, SPLIT), "2021-2026": (SPLIT, None)}   # by window start date
STRATS = ["unhedged", "hedge_futures", "hedge_fut_fx", "hedge_fut_fx_exact"]


def default_sacas(commodity: str) -> float:
    return COMMODITIES[commodity].get("sacas", 10_000)


# column aliases used by the other modules -> names used here
ALIASES = {
    "spot_brl": ["spot_brl", "cepea"],
    "fut_cents": ["fut_cents", "usc", "fut"],
    "ptax": ["ptax", "usdbrl"],
}


def load_panel(commodity: str) -> pd.DataFrame:
    """Daily frame written by basis.py, cut at the end of the study sample (config.STUDY_END)."""
    df = pd.read_csv(OUT / f"basis_{commodity}_daily.csv", index_col=0, parse_dates=True)
    return df.loc[:STUDY_END]


def prepare_panel(df: pd.DataFrame, commodity: str) -> pd.DataFrame:
    """Normalise a daily frame (e.g. basis.compute_basis output or outputs/basis_<c>_daily.csv)
    to spot_brl, fut_cents, fut_adj, ptax, fut_brl. Needs CEPEA spot, futures in US cents and PTAX.
    fut_adj = roll-adjusted futures if the frame has `usc_adj` (v2), else the raw futures (v1)."""
    out = pd.DataFrame(index=pd.to_datetime(df.index))
    for name, opts in ALIASES.items():
        col = next((o for o in opts if o in df.columns), None)
        if col is None:
            raise KeyError(f"panel needs one of {opts}; got {list(df.columns)}")
        out[name] = df[col].values
    out["fut_adj"] = df["usc_adj"].values if "usc_adj" in df.columns else out["fut_cents"].values
    out = out.dropna().sort_index()
    out["fut_brl"] = out["fut_cents"] * COMMODITIES[commodity]["to_usd_per_bag"] * out["ptax"]
    return out


def whole_contracts(x: float) -> int:
    """Nearest whole number of contracts, halves rounded up (Python's round() sends 440.5 to 440)."""
    return int(floor(x + 0.5))


def simulate(panel: pd.DataFrame, commodity: str, sacas: float | None = None,
             horizon_days: int = 90, hedge_ratio: float = 1.0,
             n_contracts: int | None = None) -> pd.DataFrame:
    """One row per start date. P&L in BRL (from the stockholder's point of view) and in % of
    the position value at the start (*_pct). n_contracts overrides the rounded contract count."""
    c = COMMODITIES[commodity]
    sacas = sacas or default_sacas(commodity)
    n_full = contracts_for(sacas, commodity)            # exact contracts for a 1:1 hedge
    n_exact = hedge_ratio * n_full
    n = whole_contracts(n_exact) if n_contracts is None else n_contracts

    idx = panel.index
    targets = idx + pd.Timedelta(days=horizon_days)
    # exit on the last available trading day on or before t+90
    pos = idx.searchsorted(targets, side="right") - 1
    valid = targets <= idx[-1]
    start, end = panel[valid], panel.iloc[pos[valid]]
    end.index = start.index

    k = c["to_usd_per_bag"]
    d_spot = end["spot_brl"] - start["spot_brl"]
    d_fut = end["fut_adj"] - start["fut_adj"]          # US cents, roll gaps removed in v2
    # BRL value change of a short futures + short USD hedge: futures P&L at PTAX_T plus the
    # FX move on the starting notional (real price at t). Equals d(F*PTAX) when there is no roll.
    d_fut_brl = k * (d_fut * end["ptax"] + start["fut_cents"] * (end["ptax"] - start["ptax"]))
    fut_pnl_usd = -n * c["contract_size"] * d_fut / 100.0
    sacas_hedged = n / n_full * sacas                    # sacas covered by n whole contracts
    notional = sacas * start["spot_brl"]

    res = pd.DataFrame({
        "spot_start": start["spot_brl"],       # BRL/saca
        "notional_brl": notional,              # position value at t
        "d_spot": d_spot,                      # BRL/saca
        "d_fut_brl": d_fut_brl,                # BRL/saca, futures + FX on notional
        "d_fut_usd_at_T": d_fut * k * end["ptax"],  # BRL/saca, USD futures move at PTAX_T
        "d_basis": d_spot - d_fut_brl,
        "unhedged": sacas * d_spot,
        "hedge_futures": sacas * d_spot + fut_pnl_usd * end["ptax"],
        "hedge_fut_fx": sacas * d_spot - sacas_hedged * d_fut_brl,
        "hedge_fut_fx_exact": sacas * d_spot - n_exact * sacas / n_full * d_fut_brl,
    })
    for col in STRATS:
        res[f"{col}_pct"] = res[col] / notional
    res["d_spot_pct"] = d_spot / start["spot_brl"]
    res["d_fut_brl_pct"] = d_fut_brl / start["spot_brl"]
    res["end_date"] = panel.index[pos[valid]]
    res.attrs.update(commodity=commodity, sacas=sacas, contracts=n,
                     contracts_exact=n_full, horizon_days=horizon_days)
    return res


def period(res: pd.DataFrame, name: str) -> pd.DataFrame:
    lo, hi = PERIODS[name]
    m = np.ones(len(res), dtype=bool)
    if lo:
        m &= res.index >= lo
    if hi:
        m &= res.index < hi
    return res[m]


def optimal_hedge_ratio(res: pd.DataFrame, pct: bool = True) -> dict:
    """Minimum-variance hedge ratio h* = cov(dS, dF) / var(dF) (OLS slope of dS on dF).

    pct=True (default) uses both moves as % of the spot price at the start of the window, so
    every window weighs the same whatever the price level. Variance reduction at h* equals R^2.
    Windows overlap (~63 trading days each), so the hundreds of observations are far from
    independent: treat R^2/h* as point estimates; OLS standard errors would be way too small.
    """
    y, xv = (res["d_spot_pct"], res["d_fut_brl_pct"]) if pct else (res["d_spot"], res["d_fut_brl"])
    h = np.cov(y, xv)[0, 1] / xv.var()
    r2 = np.corrcoef(y, xv)[0, 1] ** 2
    return {"h_star": h, "r2": r2, "n_windows": len(res),
            "approx_independent_windows": len(res) / 63}


def variance_reduction(res: pd.DataFrame, col: str, pct: bool = True) -> float:
    sfx = "_pct" if pct else ""
    return 1 - res[col + sfx].var() / res["unhedged" + sfx].var()


def summary(res: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for col in STRATS:
        s, sp = res[col], res[col + "_pct"]
        rows[col] = {
            "variance_reduction": variance_reduction(res, col) if col != "unhedged" else 0.0,
            "variance_reduction_brl": variance_reduction(res, col, pct=False) if col != "unhedged" else 0.0,
            "mean_pct": sp.mean(),
            "std_pct": sp.std(),
            "var_5pct_pct": sp.quantile(0.05),   # 5% worst 90-day outcome, % of position
            "worst_pct": sp.min(),
            "mean_brl": s.mean(),
            "std_brl": s.std(),
            "var_5pct_brl": s.quantile(0.05),
            "worst_brl": s.min(),
        }
    return pd.DataFrame(rows).T


def futures_only_sizing(res: pd.DataFrame, h_fx: float) -> dict:
    """Futures-only hedge (dollar open) at other sizes than 1:1. Separates the two reasons it can
    fail: size (1:1 when physical moves less than futures) and the dollar (removing the natural
    hedge). h_star_futures_only = min-variance ratio of the futures-only hedge;
    vr_futures_only_at_h_star = futures-only hedge sized at the futures+FX h*."""
    y = res["d_spot_pct"]
    x = res["d_fut_usd_at_T"] / res["spot_start"]          # USD futures move at PTAX_T, % of spot
    h_fo = np.cov(y, x)[0, 1] / x.var()
    vr = lambda h: 1 - (y - h * x).var() / y.var()
    return {"h_star_futures_only": h_fo, "vr_futures_only_at_own_h_star": vr(h_fo),
            "vr_futures_only_at_h_star": vr(h_fx)}


def by_period(res: pd.DataFrame) -> pd.DataFrame:
    """Key numbers (in % of position) for the full sample and each period."""
    rows = {}
    for name, r in [("2015-2026", res)] + [(p, period(res, p)) for p in PERIODS]:
        opt = optimal_hedge_ratio(r)
        rows[name] = {
            "windows": len(r),
            "avg_spot_brl": r["spot_start"].mean(),
            "std_unhedged_pct": r["unhedged_pct"].std(),
            "std_hedged_pct": r["hedge_fut_fx_pct"].std(),
            "vr_futures_only": variance_reduction(r, "hedge_futures"),
            "vr_fut_fx": variance_reduction(r, "hedge_fut_fx"),
            "vr_fut_fx_exact": variance_reduction(r, "hedge_fut_fx_exact"),
            "h_star": opt["h_star"],
            "vr_at_h_star": opt["r2"],
            "mean_hedged_pct": r["hedge_fut_fx_pct"].mean(),
            **futures_only_sizing(r, opt["h_star"]),
        }
    return pd.DataFrame(rows)


def tail_risk(res: pd.DataFrame, level: float = 0.95) -> pd.DataFrame:
    """Historical VaR and Expected Shortfall of the 90-day result, % of position value.

    Sign convention: both are reported as positive LOSSES.
        VaR 95%  = loss at the 5th percentile of results: 1 window in 20 lost more than this
        ES 95%   = average loss in those worst 5% of windows (always >= VaR)
    Same windows, same horizon, before and after the hedge. Windows overlap, so the 5% tail
    of ~2,850 windows is really ~140 windows from a handful of independent episodes.
    """
    q = 1 - level
    rows = {}
    for col in ("unhedged", "hedge_futures", "hedge_fut_fx"):
        x = res[col + "_pct"]
        cut = x.quantile(q)
        rows[col] = {"var95_pct": -cut, "es95_pct": -x[x <= cut].mean(), "windows_in_tail": int((x <= cut).sum())}
    return pd.DataFrame(rows).T


def by_year(res: pd.DataFrame) -> pd.DataFrame:
    """Variance reduction computed separately for windows starting in each calendar year.
    About 4 independent 90-day periods per year, so each value is noisy: the spread across years
    is the honest measure of how uncertain the full-sample number is."""
    rows = {}
    for y, r in res.groupby(res.index.year):
        rows[y] = {"windows": len(r),
                   "vr_fut_fx": variance_reduction(r, "hedge_fut_fx"),
                   "vr_futures_only": variance_reduction(r, "hedge_futures"),
                   "std_unhedged_pct": r["unhedged_pct"].std(),
                   "std_hedged_pct": r["hedge_fut_fx_pct"].std()}
    out = pd.DataFrame(rows).T
    out.index.name = "start_year"
    return out


def brl_weight_recent(res: pd.DataFrame, col: str = "unhedged") -> float:
    """Share of the BRL variance (sum of squared deviations) that comes from windows starting in
    2021 or later. Shows why a BRL-based variance cut is really a 2021-2026 number."""
    dev2 = (res[col] - res[col].mean()) ** 2
    return float(dev2[res.index >= SPLIT].sum() / dev2.sum())


def ratio_curve(res: pd.DataFrame, ratios=np.linspace(0, 1.5, 31)) -> pd.Series:
    """Variance reduction (% of position) of the futures+FX hedge for each hedge ratio
    (shows 100% is not always best)."""
    y, x = res["d_spot_pct"], res["d_fut_brl_pct"]
    base = y.var()
    return pd.Series({h: 1 - (y - h * x).var() / base for h in ratios}, name="variance_reduction")


def out_of_sample(res: pd.DataFrame, split: str = SPLIT) -> dict:
    """Estimate h* on windows that END before `split`, apply it to windows that START after it.
    Honest check: an in-sample h* always looks better than it will in real life. In %, so the
    test period's higher price level does not by itself change the comparison."""
    train = res[res["end_date"] < split]
    test = res[res.index >= split]
    h = optimal_hedge_ratio(train)["h_star"]
    y, x = test["d_spot_pct"], test["d_fut_brl_pct"]
    vr = lambda hh: 1 - (y - hh * x).var() / y.var()
    return {"h_star_train": h, "vr_test_at_h_star": vr(h), "vr_test_at_1": vr(1.0),
            "train_windows": len(train), "test_windows": len(test)}


def rounding_check(panel: pd.DataFrame, commodity: str, sacas: float | None = None) -> pd.DataFrame:
    """Theoretical (fractional) vs executable (whole contracts, rounded down / up / nearest)."""
    n_full = contracts_for(sacas or default_sacas(commodity), commodity)
    rows = {}
    for tag, n in (("exact", None), ("floor", floor(n_full)), ("ceil", ceil(n_full)),
                   ("nearest", whole_contracts(n_full))):
        r = simulate(panel, commodity, sacas, n_contracts=n)
        col = "hedge_fut_fx_exact" if n is None else "hedge_fut_fx"
        rows[tag] = {"contracts": n_full if n is None else n,
                     "vr_fut_fx": variance_reduction(r, col),
                     "vr_futures_only": variance_reduction(r, "hedge_futures") if n is not None else np.nan,
                     "mean_hedged_pct": r[col + "_pct"].mean()}
    return pd.DataFrame(rows).T


def roll_robustness(panel: pd.DataFrame, commodity: str, sacas: float | None = None,
                    z: float = 4.0) -> dict:
    """v1 roll-jump check. Flag days where the Yahoo continuous futures moved > z rolling std
    (most are contract rolls, a few are real shocks like the July 2021 frost), drop every window
    that contains one, and recompute. If the answer barely moves, roll jumps are not driving it."""
    r = np.log(panel["fut_adj"]).diff()
    sd = r.rolling(60, min_periods=20).std().shift(1)
    flagged = panel.index[(r.abs() > z * sd).fillna(False)]
    res = simulate(panel, commodity, sacas)
    hit = np.zeros(len(res), dtype=bool)
    for d in flagged:
        hit |= (res.index < d) & (res["end_date"] >= d)
    clean = res[~hit]
    return {"flagged_days": len(flagged), "windows_kept": len(clean), "windows_total": len(res),
            "vr_fut_fx_clean": variance_reduction(clean, "hedge_fut_fx"),
            "vr_futures_clean": variance_reduction(clean, "hedge_futures"),
            "h_star_clean": optimal_hedge_ratio(clean)["h_star"]}


def liquidity_check(res: pd.DataFrame, illiquid: pd.Series) -> dict:
    """Drop windows that START or END on a day when Yahoo's series sits in an expiring contract
    with almost no volume (rolls.illiquid_flag). A real hedger would not trade there."""
    bad = illiquid.reindex(res.index).fillna(False).values | \
          illiquid.reindex(pd.DatetimeIndex(res["end_date"])).fillna(False).values
    clean = res[~bad]
    return {"windows_kept": len(clean), "windows_total": len(res),
            "vr_fut_fx_liquid": variance_reduction(clean, "hedge_fut_fx"),
            "vr_futures_liquid": variance_reduction(clean, "hedge_futures"),
            "h_star_liquid": optimal_hedge_ratio(clean)["h_star"]}


def _illiquid_days(commodity: str) -> pd.Series | None:
    try:
        from .fetch import fetch_futures_v2
    except ImportError:
        try:
            from fetch import fetch_futures_v2
        except ImportError:
            return None
    try:
        return fetch_futures_v2(commodity)["illiquid"].astype(bool)
    except Exception:
        return None


def compare_versions(commodity: str, panel: pd.DataFrame, sacas: float | None = None) -> pd.DataFrame:
    """Key numbers with the raw Yahoo series (v1) vs the roll-adjusted series (v2), in % of position."""
    rows = {}
    for tag, p in (("v1_raw_yahoo", panel.drop(columns=["usc_adj"], errors="ignore")), ("v2_roll_adjusted", panel)):
        pp = prepare_panel(p, commodity)
        r = simulate(pp, commodity, sacas)
        oos = out_of_sample(r)
        opt = optimal_hedge_ratio(r)
        rows[tag] = {"vr_futures_only": variance_reduction(r, "hedge_futures"),
                     "vr_fut_fx_1to1": variance_reduction(r, "hedge_fut_fx"),
                     "vr_fut_fx_1to1_brl": variance_reduction(r, "hedge_fut_fx", pct=False),
                     "h_star": opt["h_star"],
                     "vr_at_h_star": opt["r2"],
                     "oos_h_star_train": oos["h_star_train"],
                     "oos_vr_at_h_star": oos["vr_test_at_h_star"],
                     "oos_vr_at_1": oos["vr_test_at_1"],
                     "std_hedged_pct": r["hedge_fut_fx_pct"].std(),
                     "mean_hedged_pct": r["hedge_fut_fx_pct"].mean()}
    return pd.DataFrame(rows)


def plot_all(res: pd.DataFrame, curves: dict[str, pd.Series], opt: dict, tag: str) -> list[Path]:
    return [p for lang in LANGS for p in _plot_all(res, curves, opt, tag, lang)]


def _plot_all(res: pd.DataFrame, curves: dict[str, pd.Series], opt: dict, tag: str, lang: str) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    try:                       # shared style + colours from part 1
        from .plots import C_CMD as C_UN, C_FX as C_HG
    except ImportError:
        C_UN, C_HG = "#257de0", "#d62728"

    OUT.mkdir(exist_ok=True)
    pct = PercentFormatter(1.0, decimals=0)
    paths = []
    L, sfx, name = picker(lang), SUFFIX[lang], TITLES[lang][tag]
    size = num(res.attrs["sacas"], ",.0f", lang) + " sacas"
    unhedged = L("Unhedged", "Sem hedge")
    hedged = L("Futures + FX hedge", "Hedge de futuros + dólar")
    result = L("90-day result, % of position value", "Resultado em 90 dias, % do valor da posição")
    h_star = num(opt["h_star"], ".2f", lang)

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(res.index, res["unhedged_pct"], lw=1, color=C_UN, label=unhedged)
    ax.plot(res.index, res["hedge_fut_fx_pct"], lw=1, color=C_HG,
            label=f"{hedged} ({res.attrs['contracts']} {L('contracts', 'contratos')})")
    ax.axhline(0, color="grey", lw=0.6)
    ax.axvline(pd.Timestamp(SPLIT), color="grey", lw=0.8, ls=":")
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylabel(result)
    ax.set_title(name + L(f": 90-day result on {size}, by start date",
                          f": resultado em 90 dias de {size}, por data de início"))
    ax.legend(frameon=False)
    p = OUT / f"{tag}_pnl_timeseries{sfx}.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    cols = ["unhedged_pct", "hedge_fut_fx_pct"]
    bins = np.linspace(res[cols].min().min(), res[cols].max().max(), 60)
    ax.hist(res["unhedged_pct"], bins=bins, alpha=0.6, color=C_UN, label=unhedged)
    ax.hist(res["hedge_fut_fx_pct"], bins=bins, alpha=0.6, color=C_HG, label=hedged)
    ax.xaxis.set_major_formatter(pct)
    ax.set_xlabel(result); ax.set_ylabel(L("Start dates", "Datas de início"))
    ax.set_title(name + L(": distribution of outcomes", ": distribuição dos resultados")); ax.legend(frameon=False)
    p = OUT / f"{tag}_pnl_hist{sfx}.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(6, 6))
    x, y = res["d_fut_brl_pct"], res["d_spot_pct"]
    ax.scatter(x, y, s=4, alpha=0.3, color=C_UN)
    xs = np.linspace(x.min(), x.max(), 2)
    ax.plot(xs, opt["h_star"] * xs + (y.mean() - opt["h_star"] * x.mean()),
            color="black", lw=1.2, label=f"h* = {h_star}, R² = {num(opt['r2'], '.2f', lang)}")
    ax.xaxis.set_major_formatter(pct); ax.yaxis.set_major_formatter(pct)
    ax.set_xlabel(L("Δ futures in BRL, % of spot (90d)", "Δ futuro em reais, % do físico (90 dias)"))
    ax.set_ylabel(L("Δ CEPEA spot, % (90d)", "Δ físico CEPEA, % (90 dias)"))
    ax.set_title(name + L(": optimal hedge ratio", ": hedge ratio ótimo")); ax.legend(frameon=False)
    p = OUT / f"{tag}_hedge_ratio_scatter{sfx}.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    styles = {"2015-2026": dict(lw=2.2, color=C_UN), "2015-2020": dict(lw=1.2, color="grey", ls="--"),
              "2021-2026": dict(lw=1.2, color=C_HG, ls="--")}
    for per, curve in curves.items():
        ax.plot(curve.index, curve.values, label=per, **styles.get(per, {}))
    ax.axvline(1.0, color="grey", ls=":", lw=0.8)
    ax.axvline(opt["h_star"], color="black", lw=0.8, label=f"h* = {h_star} (2015-2026)")
    ax.yaxis.set_major_formatter(pct)
    lo = min(0, min(c.min() for c in curves.values()))
    ax.set_ylim(max(lo, -0.5), None)
    number_axis(ax.xaxis, ".1f", lang)
    ax.set_xlabel("Hedge ratio"); ax.set_ylabel(L("Variance reduction", "Redução de variância"))
    ax.set_title(name + L(": variance reduction by hedge ratio", ": redução de variância por hedge ratio")); ax.legend(frameon=False)
    p = OUT / f"{tag}_ratio_curve{sfx}.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    yr = by_year(res)
    full = variance_reduction(res, "hedge_fut_fx")
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(yr.index.astype(str), yr["vr_fut_fx"], width=0.65,
           color=[C_UN if v >= 0 else C_HG for v in yr["vr_fut_fx"]])   # red = hedge added risk
    ax.axhline(full, color="black", lw=1, ls="--", label=f"2015–2026: {half_up(round(full, 4) * 100)}%")
    ax.axhline(0, color="grey", lw=0.6)
    for x, v in zip(yr.index.astype(str), yr["vr_fut_fx"]):
        ax.text(x, v + (0.02 if v >= 0 else -0.06), f"{half_up(round(v, 4) * 100)}%".replace("-0%", "0%").replace("-", "−"), ha="center", fontsize=8)
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylim(min(-0.1, yr["vr_fut_fx"].min() - 0.2), 1.2)
    ax.set_ylabel(L("Variance reduction, futures + FX", "Redução de variância, futuros + dólar"))
    last = yr.index[-1]
    ax.set_title(name + L(f": hedge effectiveness by start year ({last}: windows to September)",
                          f": efetividade do hedge por ano de início ({last}: janelas até setembro)"))
    ax.legend(frameon=False, loc="upper right")
    p = OUT / f"{tag}_vr_by_year{sfx}.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)
    return paths


def run(commodity: str, panel: pd.DataFrame | None = None, sacas: float | None = None,
        horizon_days: int = 90, plot: bool = True, futures: str = "v2") -> dict:
    """futures="v2" uses roll-adjusted futures when the panel has `usc_adj`; "v1" ignores it."""
    sacas = sacas or default_sacas(commodity)
    if panel is None:
        panel = load_panel(commodity)
    raw_panel = panel
    if futures == "v1":
        panel = panel.drop(columns=["usc_adj"], errors="ignore")
    panel = prepare_panel(panel, commodity)
    res = simulate(panel, commodity, sacas, horizon_days)
    opt = optimal_hedge_ratio(res)
    summ = summary(res)
    periods = by_period(res)
    curves = {"2015-2026": ratio_curve(res)} | {p: ratio_curve(period(res, p)) for p in PERIODS}
    oos = out_of_sample(res)
    rounding = rounding_check(panel, commodity, sacas)
    roll = roll_robustness(panel, commodity, sacas)
    ill = _illiquid_days(commodity)
    liq = liquidity_check(res, ill) if ill is not None else None
    versions = compare_versions(commodity, raw_panel, sacas) if "usc_adj" in raw_panel.columns else None
    basis_share = res["d_basis"].var() / res["d_spot"].var()
    weight = brl_weight_recent(res)
    headline = (f"{commodity}: a futures + FX hedge ({res.attrs['contracts']} contracts) cut the variance "
                f"of the 90-day result (% of position) by {summ.loc['hedge_fut_fx', 'variance_reduction']:.0%} "
                f"(2015-2020: {periods.loc['vr_fut_fx', '2015-2020']:.0%}, "
                f"2021-2026: {periods.loc['vr_fut_fx', '2021-2026']:.0%}; "
                f"futures only, FX open: {summ.loc['hedge_futures', 'variance_reduction']:.0%}). "
                f"What is left is basis risk. Minimum-variance ratio h* = {opt['h_star']:.2f}.")
    if plot:
        plot_all(res, curves, opt, commodity)
        OUT.mkdir(exist_ok=True)
        res.to_csv(OUT / f"{commodity}_hedge_windows.csv")
        summ.to_csv(OUT / f"{commodity}_hedge_summary.csv")
        periods.to_csv(OUT / f"{commodity}_hedge_periods.csv")
        by_year(res).to_csv(OUT / f"{commodity}_hedge_by_year.csv")
        tail_risk(res).to_csv(OUT / f"{commodity}_tail_risk.csv")
        fx_move = np.log(panel["ptax"].reindex(res["end_date"]).values / panel["ptax"].reindex(res.index).values)
        fut_move = np.log(panel["fut_adj"].reindex(res["end_date"]).values / panel["fut_adj"].reindex(res.index).values)
        pd.Series({"brl_variance_share_2021plus": weight, "basis_var_share": basis_share,
                   "contracts": res.attrs["contracts"], "contracts_exact": res.attrs["contracts_exact"],
                   "corr_futures_usd_90d": np.corrcoef(fut_move, fx_move)[0, 1],
                   **{f"oos_{k}": v for k, v in oos.items()}},
                  name=commodity).to_csv(OUT / f"{commodity}_hedge_extras.csv")
        pd.Series({"first_window_start": res.index[0].date(), "last_window_start": res.index[-1].date(),
                   "last_window_end": res["end_date"].iloc[-1].date(), "windows": len(res)},
                  name=commodity).to_csv(OUT / f"{commodity}_hedge_sample.csv")
        rounding.to_csv(OUT / f"{commodity}_hedge_rounding.csv")
        if versions is not None:
            versions.to_csv(OUT / f"{commodity}_hedge_v1_vs_v2.csv")
    return {"results": res, "summary": summ, "by_year": by_year(res), "tail_risk": tail_risk(res), "periods": periods, "optimal": opt, "curve": curves["2015-2026"],
            "curves": curves, "out_of_sample": oos, "rounding": rounding, "roll_check": roll,
            "liquidity_check": liq, "versions": versions, "basis_var_share": basis_share,
            "brl_variance_share_2021plus": weight, "headline": headline}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", choices=list(COMMODITIES), default="coffee")
    ap.add_argument("--sacas", type=float, default=None, help="default: config (coffee 10k, soy 1 mn)")
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--panel", help="CSV with CEPEA spot, futures (US cents) and PTAX; "
                                    "default outputs/basis_<commodity>_daily.csv from basis.py")
    a = ap.parse_args()
    panel = pd.read_csv(a.panel, index_col=0, parse_dates=True) if a.panel else None
    out = run(a.commodity, panel=panel, sacas=a.sacas, horizon_days=a.days)
    pd.set_option("display.float_format", "{:,.4f}".format)
    print(out["summary"]); print(out["periods"]); print(out["optimal"]); print(out["out_of_sample"])
    print(out["rounding"]); print(out["roll_check"]); print(out["liquidity_check"]); print(out["versions"])
    print(f"BRL variance share of windows starting 2021+: {out['brl_variance_share_2021plus']:.0%}")
    print(f"contracts used: {out['results'].attrs['contracts']} "
          f"(exact {out['results'].attrs['contracts_exact']:.2f})")
    print(out["headline"])
