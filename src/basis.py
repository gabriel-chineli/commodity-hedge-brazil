"""Part 2: basis = CEPEA physical price - exchange futures converted to BRL/saca.

Positive basis: Brazilian physical trades ABOVE the converted exchange price.

Physical series (manual download, see README):
    coffee: CEPEA/ESALQ arabica indicator, São Paulo (BRL per 60 kg saca)
    soy:    CEPEA/ESALQ soybean indicator, Paranaguá port (BRL per 60 kg saca)

Run from repo root:  python -m src.basis [coffee|soy]
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:                      # package import, or notebooks with src/ on path
    from .i18n import LANGS, MONTHS as MONTH_LABELS, SUFFIX, TITLES, number_axis, picker
except ImportError:
    from i18n import LANGS, MONTHS as MONTH_LABELS, SUFFIX, TITLES, number_axis, picker

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
BLUE, RED = "#257de0", "#d62728"  # project palette (same as plots.py)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

CEPEA = {
    "coffee": {"file": "cepea_cafe_arabica", "label": "CEPEA arabica (São Paulo)",
               "label_pt": "CEPEA arábica (São Paulo)"},
    "soy":    {"file": "cepea_soja_paranagua", "label": "CEPEA soy (Paranaguá)",
               "label_pt": "CEPEA soja (Paranaguá)"},
}
SHOCK_PT = {"2021 frost": "geada de 2021", "2022 crop failure": "quebra de safra de 2022"}
# Shock windows. GUESS on exact dates, tune after seeing the data:
#  coffee: frosts hit 20-30 Jul 2021; window covers the spike and the following months.
#  soy: Brazil/Argentina 2021/22 drought, harvest Jan-May 2022 + Ukraine war spike (Mar 2022).
SHOCKS = {
    "coffee": ("2021-07-01", "2021-12-31", "2021 frost"),
    "soy":    ("2022-01-01", "2022-06-30", "2022 crop failure"),
}


# ---------- loading ----------
def _find_file(commodity: str) -> Path:
    stem = CEPEA[commodity]["file"]
    for ext in (".xls", ".xlsx", ".csv"):
        p = RAW / f"{stem}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(f"Put the CEPEA download at {RAW}/{stem}.xls (see README)")


def load_cepea(commodity: str, path: str | Path | None = None) -> pd.Series:
    """CEPEA 'série histórica' download -> Series of BRL/saca ('À vista R$' column).

    CEPEA files carry title rows above the header and are sometimes HTML saved as .xls,
    so we try HTML first, then Excel, then CSV, and locate the 'Data' header row.
    """
    path = Path(path) if path else _find_file(commodity)
    raw_bytes = path.read_bytes()
    df = None
    if raw_bytes[:200].lstrip().lower().startswith((b"<", b"\xef\xbb\xbf<")):
        df = max(pd.read_html(io.BytesIO(raw_bytes), header=None, thousands=".", decimal=","), key=len)
    elif path.suffix == ".csv":
        df = pd.read_csv(path, header=None, sep=None, engine="python", dtype=str)
    else:
        # CEPEA .xls files trip xlrd's corruption check; the data itself is fine
        kw = {"engine_kwargs": {"ignore_workbook_corruption": True}} if path.suffix == ".xls" else {}
        df = pd.read_excel(path, header=None, dtype=str, **kw)
    first = df.iloc[:, 0].astype(str).str.strip().str.lower()
    hdr = df.index[first == "data"][0]
    cols = df.loc[hdr].astype(str).str.strip()
    body = df.loc[hdr + 1:]
    brl_idx = next(i for i, c in enumerate(cols) if "R$" in c)
    vals = body.iloc[:, brl_idx].astype(str).str.strip()
    # Brazilian format "1.234,56" -> 1234.56 ; plain "1234.56" left alone
    br = vals.str.contains(",")
    vals = vals.where(~br, vals.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    s = pd.Series(pd.to_numeric(vals, errors="coerce").values,
                  index=pd.to_datetime(body.iloc[:, 0], dayfirst=True, errors="coerce"),
                  name="cepea")
    s = s[s.index.notna()].dropna()
    return s[~s.index.duplicated(keep="last")].sort_index()


# ---------- analysis ----------
def compute_basis(cepea: pd.Series, prices: pd.DataFrame) -> pd.DataFrame:
    """Join CEPEA with part-1 prices (cols usc, usdbrl, brl_bag) on common dates.

    Inner join, no forward fill on prices, so holidays never create a fake basis.
    Timing caveat: CEPEA is a ~close-of-day physical average, ICE/CBOT settle later
    in the day, PTAX is fixed ~13h Brasília. Daily noise in basis partly comes from this.
    """
    extra = [c for c in ("usc_adj",) if c in prices]   # v2 roll-adjusted futures, passed on to hedge.py
    df = prices[["usc", "usdbrl", "brl_bag"] + extra].join(cepea.rename("cepea"), how="inner").dropna()
    df["basis"] = df["cepea"] - df["brl_bag"]
    df["basis_pct"] = df["basis"] / df["brl_bag"] * 100
    return df


def seasonality(df: pd.DataFrame, col: str = "basis") -> pd.DataFrame:
    """Mean and range of basis by calendar month (harvest effect)."""
    g = df[col].groupby(df.index.month)
    t = pd.DataFrame({"mean": g.mean(), "median": g.median(), "p10": g.quantile(.10),
                      "p90": g.quantile(.90), "min": g.min(), "max": g.max(), "n_days": g.size()})
    t.index = [MONTHS[m - 1] for m in t.index]
    return t.round(2)


def seasonality_detrended(df: pd.DataFrame, col: str = "basis_pct") -> pd.Series:
    """Month effect after removing each year's average basis, so one extreme year
    (e.g. 2021 coffee) doesn't drive the monthly pattern."""
    x = df[col] - df[col].groupby(df.index.year).transform("mean")
    s = x.groupby(df.index.month).mean()
    s.index = [MONTHS[m - 1] for m in s.index]
    return s.round(2)


