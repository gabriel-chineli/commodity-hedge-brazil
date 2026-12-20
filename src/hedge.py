"""Part 3: does a short futures hedge reduce the risk of holding physical coffee/soy?

Scenario: a Brazilian firm buys `sacas` of physical on day t and sells them on day t+90
(calendar days). We run this for every possible start date and compare:

  unhedged        P&L = sacas * (S_T - S_t)                      S = CEPEA spot, BRL/saca
  hedge_futures   + short N futures at t, bought back at T.      N = round(h * exact contracts)
                  Futures P&L is in USD and converted at PTAX on T, so FX risk stays open.
  hedge_fut_fx    + short futures AND short the same USD notional (DOL/NDF), approximated as
                  -h * sacas * (F_brl_T - F_brl_t). Ignores forward points (CDI - SOFR carry).

Whatever the hedge leaves is the change in basis (spot - futures in BRL).

v2 (roll fix): futures P&L uses the roll-adjusted series (`usc_adj`, see rolls.py), so the
calendar spread on Yahoo's contract-switch days is no longer counted as hedge P&L. The FX leg
still uses the real (unadjusted) futures price as notional. run(..., futures="v1") reproduces
the old numbers for comparison.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

try:                      # works both as `python -m src.hedge` and from notebooks with src/ on path
    from .config import COMMODITIES
    from .pricing import contracts_for
except ImportError:
    from config import COMMODITIES
    from pricing import contracts_for

OUT = Path(__file__).resolve().parents[1] / "outputs"


# column aliases used by the other modules -> names used here
ALIASES = {
    "spot_brl": ["spot_brl", "cepea"],
    "fut_cents": ["fut_cents", "usc", "fut"],
    "ptax": ["ptax", "usdbrl"],
}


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


def simulate(panel: pd.DataFrame, commodity: str, sacas: float = 10_000,
             horizon_days: int = 90, hedge_ratio: float = 1.0,
             round_contracts: bool = True) -> pd.DataFrame:
    """One row per start date. All P&L in BRL, from the point of view of the stockholder."""
    c = COMMODITIES[commodity]
    n_exact = hedge_ratio * contracts_for(sacas, commodity)
    n = round(n_exact) if round_contracts else n_exact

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

    res = pd.DataFrame({
        "d_spot": d_spot,                      # BRL/saca
        "d_fut_brl": d_fut_brl,                # BRL/saca, futures + FX on notional
        "d_fut_usd_at_T": d_fut * k * end["ptax"],  # BRL/saca, USD futures move at PTAX_T
        "d_basis": d_spot - d_fut_brl,
        "unhedged": sacas * d_spot,
        "hedge_futures": sacas * d_spot + fut_pnl_usd * end["ptax"],
        "hedge_fut_fx": sacas * d_spot - hedge_ratio * sacas * d_fut_brl,
    })
    res["end_date"] = panel.index[pos[valid]]
    res.attrs.update(commodity=commodity, sacas=sacas, contracts=n,
                     contracts_exact=contracts_for(sacas, commodity), horizon_days=horizon_days)
    return res


def optimal_hedge_ratio(res: pd.DataFrame, x: str = "d_fut_brl") -> dict:
    """Minimum-variance hedge ratio h* = cov(dS, dF) / var(dF) (OLS slope of dS on dF).

    Variance reduction at h* equals R^2. Windows overlap (~63 trading days each), so the
    hundreds of observations are far from independent: treat R^2/h* as point estimates;
    OLS standard errors would be way too small.
    """
    y, xv = res["d_spot"], res[x]
    h = np.cov(y, xv)[0, 1] / xv.var()
    r2 = np.corrcoef(y, xv)[0, 1] ** 2
    return {"h_star": h, "r2": r2, "n_windows": len(res),
            "approx_independent_windows": len(res) / 63}


def variance_reduction(res: pd.DataFrame, col: str) -> float:
    return 1 - res[col].var() / res["unhedged"].var()


def summary(res: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for col in ["unhedged", "hedge_futures", "hedge_fut_fx"]:
        s = res[col]
        rows[col] = {
            "mean_brl": s.mean(),
            "std_brl": s.std(),
            "var_5pct_brl": s.quantile(0.05),   # 5% worst 90-day outcome
            "worst_brl": s.min(),
            "variance_reduction": variance_reduction(res, col) if col != "unhedged" else 0.0,
        }
    return pd.DataFrame(rows).T


def ratio_curve(res: pd.DataFrame, sacas: float, ratios=np.linspace(0, 1.5, 31)) -> pd.Series:
    """Variance reduction of the futures+FX hedge for each hedge ratio (shows 100% is not always best)."""
    base = res["unhedged"].var()
    return pd.Series({h: 1 - (sacas * (res["d_spot"] - h * res["d_fut_brl"])).var() / base
                      for h in ratios}, name="variance_reduction")


def out_of_sample(panel: pd.DataFrame, commodity: str, split: str = "2021-01-01",
                  sacas: float = 10_000) -> dict:
    """Estimate h* on windows that END before `split`, apply it to windows that START after it.
    Honest check: an in-sample h* always looks better than it will in real life."""
    res = simulate(panel, commodity, sacas)
    train = res[res["end_date"] < split]
    test = res[res.index >= split]
    h = optimal_hedge_ratio(train)["h_star"]
    base = test["unhedged"].var()
    vr = lambda hh: 1 - (sacas * (test["d_spot"] - hh * test["d_fut_brl"])).var() / base
    return {"h_star_train": h, "vr_test_at_h_star": vr(h), "vr_test_at_1": vr(1.0),
            "train_windows": len(train), "test_windows": len(test)}


def roll_robustness(panel: pd.DataFrame, commodity: str, sacas: float = 10_000,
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


def compare_versions(commodity: str, panel: pd.DataFrame, sacas: float = 10_000) -> pd.DataFrame:
    """Key numbers with the raw Yahoo series (v1) vs the roll-adjusted series (v2)."""
    rows = {}
    for tag, p in (("v1_raw_yahoo", panel.drop(columns=["usc_adj"], errors="ignore")), ("v2_roll_adjusted", panel)):
        pp = prepare_panel(p, commodity)
        r = simulate(pp, commodity, sacas)
        oos = out_of_sample(pp, commodity, sacas=sacas)
        rows[tag] = {"vr_futures_only": variance_reduction(r, "hedge_futures"),
                     "vr_fut_fx_1to1": variance_reduction(r, "hedge_fut_fx"),
                     "h_star": optimal_hedge_ratio(r)["h_star"],
                     "vr_at_h_star": optimal_hedge_ratio(r)["r2"],
                     "oos_h_star_train": oos["h_star_train"],
                     "oos_vr_at_h_star": oos["vr_test_at_h_star"],
                     "oos_vr_at_1": oos["vr_test_at_1"],
                     "std_hedged_brl": r["hedge_fut_fx"].std(),
                     "mean_hedged_brl": r["hedge_fut_fx"].mean()}
    return pd.DataFrame(rows)


def plot_all(res: pd.DataFrame, curve: pd.Series, opt: dict, tag: str) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    try:                       # shared style + colours from part 1
        from .plots import C_CMD as C_UN, C_FX as C_HG
    except ImportError:
        C_UN, C_HG = "#257de0", "#d62728"

    OUT.mkdir(exist_ok=True)
    m = 1e6
    paths = []

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(res.index, res["unhedged"] / m, lw=1, color=C_UN, label="Unhedged")
    ax.plot(res.index, res["hedge_fut_fx"] / m, lw=1, color=C_HG, label="Futures + FX hedge (h=1)")
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("90-day result, BRL million")
    ax.set_title(f"{tag}: 90-day result on {res.attrs['sacas']:,.0f} sacas, by start date")
    ax.legend(frameon=False)
    p = OUT / f"{tag}_pnl_timeseries.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    bins = np.linspace(res[["unhedged", "hedge_fut_fx"]].min().min() / m,
                       res[["unhedged", "hedge_fut_fx"]].max().max() / m, 60)
    ax.hist(res["unhedged"] / m, bins=bins, alpha=0.6, color=C_UN, label="Unhedged")
    ax.hist(res["hedge_fut_fx"] / m, bins=bins, alpha=0.6, color=C_HG, label="Futures + FX hedge (h=1)")
    ax.set_xlabel("90-day result, BRL million"); ax.set_ylabel("Start dates")
    ax.set_title(f"{tag}: distribution of outcomes"); ax.legend(frameon=False)
    p = OUT / f"{tag}_pnl_hist.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(res["d_fut_brl"], res["d_spot"], s=4, alpha=0.3, color=C_UN)
    xs = np.linspace(res["d_fut_brl"].min(), res["d_fut_brl"].max(), 2)
    ax.plot(xs, opt["h_star"] * xs + (res["d_spot"].mean() - opt["h_star"] * res["d_fut_brl"].mean()),
            color="black", lw=1.2, label=f"h* = {opt['h_star']:.2f}, R² = {opt['r2']:.2f}")
    ax.set_xlabel("Δ futures, BRL/saca (90d)"); ax.set_ylabel("Δ CEPEA spot, BRL/saca (90d)")
    ax.set_title(f"{tag}: optimal hedge ratio"); ax.legend(frameon=False)
    p = OUT / f"{tag}_hedge_ratio_scatter.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(curve.index, curve.values * 100, lw=2, color=C_UN)
    ax.axvline(1.0, color="grey", ls="--", lw=0.8, label="100% hedge")
    ax.axvline(opt["h_star"], color="black", lw=0.8, label=f"h* = {opt['h_star']:.2f}")
    ax.set_xlabel("Hedge ratio"); ax.set_ylabel("Variance reduction, %")
    ax.set_title(f"{tag}: variance reduction by hedge ratio"); ax.legend(frameon=False)
    p = OUT / f"{tag}_ratio_curve.png"; fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)
    return paths


def run(commodity: str, panel: pd.DataFrame | None = None, sacas: float = 10_000,
        horizon_days: int = 90, plot: bool = True, futures: str = "v2") -> dict:
    """futures="v2" uses roll-adjusted futures when the panel has `usc_adj`; "v1" ignores it."""
    if panel is None:
        panel = pd.read_csv(OUT / f"basis_{commodity}_daily.csv", index_col=0, parse_dates=True)
    raw_panel = panel
    if futures == "v1":
        panel = panel.drop(columns=["usc_adj"], errors="ignore")
    panel = prepare_panel(panel, commodity)
    res = simulate(panel, commodity, sacas, horizon_days)
    opt = optimal_hedge_ratio(res)
    summ = summary(res)
    curve = ratio_curve(res, sacas)
    oos = out_of_sample(panel, commodity, sacas=sacas)
    roll = roll_robustness(panel, commodity, sacas)
    ill = _illiquid_days(commodity)
    liq = liquidity_check(res, ill) if ill is not None else None
    versions = compare_versions(commodity, raw_panel, sacas) if "usc_adj" in raw_panel.columns else None
    basis_share = res["d_basis"].var() / res["d_spot"].var()
    headline = (f"{commodity}: a 1:1 futures + FX hedge cut the variance of the 90-day result by "
                f"{summ.loc['hedge_fut_fx', 'variance_reduction']:.0%} "
                f"(futures only, FX left open: {summ.loc['hedge_futures', 'variance_reduction']:.0%}). "
                f"What is left is basis risk. Minimum-variance ratio h* = {opt['h_star']:.2f}.")
    if plot:
        plot_all(res, curve, opt, commodity)
        OUT.mkdir(exist_ok=True)
        res.to_csv(OUT / f"{commodity}_hedge_windows.csv")
        summ.to_csv(OUT / f"{commodity}_hedge_summary.csv")
        if versions is not None:
            versions.to_csv(OUT / f"{commodity}_hedge_v1_vs_v2.csv")
    return {"results": res, "summary": summ, "optimal": opt, "curve": curve,
            "out_of_sample": oos, "roll_check": roll,
            "liquidity_check": liq, "versions": versions, "basis_var_share": basis_share, "headline": headline}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", choices=list(COMMODITIES), default="coffee")
    ap.add_argument("--sacas", type=float, default=10_000)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--panel", help="CSV with CEPEA spot, futures (US cents) and PTAX; "
                                    "default outputs/basis_<commodity>_daily.csv from basis.py")
    a = ap.parse_args()
    panel = pd.read_csv(a.panel, index_col=0, parse_dates=True) if a.panel else None
    out = run(a.commodity, panel=panel, sacas=a.sacas, horizon_days=a.days)
    pd.set_option("display.float_format", "{:,.2f}".format)
    print(out["summary"]); print(out["optimal"]); print(out["out_of_sample"]); print(out["roll_check"])
    print(out["liquidity_check"]); print(out["versions"])
    print(f"contracts used: {out['results'].attrs['contracts']} "
          f"(exact {out['results'].attrs['contracts_exact']:.2f})")
    print(out["headline"])
