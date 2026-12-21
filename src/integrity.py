"""Data integrity checks, run by the daily robot after every refresh.

Each data set gets the same questions: are there missing values, duplicated dates, weekend
dates (partial evening sessions), holes in the calendar, prices that are zero or negative,
one-day moves too big to be real, or a sudden change of scale (cents vs dollars, a different
unit). Continuous futures also get a roll check: the gap between contracts on switch days.

Severity:
    error  the data is wrong and the analysis should not trust it (nulls, duplicates,
           non-positive prices, change of scale, an archive that shrank)
    warn   worth a look but can be real (a frost-day jump, a long holiday gap, a large roll)

Run: python -m src.integrity   (prints the report for the files in data/raw/)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import COMMODITIES
from .fetch import DOWNLOAD_FROM, RAW, ROOT

# thresholds: (max calendar-day gap, max abs one-day log move)
LIMITS = {
    "futures": (7, 0.15),     # ICE/CBOT: Christmas + weekend = 4 days; daily limit moves ~10%
    "ptax": (7, 0.10),        # USD/BRL: biggest day since 2015 ~6%
    "cepea": (10, 0.20),      # CEPEA indicator: Carnival week + weekend
    "listed": (10, 0.20),     # back months trade thinly, Yahoo often repeats or skips days
}
SCALE_BAND = (1 / 3, 3.0)     # median of last 20 days vs prior year: outside = unit/scale change
ROLL_GAP_WARN = 0.08          # roll gap larger than 8% of price


def _issue(check: str, severity: str, count: int, detail: str = "") -> dict:
    return {"check": check, "severity": severity, "count": int(count), "detail": detail}


def _dates(idx) -> str:
    idx = list(idx)
    head = ", ".join(str(pd.Timestamp(d).date()) for d in idx[:3])
    return head + (f" (+{len(idx) - 3} more)" if len(idx) > 3 else "")


def check_series(s: pd.Series, kind: str, name: str | None = None) -> dict:
    """Checks for one daily price series indexed by date."""
    max_gap, max_move = LIMITS[kind]
    s = s.copy()
    s.index = pd.to_datetime(s.index)
    issues = []
    nulls = s.isna()
    if nulls.any():
        issues.append(_issue("nulls", "error", nulls.sum(), _dates(s.index[nulls])))
    dup = s.index.duplicated(keep=False)
    if dup.any():
        issues.append(_issue("duplicate_dates", "error", dup.sum() // 2 or 1, _dates(s.index[dup])))
    s = s.dropna()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    nonpos = s <= 0
    if nonpos.any():
        issues.append(_issue("non_positive", "error", nonpos.sum(), _dates(s.index[nonpos])))
    wk = s.index.dayofweek >= 5
    if wk.any():
        issues.append(_issue("weekend_dates", "warn", wk.sum(), _dates(s.index[wk])))
    if len(s) > 1:
        gaps = pd.Series(s.index[1:] - s.index[:-1], index=s.index[1:]).dt.days
        big = gaps[gaps > max_gap]
        if len(big):
            issues.append(_issue("calendar_gaps", "warn", len(big),
                                 "; ".join(f"{d.date()} after {g} days" for d, g in big.tail(3).items())))
        pos = s[s > 0]
        r = np.log(pos).diff().abs()
        jumps = r[r > max_move]
        if len(jumps):
            issues.append(_issue("large_moves", "warn", len(jumps),
                                 "; ".join(f"{d.date()} {v:+.0%}" for d, v in jumps.tail(3).items())))
        if len(pos) > 270:
            recent, prior = pos.iloc[-20:].median(), pos.iloc[-270:-20].median()
            ratio = recent / prior
            if not SCALE_BAND[0] <= ratio <= SCALE_BAND[1]:
                issues.append(_issue("scale_change", "error", 1,
                                     f"last 20 days median is {ratio:.2f}x the prior year"))
    return {"name": name or s.name, "rows": int(len(s)),
            "first": str(s.index[0].date()) if len(s) else None,
            "last": str(s.index[-1].date()) if len(s) else None, "issues": issues}


def check_rolls(rolls: pd.DataFrame, name: str) -> dict:
    """Contract discontinuity on Yahoo's continuous series (rolls.py output)."""
    gap = rolls["roll_gap_pct"].abs()
    big = rolls[gap > ROLL_GAP_WARN]
    issues = []
    if len(big):
        issues.append(_issue("large_roll_gaps", "warn", len(big),
                             "; ".join(f"{r.price_switch} {r.roll_gap_pct:+.1%}" for r in big.tail(3).itertuples())))
    return {"name": name, "rows": int(len(rolls)), "first": str(rolls["price_switch"].iloc[0]) if len(rolls) else None,
            "last": str(rolls["price_switch"].iloc[-1]) if len(rolls) else None,
            "max_abs_gap_pct": round(float(gap.max()), 4) if len(rolls) else None, "issues": issues}


