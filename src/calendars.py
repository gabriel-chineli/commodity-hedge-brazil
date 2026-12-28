"""Market holidays, used only to decide whether a source is late (update.source_status).

US: CME / ICE US full closures. BR: national bank holidays plus 24 and 31 December, when CEPEA
publishes no indicator. Without this, two holidays in the same week (Christmas, New Year) make
every source look behind on the page although nothing is wrong.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from dateutil.easter import easter

US_SOURCES = ("futures", "usd_3m", "listed", "cftc")


def _nth_monday(year: int, month: int, n: int) -> pd.Timestamp:
    return pd.date_range(f"{year}-{month:02d}-01", periods=31, freq="W-MON")[n - 1]


def _observed(day: str) -> pd.Timestamp:
    """US rule: Saturday holidays are observed on Friday, Sunday ones on Monday."""
    d = pd.Timestamp(day)
    return d + pd.Timedelta(days={5: -1, 6: 1}.get(d.weekday(), 0))


def us_holidays(year: int) -> list[pd.Timestamp]:
    new_year = pd.Timestamp(f"{year}-01-01")
    days = [_nth_monday(year, 1, 3), _nth_monday(year, 2, 3),
            pd.Timestamp(easter(year)) - pd.Timedelta(days=2),
            pd.date_range(end=f"{year}-05-31", periods=1, freq="W-MON")[0],
            _observed(f"{year}-06-19"), _observed(f"{year}-07-04"), _nth_monday(year, 9, 1),
            pd.date_range(f"{year}-11-01", periods=4, freq="W-THU")[3], _observed(f"{year}-12-25")]
    if new_year.weekday() != 5:  # a Saturday New Year is not moved to 31 December
        days.append(_observed(f"{year}-01-01"))
    return days


def br_holidays(year: int) -> list[pd.Timestamp]:
    e = pd.Timestamp(easter(year))
    moving = [e + pd.Timedelta(days=n) for n in (-48, -47, -2, 60)]  # Carnival, Good Friday, Corpus Christi
    fixed = ["01-01", "04-21", "05-01", "09-07", "10-12", "11-02", "11-15", "11-20", "12-24", "12-25", "12-31"]
    return moving + [pd.Timestamp(f"{year}-{d}") for d in fixed]


def business_days_behind(source: str, last: str, run_day: str) -> int:
    """Trading days of the source's own market from its latest date to the run date."""
    fn = us_holidays if source.startswith(US_SOURCES) else br_holidays
    days = [d for y in range(int(last[:4]), int(run_day[:4]) + 1) for d in fn(y)]
    return int(np.busday_count(last, run_day, holidays=np.array(days, dtype="datetime64[D]")))