def yearly(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(df.index.year)
    return pd.DataFrame({"basis_mean": g["basis"].mean(), "basis_std": g["basis"].std(),
                         "basis_pct_mean": g["basis_pct"].mean(),
                         "cepea_mean": g["cepea"].mean(), "futures_brl_mean": g["brl_bag"].mean()}).round(2)


def shock_window(df: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Basis in the shock window vs the 3 months before and vs the same calendar
    months in all other years ('normal')."""
    win = df.loc[start:end]
    other = df[df.index.month.isin(win.index.month.unique())].drop(win.index, errors="ignore")
    s0 = pd.Timestamp(start)
    pre = df.loc[s0 - pd.DateOffset(months=3): s0 - pd.Timedelta(days=1)]
    stats = lambda v: {"basis_mean": v["basis"].mean(), "basis_min": v["basis"].min(),
                       "basis_max": v["basis"].max(), "basis_std": v["basis"].std(),
                       "basis_pct_mean": v["basis_pct"].mean(),
                       "cepea_mean": v["cepea"].mean(), "futures_brl_mean": v["brl_bag"].mean(),
                       "n_days": len(v)}
    out = pd.DataFrame({"pre_3m": stats(pre), "shock": stats(win),
                        "same_months_other_years": stats(other)}).T
    out["z_vs_normal"] = (out["basis_pct_mean"] - other["basis_pct"].mean()) / other["basis_pct"].std()
    return out.round(2)


def physical_vs_futures_beta(df: pd.DataFrame, freq: str = "W-FRI") -> pd.Series:
    """Quick preview for part 3: weekly change in physical vs change in futures (BRL)."""
    w = df[["cepea", "brl_bag"]].resample(freq).last().diff().dropna()
    beta = w.cov().loc["cepea", "brl_bag"] / w["brl_bag"].var()
    return pd.Series({"beta_weekly": beta, "r2": w.corr().iloc[0, 1] ** 2}).round(3)


# ---------- charts ----------
def plot(commodity: str, df: pd.DataFrame, seas: pd.DataFrame):
    for lang in LANGS:
        _plot(commodity, df, seas, lang)


def _plot(commodity: str, df: pd.DataFrame, seas: pd.DataFrame, lang: str):
    s0, s1, label = SHOCKS[commodity]
    L, sfx, name = picker(lang), SUFFIX[lang], TITLES[lang][commodity]
    OUT.mkdir(exist_ok=True)
    fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    ax[0].plot(df.index, df["cepea"], lw=1, color=BLUE, label=CEPEA[commodity][L("label", "label_pt")])
    ax[0].plot(df.index, df["brl_bag"], lw=1, color=RED, label=L("Exchange futures in BRL", "Futuro da bolsa em reais"))
    ax[0].set_ylabel(L("BRL per 60 kg bag", "R$ por saca de 60 kg")); ax[0].legend(frameon=False)
    ax[1].plot(df.index, df["basis"], lw=.6, color="#999")
    ax[1].plot(df.index, df["basis"].rolling(21).mean(), lw=1.5, color=RED, label=L("1-month avg", "Média de 1 mês"))
    ax[1].axhline(0, color="k", lw=.5); ax[1].legend(frameon=False)
    ax[1].set_ylabel(L("Basis (BRL/bag)", "Diferencial (R$/saca)"))
    for a in ax:
        a.axvspan(pd.Timestamp(s0), pd.Timestamp(s1), color="#999999", alpha=.15)
        a.spines[["top", "right"]].set_visible(False)
        number_axis(a.yaxis, ",.0f", lang)
    ax[0].set_title(name + L(f": physical vs exchange and basis (shaded: {label})",
                             f": físico, bolsa e diferencial (área sombreada: {SHOCK_PT[label]})"))
    fig.tight_layout(); fig.savefig(OUT / f"basis_{commodity}_timeseries{sfx}.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4)); x = range(12)
    ax.fill_between(x, seas["p10"], seas["p90"], color=BLUE, alpha=.2,
                    label=L("p10–p90", "Faixa entre os percentis 10 e 90"))
    ax.plot(x, seas["mean"], marker="o", color=BLUE, label=L("mean", "Média"))
    ax.axhline(0, color="k", lw=.5); ax.set_xticks(list(x)); ax.set_xticklabels(MONTH_LABELS[lang])
    ax.set_ylabel(L("Basis (% of futures in BRL)", "Diferencial (% do futuro em reais)")); ax.legend(frameon=False, loc="upper left", ncol=2)
    number_axis(ax.yaxis, "g", lang)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + (hi - lo) * 0.14)              # room for the legend above the band
    ax.set_title(name + L(": basis by calendar month", ": diferencial por mês do ano"))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / f"basis_{commodity}_seasonality{sfx}.png", dpi=150); plt.close(fig)


def run(commodity: str, cepea: pd.Series, prices: pd.DataFrame, start: str = "2015-01-01") -> dict:
    df = compute_basis(cepea, prices).loc[start:]
    res = {"daily": df, "by_month": seasonality(df), "by_month_pct": seasonality(df, "basis_pct"),
           "month_effect_detrended_pct": seasonality_detrended(df), "by_year": yearly(df),
           "shock": shock_window(df, *SHOCKS[commodity][:2]), "beta": physical_vs_futures_beta(df)}
    OUT.mkdir(exist_ok=True)
    for k, v in res.items():
        v.to_csv(OUT / f"basis_{commodity}_{k}.csv")
    plot(commodity, df, res["by_month_pct"])  # % chart: comparable across price levels
    return res


if __name__ == "__main__":
    import sys
    from .config import START_DATE
    from .fetch import fetch_futures, fetch_futures_v2, fetch_ptax
    from .pricing import build_prices
    ptax = fetch_ptax()
    for c in (sys.argv[1:] or list(CEPEA)):
        prices = build_prices(c, fetch_futures(c), ptax, fetch_futures_v2(c))
        res = run(c, load_cepea(c), prices, START_DATE)
        print(f"\n===== {c} =====")
        for k in ("by_month_pct", "month_effect_detrended_pct", "by_year", "shock", "beta"):
            print(f"\n-- {k}\n{res[k]}")