def check_listed(df: pd.DataFrame, name: str, previous: dict | None = None) -> dict:
    """Long-format archive of listed contracts. `previous` = this check's last result
    (rows, contracts): the archive must never lose rows or contracts."""
    issues = []
    if df.empty:
        return {"name": name, "rows": 0, "contracts": 0, "first": None, "last": None,
                "issues": [_issue("empty", "error", 1, "no rows")]}
    d = pd.to_datetime(df["date"])
    nulls = df["close"].isna()
    if nulls.any():
        issues.append(_issue("nulls", "error", nulls.sum()))
    dup = df.duplicated(["date", "contract"], keep=False)
    if dup.any():
        issues.append(_issue("duplicate_rows", "error", dup.sum() // 2 or 1))
    nonpos = df["close"] <= 0
    if nonpos.any():
        issues.append(_issue("non_positive", "error", nonpos.sum()))
    wk = d.dt.dayofweek >= 5
    if wk.any():
        issues.append(_issue("weekend_dates", "warn", wk.sum(), _dates(d[wk].unique())))
    moves = (df.assign(date=d).sort_values(["contract", "date"]).groupby("contract")["close"]
               .apply(lambda c: np.log(c[c > 0]).diff().abs()))
    big = moves[moves > LIMITS["listed"][1]]
    if len(big):
        issues.append(_issue("large_moves", "warn", len(big), ", ".join(sorted({k[0] for k in big.index})[:5])))
    contracts = sorted(df["contract"].unique())
    if previous:
        lost = sorted(set(previous.get("contract_list", [])) - set(contracts))
        if lost or len(df) < previous.get("rows", 0):
            issues.append(_issue("archive_shrank", "error", len(lost) or 1,
                                 f"rows {previous.get('rows')} -> {len(df)}; lost {lost}"))
    return {"name": name, "rows": int(len(df)), "contracts": len(contracts), "contract_list": contracts,
            "first": str(d.min().date()), "last": str(d.max().date()), "issues": issues}


def run(previous: dict | None = None) -> dict:
    """Check every raw file that exists. `previous` = last report (for the archive shrink test)."""
    prev = {r["name"]: r for r in (previous or {}).get("datasets", [])}
    out = []
    for c in COMMODITIES:
        p = RAW / f"futures_{c}_ohlcv.csv"
        if p.exists():
            out.append(check_series(pd.read_csv(p, index_col=0, parse_dates=True)["close"], "futures",
                                    f"futures_{c}"))
        p = ROOT / "outputs" / f"rolls_{c}.csv"
        if p.exists():
            out.append(check_rolls(pd.read_csv(p), f"rolls_{c}"))
        p = RAW / f"listed_{c}.csv"
        if p.exists():
            out.append(check_listed(pd.read_csv(p), f"listed_{c}", prev.get(f"listed_{c}")))
        try:
            from .cepea_live import load_full
            out.append(check_series(load_full(c).loc[DOWNLOAD_FROM:], "cepea", f"cepea_{c}"))
        except FileNotFoundError:
            pass
    p = RAW / "ptax.csv"
    if p.exists():
        out.append(check_series(pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0], "ptax", "ptax"))
    n_err = sum(i["severity"] == "error" for r in out for i in r["issues"])
    n_warn = sum(i["severity"] == "warn" for r in out for i in r["issues"])
    return {"errors": n_err, "warnings": n_warn, "datasets": out}


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, ensure_ascii=False))
