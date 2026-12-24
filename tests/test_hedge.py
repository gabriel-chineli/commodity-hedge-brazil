"""Hedge P&L by leg, notional, scaling, exit date and the hedge-ratio statistics (ddof)."""
import numpy as np
import pandas as pd
import pytest

from src.config import COMMODITIES
from src.hedge import optimal_hedge_ratio, prepare_panel, simulate, variance_reduction
from src.pricing import contracts_for


def panel(commodity="coffee", n=400, seed=0, basis=0.0, fx_const=False, fut_const=False):
    """Synthetic daily panel on business days. spot = futures in BRL * (1 + basis)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    fut = 200 * np.exp(np.cumsum(rng.normal(0, 0.02, n))) if not fut_const else np.full(n, 200.0)
    fx = 5 * np.exp(np.cumsum(rng.normal(0, 0.01, n))) if not fx_const else np.full(n, 5.0)
    k = COMMODITIES[commodity]["to_usd_per_bag"]
    spot = fut * k * fx * (1 + basis)
    return prepare_panel(pd.DataFrame({"cepea": spot, "usc": fut, "usdbrl": fx}, index=idx), commodity)


def test_exit_is_last_trading_day_within_90_days():
    p = panel()
    r = simulate(p, "coffee")
    for t, row in r.head(50).iterrows():
        ends = p.index[p.index <= t + pd.Timedelta(days=90)]
        assert row["end_date"] == ends[-1]
    assert (r["end_date"] <= r.index + pd.Timedelta(days=90)).all()
    assert r.index.max() + pd.Timedelta(days=90) <= p.index[-1]


def test_unhedged_leg():
    p = panel()
    r = simulate(p, "coffee", sacas=10_000)
    end = p.loc[r["end_date"], "spot_brl"].values
    assert np.allclose(r["unhedged"], 10_000 * (end - r["spot_start"]))
    assert np.allclose(r["notional_brl"], 10_000 * r["spot_start"])
    assert np.allclose(r["unhedged_pct"], r["unhedged"] / r["notional_brl"])


def test_futures_leg_in_usd_at_exit_ptax():
    p = panel()
    r = simulate(p, "coffee", sacas=10_000)
    n, size = r.attrs["contracts"], COMMODITIES["coffee"]["contract_size"]
    f0 = p.loc[r.index, "fut_adj"].values
    f1 = p.loc[r["end_date"], "fut_adj"].values
    ptax1 = p.loc[r["end_date"], "ptax"].values
    fut_pnl_brl = -n * size * (f1 - f0) / 100 * ptax1      # short n contracts, cents -> USD -> BRL
    assert np.allclose(r["hedge_futures"] - r["unhedged"], fut_pnl_brl)


def test_fx_leg_notional_follows_whole_contracts():
    """Futures flat, dollar moves: the FX leg is short the USD notional of the n contracts."""
    p = panel(fut_const=True)
    r = simulate(p, "coffee", sacas=10_000)
    n, size = r.attrs["contracts"], COMMODITIES["coffee"]["contract_size"]
    usd_notional = n * size * 200.0 / 100                  # 35 contracts * 37,500 lb * 2.00 USD/lb
    d_ptax = p.loc[r["end_date"], "ptax"].values - p.loc[r.index, "ptax"].values
    assert np.allclose(r["hedge_fut_fx"] - r["unhedged"], -usd_notional * d_ptax)
    assert usd_notional == pytest.approx(2_625_000)


def test_zero_basis_exact_hedge_is_perfect():
    p = panel(basis=0.0)
    r = simulate(p, "coffee")
    assert np.allclose(r["hedge_fut_fx_exact"], 0, atol=1e-6)
    assert np.allclose(r["d_basis"], 0, atol=1e-9)


def test_constant_basis_percentage_leaves_residual():
    """CEPEA = 80% of futures: a 1:1 hedge over-hedges by 25%, h* should come out ~0.8."""
    p = panel(basis=-0.2)
    r = simulate(p, "coffee")
    assert optimal_hedge_ratio(r)["h_star"] == pytest.approx(0.8, abs=1e-6)
    assert not np.allclose(r["hedge_fut_fx_exact"], 0)


@pytest.mark.parametrize("commodity", ["coffee", "soy"])
def test_results_scale_with_position(commodity):
    p = panel(commodity)
    a = simulate(p, commodity, sacas=10_000)
    b = simulate(p, commodity, sacas=40_000)
    for col in ("unhedged", "hedge_fut_fx_exact"):
        assert np.allclose(b[col], 4 * a[col])
        assert np.allclose(b[col + "_pct"], a[col + "_pct"])
    assert np.allclose(b["notional_brl"], 4 * a["notional_brl"])
    assert b.attrs["contracts_exact"] == pytest.approx(4 * a.attrs["contracts_exact"])


def test_contract_override():
    p = panel()
    r35 = simulate(p, "coffee", n_contracts=35)
    r36 = simulate(p, "coffee", n_contracts=36)
    assert r35.attrs["contracts"] == 35 and r36.attrs["contracts"] == 36
    # the extra contract adds exactly 1/35 of the 35-contract futures P&L
    d35 = r35["hedge_futures"] - r35["unhedged"]
    d36 = r36["hedge_futures"] - r36["unhedged"]
    assert np.allclose(d36, d35 * 36 / 35)


def test_hedge_ratio_uses_sample_moments_on_both_sides():
    """h* = cov/var with ddof=1 in both. With 6 points a ddof mix would be off by 6/5."""
    y = pd.Series([0.01, -0.02, 0.03, 0.00, 0.05, -0.01])
    x = pd.Series([0.02, -0.01, 0.04, -0.02, 0.03, 0.00])
    res = pd.DataFrame({"d_spot_pct": y, "d_fut_brl_pct": x})
    h = optimal_hedge_ratio(res)["h_star"]
    assert h == pytest.approx(np.polyfit(x, y, 1)[0])
    assert h == pytest.approx(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
    assert h != pytest.approx(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=0))


def test_variance_reduction_at_h_star_equals_r2():
    p = panel(seed=3, basis=-0.1)
    rng = np.random.default_rng(1)
    p["spot_brl"] *= np.exp(rng.normal(0, 0.01, len(p)))   # some basis noise
    r = simulate(p, "coffee")
    opt = optimal_hedge_ratio(r)
    y, x = r["d_spot_pct"], r["d_fut_brl_pct"]
    assert 1 - (y - opt["h_star"] * x).var() / y.var() == pytest.approx(opt["r2"])


def test_variance_reduction_definition():
    r = pd.DataFrame({"unhedged_pct": [1.0, -1.0, 2.0, -2.0], "h_pct": [0.5, -0.5, 1.0, -1.0]})
    assert variance_reduction(r, "h") == pytest.approx(0.75)


def test_var_es_sign_and_order():
    from src.hedge import tail_risk
    x = pd.Series(np.linspace(-0.30, 0.30, 201))          # results from -30% to +30%
    res = pd.DataFrame({f"{c}_pct": x for c in ("unhedged", "hedge_futures", "hedge_fut_fx")})
    t = tail_risk(res)
    assert t.loc["unhedged", "var95_pct"] == pytest.approx(-x.quantile(0.05))   # positive loss
    assert t.loc["unhedged", "var95_pct"] == pytest.approx(0.27)
    assert t.loc["unhedged", "es95_pct"] >= t.loc["unhedged", "var95_pct"]
    assert t.loc["unhedged", "es95_pct"] == pytest.approx(-x[x <= x.quantile(0.05)].mean())


def test_by_year_groups_by_start_year():
    from src.hedge import by_year
    p = panel(seed=5, basis=-0.1)
    r = simulate(p, "coffee")
    y = by_year(r)
    assert y["windows"].sum() == len(r)
    first = r[r.index.year == y.index[0]]
    assert y.iloc[0]["vr_fut_fx"] == pytest.approx(variance_reduction(first, "hedge_fut_fx"))
