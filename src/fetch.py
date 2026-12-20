"""Download and clean raw series: continuous futures (Yahoo) and PTAX (BCB SGS series 1).

Owner: part 1 thread. Please don't edit; ask part 1 for changes.
Raw downloads are cached in data/raw/ as CSV so the analysis is reproducible
offline. Pass refresh=True to re-download. CEPEA loading lives in basis.py.

Public API (used by basis.py / hedge.py):
    fetch_futures(commodity_or_ticker) -> Series, US cents (USc/lb or USc/bu)
    fetch_ptax()                       -> Series, BRL per USD
    get_futures / get_ptax             -> aliases of the two above
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import requests

from .config import COMMODITIES, FX, START_DATE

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


def fetch_futures(commodity: str, start: str = START_DATE, refresh: bool = False) -> pd.Series:
    """Daily settle of the Yahoo continuous front month, in US cents.

    Accepts a commodity key ("coffee") or its ticker ("KC=F"). Uses Yahoo's plain
    JSON chart endpoint (yfinance needs extra cookie hosts).
    Known v1 limitation: Yahoo splices front contracts with no back-adjustment,
    so the series jumps on roll dates. See README.
    """
    commodity = _commodity_key(commodity)
    ticker = COMMODITIES[commodity]["yahoo_ticker"]
    path = _cache(f"futures_{commodity}")
    if path.exists() and not refresh:
        s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    else:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                         params={"period1": int(pd.Timestamp(DOWNLOAD_FROM).timestamp()),
                                 "period2": int(pd.Timestamp.now().timestamp()), "interval": "1d"},
                         headers=HEADERS, timeout=30)
        r.raise_for_status()
        res = r.json()["chart"]["result"][0]
        tz = res["meta"].get("exchangeTimezoneName", "America/New_York")
        idx = (pd.to_datetime(res["timestamp"], unit="s", utc=True)
               .tz_convert(tz).normalize().tz_localize(None))
        s = pd.Series(res["indicators"]["quote"][0]["close"], index=idx, dtype=float)
        s.index.name = "date"
        s.rename(f"{commodity}_usc").to_csv(path)
    s = s[~s.index.duplicated(keep="last")].dropna()
    s = s[s > 0]
    return s.loc[start:].rename(f"{commodity}_usc")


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


def load_all(refresh: bool = False) -> dict[str, pd.Series]:
    out = {c: fetch_futures(c, refresh=refresh) for c in COMMODITIES}
    out["usdbrl"] = fetch_ptax(refresh=refresh)
    return out


if __name__ == "__main__":
    for k, v in load_all(refresh=True).items():
        print(f"{k:8s} {v.index.min().date()} -> {v.index.max().date()}  n={len(v)}  last={v.iloc[-1]:.2f}")
