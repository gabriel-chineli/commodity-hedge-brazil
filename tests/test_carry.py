"""Carry (CDI financing, forward points) and margin-call cash path."""
import numpy as np
import pandas as pd
import pytest

from src import carry
from src.config import COMMODITIES
from src.hedge import prepare_panel, simulate


def _panel(fut, fx, basis=0.0, commodity="coffee"):
    idx = pd.bdate_range("2022-01-03", periods=len(fut))
    k = COMMODITIES[commodity]["to_usd_per_bag"]
    spot = np.asarray(fut) * k * np.asarray(fx) * (1 + basis)
    return prepare_panel(pd.DataFrame({"cepea": spot, "usc": fut, "usdbrl": fx}, index=idx), commodity)


def _rates(idx, cdi_day_pct=0.05, usd_pct=4.0):
    return pd.Series(cdi_day_pct, index=idx), pd.Series(usd_pct, index=idx)


def test_financing_compounds_cdi_over_business_days():
    p = _panel(np.full(200, 200.0), np.full(200, 5.0))
    r = simulate(p, "coffee")
    cdi, usd = _rates(p.index)
    c = carry.carry(r, p, cdi, usd)
    t, T = r.index[0], r["end_date"].iloc[0]
    bd = np.busday_count(t.date(), T.date())
    assert c["financing_pct"].iloc[0] == pytest.approx(-((1.0005) ** bd - 1))
    # flat prices: the only result left is carry
    assert c["unhedged_net_pct"].iloc[0] == pytest.approx(c["financing_pct"].iloc[0])


def test_forward_points_follow_interest_parity():
    p = _panel(np.full(200, 200.0), np.full(200, 5.0), basis=-0.2)   # CEPEA = 80% of futures
    r = simulate(p, "coffee")
    cdi, usd = _rates(p.index)
    c = carry.carry(r, p, cdi, usd).iloc[0]
    t, T = r.index[0], r["end_date"].iloc[0]
    i_brl = 1.0005 ** np.busday_count(t.date(), T.date()) - 1
    i_usd = 0.04 * (T - t).days / 360
    n, n_full = r.attrs["contracts"], r.attrs["contracts_exact"]
    notional_ratio = n / n_full / 0.8                                  # USD notional / position value
    assert c["usd_notional_vs_position"] == pytest.approx(notional_ratio)
    assert c["fwd_points_pct"] == pytest.approx(notional_ratio * ((1 + i_brl) / (1 + i_usd) - 1))
    assert c["hedge_fut_fx_net_pct"] == pytest.approx(r["hedge_fut_fx_pct"].iloc[0] - i_brl + c["fwd_points_pct"])


def test_equal_rates_give_no_forward_points():
    p = _panel(np.full(200, 200.0), np.full(200, 5.0))
    r = simulate(p, "coffee")
    # 0.02% a day over the window ~ same as usd simple rate: pick usd so that i_usd == i_brl for row 0
    t, T = r.index[0], r["end_date"].iloc[0]
    bd = np.busday_count(t.date(), T.date())
    i = 1.0002 ** bd - 1
    usd_pct = i / ((T - t).days / 360) * 100
    c = carry.carry(r.iloc[:1], p, *_rates(p.index, 0.02, usd_pct))
    assert c["fwd_points_pct"].iloc[0] == pytest.approx(0, abs=1e-12)


def test_margin_on_steady_rally_equals_final_loss():
    """Futures up 1 cent a day, dollar flat: the short loses every day, the worst point is the exit."""
    fut = 200 + np.arange(200, dtype=float)
    p = _panel(fut, np.full(200, 5.0))
    r = simulate(p, "coffee")
    m = carry.margin_path(r, p, "coffee")
    n, size = r.attrs["contracts"], COMMODITIES["coffee"]["contract_size"]
    t, T = r.index[0], r["end_date"].iloc[0]
    days = p.index.get_loc(T) - p.index.get_loc(t)
    assert m["max_draw_futures_brl"].iloc[0] == pytest.approx(n * size * days / 100 * 5.0)
    assert m["max_draw_fut_fx_brl"].iloc[0] == pytest.approx(m["max_draw_futures_brl"].iloc[0])


def test_margin_zero_when_prices_fall():
    fut = 400 - np.arange(200, dtype=float)
    fx = 5 - np.arange(200) * 0.001
    p = _panel(fut, fx)
    r = simulate(p, "coffee")
    m = carry.margin_path(r, p, "coffee")
    assert (m["max_draw_fut_fx_brl"] == 0).all()


def test_margin_peak_inside_window_counts():
    """Up then back down: the result at exit is ~0 but the cash call in the middle is not."""
    up = np.r_[np.linspace(200, 260, 30), np.linspace(260, 200, 30), np.full(140, 200.0)]
    p = _panel(up, np.full(200, 5.0))
    r = simulate(p, "coffee")
    m = carry.margin_path(r, p, "coffee").iloc[0]
    n, size = r.attrs["contracts"], COMMODITIES["coffee"]["contract_size"]
    assert m["max_draw_futures_brl"] == pytest.approx(n * size * 60 / 100 * 5.0)
    assert r["hedge_futures"].iloc[0] - r["unhedged"].iloc[0] == pytest.approx(0, abs=1e-6)
