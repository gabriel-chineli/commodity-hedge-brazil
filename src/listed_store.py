"""Archive of every listed futures contract, built up by the daily robot.

Why: Yahoo only serves contracts that are still listed (KCH25.NYB answers "delisted"), and
contract-level history for expired months is paid data. The continuous KC=F / ZS=F series sits
in the expiring contract until its last trading day, so the hedge simulation has to rely on a
roll-adjusted approximation (rolls.py). Saving the full daily history of each listed contract
every day means that, once a contract expires, its prices stay here. In about a year this gives
a clean, contract-by-contract series to rerun the hedge in the contract a real hedger would hold.

Store: data/raw/listed_<commodity>.csv, long format (date, contract, open, high, low, close,
volume). Kept out of git like the other raw data; in GitHub Actions it lives in the private cache.

Run: python -m src.listed_store
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from .config import COMMODITIES
from .fetch import RAW, fetch_listed
from .forward import contract_tickers

COLS = ["open", "high", "low", "close", "volume"]


def store_path(commodity: str):
    return RAW / f"listed_{commodity}.csv"


def load(commodity: str) -> pd.DataFrame:
    p = store_path(commodity)
    if not p.exists():
        return pd.DataFrame(columns=["date", "contract", *COLS])
    return pd.read_csv(p, parse_dates=["date"])


def update(commodity: str) -> dict:
    """Pull the full daily history of every contract listed today (including the one expiring
    this month) and merge it into the store. Returns a small status dict."""
    # start a month back so the contract in its delivery month is captured before it disappears
    tickers = [tk for tk, _ in contract_tickers(commodity, today=date.today() - timedelta(days=31))]
    frames, missing = [], []
    for tk in tickers:
        try:
            df = fetch_listed(tk)
        except Exception:
            missing.append(tk)
            continue
        if df.empty:
            missing.append(tk)
            continue
        df = df.reset_index()
        df.insert(1, "contract", tk.split(".")[0])
        frames.append(df[["date", "contract", *COLS]])
    old = load(commodity)
    new = pd.concat([old, *frames], ignore_index=True) if frames else old
    new["date"] = pd.to_datetime(new["date"])
    new = new[new["date"].dt.dayofweek < 5]          # weekend rows were partial evening sessions
    new = (new.drop_duplicates(["date", "contract"], keep="last")
              .sort_values(["contract", "date"]).reset_index(drop=True))
    RAW.mkdir(parents=True, exist_ok=True)
    new.to_csv(store_path(commodity), index=False)
    return {"contracts_fetched": len(frames), "contracts_missing": missing,
            "contracts_in_store": int(new["contract"].nunique()), "rows": len(new),
            "last_date": str(new["date"].max().date()) if len(new) else None}


if __name__ == "__main__":
    for c in COMMODITIES:
        print(c, update(c))
