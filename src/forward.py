"""Risk ahead: today's futures curve and the 90-day result distribution for a purchase made today.

This is NOT a price forecast. Two forward-looking views, refreshed every day:

1. Futures curve. Price of each listed ICE KC / CBOT ZS contract (Yahoo per-contract
   tickers, e.g. KCH27.NYB, ZSF27.CBT), converted to BRL/saca at today's PTAX. It is the
   price at which a buyer can lock each delivery month today, i.e. the market's own
   "projection". FX forward points are ignored (spot PTAX), same as hedge.py.

2. Forward risk, volatility-scaled historical simulation:
   - 90-day result of the configured position (coffee 10,000 sacas, soy 1,000,000) bought today: every historical 63-trading-day window
     since 2015 of (futures USD, PTAX, CEPEA) log changes is applied to today's prices,
     demeaned (zero drift) and rescaled by one common factor = today's EWMA vol
     (lambda 0.94, mean-reverting to the long-run vol with a 3-month half-life) over the
     vol when that window started. Same three strategies as hedge.py.
   - 24-month price band (fan) for the BRL exchange price: filtered historical simulation,
     10,000 paths of 5-day blocks of EWMA-standardised daily shocks.

Limitations: past shocks bound the shape of future ones; no forward points. Roll splices
in the Yahoo continuous series are removed with the v2 roll-adjusted series when present
(usc_adj_ratio from rolls.py), else by dropping flagged days (v1).

Run: python -m src.forward
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests

from .config import COMMODITIES
from .i18n import LANGS, SUFFIX, TITLES, num, number_axis, picker
from .pricing import contracts_for, roll_jump_candidates

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
BLUE, RED, GREY = "#257de0", "#d62728", "#8a8a8a"
HEADERS = {"User-Agent": "Mozilla/5.0 (commodity-hedge-brazil research script)"}

# Yahoo per-contract tickers: <root><month code><yy>.<exchange suffix>
CURVE = {
    "coffee": {"root": "KC", "suffix": "NYB", "months": "HKNUZ"},
    "soy":    {"root": "ZS", "suffix": "CBT", "months": "FHKNQUX"},
}
MONTH_CODE = dict(zip("FGHJKMNQUVXZ", range(1, 13)))

LAMBDA = 0.94          # RiskMetrics EWMA
HALF_LIFE = 63         # trading days for vol to revert halfway to long run
BLOCK = 5              # bootstrap block, trading days
H90 = 63               # 90 calendar days ~ 63 trading days
H_FAN = 504            # 24 months
N_SIMS = 10_000


# ---------------- futures curve ----------------
def contract_tickers(commodity: str, today: date | None = None, months_ahead: int = 30) -> list[tuple[str, pd.Timestamp]]:
    cfg, today = CURVE[commodity], today or date.today()
    out = []
    for k in range(months_ahead + 1):
        m0 = today.month - 1 + k
        y, m = today.year + m0 // 12, m0 % 12 + 1
        code = next((c for c, n in MONTH_CODE.items() if n == m), None)
        if code in cfg["months"]:
            out.append((f"{cfg['root']}{code}{y % 100:02d}.{cfg['suffix']}", pd.Timestamp(y, m, 1)))
    return out


def _last_quote(ticker: str) -> dict | None:
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                     params={"range": "10d", "interval": "1d"}, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return None
    res = (r.json().get("chart") or {}).get("result")
    if not res:
        return None
    q = res[0]["indicators"]["quote"][0]
    closes = [(t, c, v) for t, c, v in zip(res[0].get("timestamp") or [], q.get("close") or [],
                                            q.get("volume") or []) if c]
    if not closes:
        return None
    t, c, v = closes[-1]
    return {"ticker": ticker, "date": pd.to_datetime(t, unit="s").normalize(), "usc": float(c),
            "volume": int(v or 0)}


def futures_curve(commodity: str, usdbrl: float) -> pd.DataFrame:
    rows = []
    for tk, month in contract_tickers(commodity):
        q = _last_quote(tk)
        if q and q["date"] >= pd.Timestamp.today().normalize() - pd.Timedelta(days=10):
            rows.append({**q, "delivery": month})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # the current delivery month is in its notice period / expiring: not a hedging vehicle
    df = df[df["delivery"] > pd.Timestamp.today().normalize().replace(day=1)]
    k = COMMODITIES[commodity]["to_usd_per_bag"]
    df["brl_bag"] = df["usc"] * k * usdbrl
    return df.reset_index(drop=True)


# ---------------- simulation ----------------
def _ewma_vol(r: pd.DataFrame) -> pd.DataFrame:
    """sigma_t used to standardise r_t: EWMA of r^2 up to t-1 (no look-ahead)."""
    lr = (r ** 2).mean()
    seeded = pd.concat([lr.to_frame().T, r ** 2])            # start the EWMA at the long-run variance
    var = seeded.ewm(alpha=1 - LAMBDA, adjust=False).mean().iloc[:-1]
    var.index = r.index
    return np.sqrt(var.clip(lower=lr * 0.05, axis=1))


def _futures_fx_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Daily log returns of futures (USD) and PTAX without fake roll moves.
    v2 (rolls.py): ratio roll-adjusted closes. v1 fallback: drop flagged roll-splice days."""
    r = prices[["r_cmd", "r_fx"]].copy()
    if "usc_adj_ratio" in prices:
        r["r_cmd"] = np.log(prices["usc_adj_ratio"]).diff()
        return r
    return r.drop(index=roll_jump_candidates(prices).index, errors="ignore")


