"""Download and clean raw series: continuous futures (Yahoo) and PTAX (BCB SGS series 1).

Raw downloads are cached in data/raw/ as CSV so the analysis is reproducible
offline. Pass refresh=True to re-download. CEPEA loading lives in basis.py.

Public API (used by basis.py / hedge.py):
    fetch_futures(commodity_or_ticker, adjusted=False) -> Series, US cents (USc/lb or USc/bu)
        adjusted=False: Yahoo front month as published (real price level; used for BRL prices, basis)
        adjusted=True : v2 roll-adjusted (additive back-adjustment, see rolls.py; used for hedge P&L)
    fetch_futures_v2(commodity)        -> DataFrame: OHLCV + close_adj, close_adj_ratio, roll_gap, illiquid
    fetch_listed(symbol)               -> DataFrame OHLCV of one listed contract (e.g. KCH27.NYB)
    fetch_ptax()                       -> Series, BRL per USD
    get_futures / get_ptax             -> aliases of the two above
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .config import COMMODITIES, FX, START_DATE
from . import rolls

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = RAW  # backwards-compatible name
HEADERS = {"User-Agent": "Mozilla/5.0 (commodity-hedge-brazil research script)"}
DOWNLOAD_FROM = "2014-06-01"  # a bit before START_DATE so returns/rolling windows have history


def _cache(name: str) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    return RAW / f"{name}.csv"


def _commodity_key(commodity_or_ticker: str) -> str:
    for k, cfg in COMMODITIES.items():
        if commodity_or_ticker in (k, cfg["yahoo_ticker"]):
            return k
    raise KeyError(f"unknown commodity or ticker: {commodity_or_ticker}")


def settled_mask(timestamps, tz: str) -> np.ndarray:
    """Which Yahoo daily bars are settled days. A finished bar is stamped 00:00 exchange time.
    While a session is open Yahoo appends a live bar stamped with the last trade time (dated
    Sunday for the Sunday-evening electronic session): a partial price, not a settle. Drop the
    last bar when it is live, and any weekend-dated bar."""
    local = pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(tz)
    midnight = np.asarray((local.hour == 0) & (local.minute == 0))
    not_last = np.arange(len(local)) < len(local) - 1
    return (midnight | not_last) & np.asarray(local.dayofweek < 5)


def _yahoo_chart(symbol: str, start: str = DOWNLOAD_FROM) -> pd.DataFrame:
    """Daily OHLCV from Yahoo's plain JSON chart endpoint (yfinance needs extra cookie hosts)."""
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                     params={"period1": int(pd.Timestamp(start).timestamp()),
                             "period2": int(pd.Timestamp.now().timestamp()), "interval": "1d"},
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    tz = res["meta"].get("exchangeTimezoneName", "America/New_York")
    idx = (pd.to_datetime(res["timestamp"], unit="s", utc=True)
           .tz_convert(tz).normalize().tz_localize(None))
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q.get(k) for k in ("open", "high", "low", "close", "volume")},
                      index=idx, dtype=float)
    df.index.name = "date"
    df = df[settled_mask(res["timestamp"], tz)]
    df = df[~df.index.duplicated(keep="last")]
    return df[df["close"] > 0].dropna(subset=["close"])


def fetch_futures_ohlcv(commodity: str, refresh: bool = False) -> pd.DataFrame:
    """Yahoo continuous front month, OHLCV, cached in data/raw/futures_<c>_ohlcv.csv."""
    commodity = _commodity_key(commodity)
    path = _cache(f"futures_{commodity}_ohlcv")
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = _yahoo_chart(COMMODITIES[commodity]["yahoo_ticker"])
    df.to_csv(path)
    df["close"].rename(f"{commodity}_usc").to_csv(_cache(f"futures_{commodity}"))  # v1 cache, kept in sync
    return df


def fetch_futures_v2(commodity: str, refresh: bool = False) -> pd.DataFrame:
    """OHLCV + roll-adjusted closes + switch gaps + illiquid flag (see rolls.py)."""
    commodity = _commodity_key(commodity)
    return rolls.build_v2(fetch_futures_ohlcv(commodity, refresh), commodity)[0]


def roll_table(commodity: str, refresh: bool = False) -> pd.DataFrame:
    commodity = _commodity_key(commodity)
    return rolls.build_v2(fetch_futures_ohlcv(commodity, refresh), commodity)[1]


def fetch_futures(commodity: str, start: str = START_DATE, refresh: bool = False,
                  adjusted: bool = False) -> pd.Series:
    """Daily settle of the Yahoo continuous front month, in US cents.

    adjusted=False returns Yahoo's series as published (true price level, jumps at rolls).
    adjusted=True returns the v2 additive back-adjusted series: same daily changes except
    on contract-switch days, where the calendar-spread gap is removed (see rolls.py).
    """
    commodity = _commodity_key(commodity)
    df = fetch_futures_v2(commodity, refresh)
    s = df["close_adj" if adjusted else "close"]
    return s.loc[start:].rename(f"{commodity}_usc{'_adj' if adjusted else ''}")


def fetch_listed(symbol: str, start: str = DOWNLOAD_FROM) -> pd.DataFrame:
    """One listed contract (only unexpired ones exist on Yahoo). Not cached."""
    return _yahoo_chart(symbol, start)


def fetch_ptax(start: str = START_DATE, refresh: bool = False) -> pd.Series:
    """PTAX selling rate, BRL per USD. SGS caps daily queries at 10 years, so we pull by year."""
    path = _cache("ptax")
    if path.exists() and not refresh:
        s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    else:
        frames = []
        for y in range(pd.Timestamp(DOWNLOAD_FROM).year, date.today().year + 1):
            url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{FX['sgs_series']}/dados"
            r = requests.get(url, params={"formato": "json", "dataInicial": f"01/01/{y}",
                                          "dataFinal": f"31/12/{y}"},
                             headers=HEADERS, timeout=30)
            r.raise_for_status()
            frames.append(pd.DataFrame(r.json()))
        df = pd.concat(frames, ignore_index=True)
        s = pd.Series(df["valor"].astype(float).values,
                      index=pd.to_datetime(df["data"], format="%d/%m/%Y"), name="usdbrl")
        s.index.name = "date"
        s.to_csv(path)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.loc[start:].rename("usdbrl")


get_futures = fetch_futures
get_ptax = fetch_ptax


def load_all(refresh: bool = False, adjusted: bool = False) -> dict[str, pd.Series]:
    out = {c: fetch_futures(c, refresh=refresh, adjusted=adjusted) for c in COMMODITIES}
    out["usdbrl"] = fetch_ptax(refresh=refresh)
    return out


if __name__ == "__main__":
    for k, v in load_all(refresh=True).items():
        print(f"{k:8s} {v.index.min().date()} -> {v.index.max().date()}  n={len(v)}  last={v.iloc[-1]:.2f}")