def daily_returns(prices: pd.DataFrame, cepea: pd.Series | None) -> pd.DataFrame:
    """Joint daily log returns: futures USD (r_cmd), PTAX (r_fx), CEPEA physical (r_spot)."""
    r = _futures_fx_returns(prices)
    if cepea is not None:
        spot = cepea.reindex(prices.index.union(cepea.index)).ffill().reindex(prices.index)
        r["r_spot"] = np.log(spot).diff().reindex(r.index)
    return r.dropna()


def simulate_paths(r: pd.DataFrame, horizon: int, n: int = N_SIMS, seed: int = 7) -> np.ndarray:
    """(n, horizon, k) array of simulated daily log returns, zero drift, FHS + block bootstrap."""
    rng = np.random.default_rng(seed)
    vol = _ewma_vol(r)
    z = (r / vol).to_numpy()
    z = z - z.mean(axis=0)                               # zero drift
    var_now = (r ** 2).ewm(alpha=1 - LAMBDA, adjust=False).mean().iloc[-1].to_numpy()
    var_lr = (r ** 2).mean().to_numpy()
    h = np.arange(horizon)[:, None]
    sig = np.sqrt(var_lr + (var_now - var_lr) * 0.5 ** (h / HALF_LIFE))  # (horizon, k)
    n_blocks = -(-horizon // BLOCK)
    starts = rng.integers(0, len(z) - BLOCK, size=(n, n_blocks))
    idx = (starts[:, :, None] + np.arange(BLOCK)).reshape(n, -1)[:, :horizon]
    return z[idx] * sig[None, :, :]


def forward_risk(commodity: str, prices: pd.DataFrame, cepea: pd.Series, sacas: float | None = None,
                 hedge_ratio: float = 1.0) -> tuple[pd.DataFrame, dict]:
    """90-day P&L (BRL) of buying `sacas` today, mirroring hedge.simulate.

    Outcomes = every historical 63-trading-day window of (futures, PTAX, CEPEA) log changes,
    demeaned and rescaled by ONE common factor: today's vol of the BRL exchange price over
    that window's starting vol (with the 3-month mean reversion). A common factor keeps the
    joint behaviour of physical, futures and dollar intact, which is what drives hedge results.
    """
    c = COMMODITIES[commodity]
    sacas = sacas or c.get("sacas", 10_000)
    r = daily_returns(prices, cepea)
    cols = list(r.columns)
    cum = r.rolling(H90).sum().shift(-(H90 - 1)).dropna()           # window starting at t
    cum = cum - cum.mean()
    brl = r["r_cmd"] + r["r_fx"]
    sig_t = _ewma_vol(brl.to_frame()).iloc[:, 0].reindex(cum.index)
    var_now = float((brl ** 2).ewm(alpha=1 - LAMBDA, adjust=False).mean().iloc[-1])
    var_lr = float((brl ** 2).mean())
    h = np.arange(H90)
    sig_fwd = np.sqrt(np.mean(var_lr + (var_now - var_lr) * 0.5 ** (h / HALF_LIFE)))
    scale = (sig_fwd / sig_t).clip(upper=4.0).to_numpy()[:, None]
    g = dict(zip(cols, np.exp(cum.to_numpy() * scale).T))

    S0 = float(cepea.iloc[-1])
    usc0, fx0 = float(prices["usc"].iloc[-1]), float(prices["usdbrl"].iloc[-1])
    F0 = usc0 * c["to_usd_per_bag"] * fx0
    uscT, fxT = usc0 * g["r_cmd"], fx0 * g["r_fx"]
    ST, FT = S0 * g["r_spot"], uscT * c["to_usd_per_bag"] * fxT
    n_full = contracts_for(sacas, commodity)
    n_ct = round(hedge_ratio * n_full)                  # whole contracts; FX leg on their notional

    sims = pd.DataFrame({
        "unhedged": sacas * (ST - S0),
        "hedge_futures": sacas * (ST - S0) - n_ct * c["contract_size"] * (uscT - usc0) / 100 * fxT,
        "hedge_fut_fx": sacas * (ST - S0) - n_ct / n_full * sacas * (FT - F0),
    }, index=cum.index)
    stats = {}
    for col in sims:
        s = sims[col]
        q5 = s.quantile(0.05)
        stats[col] = {"std_brl": s.std(), "p5_brl": q5, "p95_brl": s.quantile(0.95),
                      "cvar5_brl": s[s <= q5].mean(),
                      "variance_reduction": 1 - s.var() / sims["unhedged"].var()}
    ann = lambda v: round(float(np.sqrt(252 * v)), 4)
    meta = {"spot_brl_bag": S0, "fut_brl_bag": F0, "usc": usc0, "usdbrl": fx0,
            "contracts": n_ct, "sacas": sacas, "notional_brl": S0 * sacas, "n_scenarios": len(sims),
            "spot_date": str(cepea.index[-1].date()), "fut_date": str(prices.index[-1].date()),
            "vol_brl_now_ann": ann(var_now), "vol_brl_longrun_ann": ann(var_lr)}
    return sims, {"stats": stats, **meta}


def price_fan(prices: pd.DataFrame, horizon: int = H_FAN, qs=(0.05, 0.25, 0.5, 0.75, 0.95)) -> pd.DataFrame:
    """Percentiles of the BRL/saca exchange price (futures x PTAX) over the next `horizon` days."""
    r = _futures_fx_returns(prices).dropna()
    paths = simulate_paths(r, horizon).sum(axis=2).cumsum(axis=1)     # BRL log return path
    p0 = float(prices["brl_bag"].iloc[-1])
    lvl = p0 * np.exp(np.quantile(paths, qs, axis=0)).T
    days = pd.bdate_range(prices.index[-1] + pd.Timedelta(days=1), periods=horizon)
    return pd.DataFrame(lvl, index=days, columns=[f"p{int(q * 100)}" for q in qs])


def prices_for(commodity: str, ptax: pd.Series) -> pd.DataFrame:
    """pricing.build_prices with the v2 roll-adjusted series when fetch.py offers it."""
    from . import fetch
    from .pricing import build_prices
    fut = fetch.fetch_futures(commodity)
    if hasattr(fetch, "fetch_futures_v2"):
        return build_prices(commodity, fut, ptax, fetch.fetch_futures_v2(commodity))
    return build_prices(commodity, fut, ptax)


# ---------------- charts ----------------
def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(True, color="#e6e6e6", lw=0.6); ax.set_axisbelow(True)


def plot_outlook(commodity: str, prices: pd.DataFrame, curve: pd.DataFrame, fan: pd.DataFrame, lang: str) -> Path:
    L = picker(lang)
    fig, ax = plt.subplots(figsize=(10, 4.6))
    hist = prices["brl_bag"].loc[prices.index[-1] - pd.DateOffset(years=3):]
    ax.plot(hist.index, hist, color=GREY, lw=1.1, label=L("ICE/CBOT front month in BRL (history)", "Primeiro vencimento ICE/CBOT em reais (histórico)"))
    ax.fill_between(fan.index, fan["p5"], fan["p95"], color=BLUE, alpha=0.12, lw=0, label=L("90% range (simulated)", "Faixa de 90% (simulada)"))
    ax.fill_between(fan.index, fan["p25"], fan["p75"], color=BLUE, alpha=0.22, lw=0, label=L("50% range", "Faixa de 50%"))
    if not curve.empty:
        x = curve["delivery"] + pd.Timedelta(days=14)
        ax.plot(x, curve["brl_bag"], color=RED, marker="o", ms=4, lw=1.4,
                label=L("Futures curve today (BRL at spot PTAX)", "Curva de futuros hoje (em reais, PTAX à vista)"))
    number_axis(ax.yaxis, ",.0f", lang)
    ax.set_title(TITLES[lang][commodity] + L(": price today, futures curve and 24-month risk band (BRL per saca)",
                                             ": preço hoje, curva de futuros e faixa de risco de 24 meses (R$ por saca)"),
                 loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=9, loc="upper left"); _style(ax)
    p = OUT / f"forward_{commodity}_outlook{SUFFIX[lang]}.png"
    fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig)
    return p


def plot_pnl(commodity: str, sims: pd.DataFrame, meta: dict, lang: str) -> Path:
    L = picker(lang)
    fig, ax = plt.subplots(figsize=(10, 4.2))
    lo, hi = np.percentile(sims["unhedged"], [0.5, 99.5]) / 1e6
    bins = np.linspace(lo, hi, 80)
    ax.hist(sims["unhedged"] / 1e6, bins=bins, color=BLUE, alpha=0.55, label=L("Unhedged", "Sem hedge"))
    ax.hist(sims["hedge_fut_fx"] / 1e6, bins=bins, color=RED, alpha=0.55, 
            label=L("Futures + dollar hedge, ", "Hedge de futuros + dólar, ") + f"{meta['contracts']} " + L("contracts", "contratos"))
    for col, colr in (("unhedged", BLUE), ("hedge_fut_fx", RED)):
        ax.axvline(meta["stats"][col]["p5_brl"] / 1e6, color=colr, lw=1, ls="--")
    size = num(meta["sacas"], ",.0f", lang)
    number_axis(ax.xaxis, "g", lang)
    ax.set_xlabel(L(f"90-day result for {size} sacas bought today, BRL million (dashed: 5% worst case)",
                    f"Resultado em 90 dias de {size} sacas compradas hoje, R$ milhões (tracejado: 5% piores casos)"))
    ax.set_yticks([])
    n = num(meta["n_scenarios"], ",", lang)
    ax.set_title(TITLES[lang][commodity] + L(
                     f": what the next 90 days could look like ({n} vol-scaled historical scenarios)",
                     f": como podem ser os próximos 90 dias ({n} cenários históricos ajustados à volatilidade)"),
                 loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=9); _style(ax)
    p = OUT / f"forward_{commodity}_pnl{SUFFIX[lang]}.png"
    fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig)
    return p


def run(commodity: str, prices: pd.DataFrame, cepea: pd.Series | None, plot: bool = True) -> dict:
    """prices = pricing.build_prices output; cepea = full CEPEA series (or None to skip P&L)."""
    fx_now = float(prices["usdbrl"].iloc[-1])
    curve = futures_curve(commodity, fx_now)
    fan = price_fan(prices)
    out = {"curve": curve, "fan": fan}
    if cepea is not None and len(cepea):
        sims, meta = forward_risk(commodity, prices, cepea)
        out.update(sims=sims, meta=meta)
    if plot:
        OUT.mkdir(exist_ok=True)
        curve.to_csv(OUT / f"forward_{commodity}_curve.csv", index=False)
        fan.iloc[::21].to_csv(OUT / f"forward_{commodity}_fan.csv")
        for lang in LANGS:
            plot_outlook(commodity, prices, curve, fan, lang)
        if "sims" in out:
            for lang in LANGS:
                plot_pnl(commodity, out["sims"], out["meta"], lang)
            pd.DataFrame(out["meta"]["stats"]).T.to_csv(OUT / f"forward_{commodity}_risk.csv")
    return out


def to_json(out: dict) -> dict:
    """Small JSON-able summary for the web page."""
    j = {"curve": [{"contract": r.ticker.split(".")[0], "delivery": r.delivery.strftime("%Y-%m"),
                    "usc": round(r.usc, 2), "brl_bag": round(r.brl_bag, 2), "volume": int(r.volume)}
                   for r in out["curve"].itertuples()] if not out["curve"].empty else [],
         "fan_12m": {k: round(float(v), 2) for k, v in out["fan"].iloc[min(251, len(out["fan"]) - 1)].items()}}
    if "meta" in out:
        m = out["meta"]
        j["risk90"] = {k: {kk: round(float(vv), 4 if kk == "variance_reduction" else 0) for kk, vv in v.items()}
                       for k, v in m["stats"].items()}
        j.update({k: m[k] for k in ("spot_brl_bag", "fut_brl_bag", "usdbrl", "contracts", "spot_date",
                                     "fut_date", "vol_brl_now_ann", "vol_brl_longrun_ann", "n_scenarios")})
    return j


if __name__ == "__main__":
    from .fetch import fetch_ptax
    from .cepea_live import load_full
    ptax = fetch_ptax()
    for c in COMMODITIES:
        try:
            cep = load_full(c)
        except FileNotFoundError:
            cep = None
        o = run(c, prices_for(c, ptax), cep)
        print(f"\n== {c}"); print(o["curve"][["ticker", "usc", "brl_bag", "volume"]].to_string())
        if "meta" in o:
            print(pd.DataFrame(o["meta"]["stats"]).T.round(3)); print(json.dumps({k: v for k, v in to_json(o).items() if k != "curve"}))
