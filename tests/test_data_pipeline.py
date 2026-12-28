"""Integrity checks, the backup merge, and the Yahoo live-bar filter."""
import numpy as np
import pandas as pd
import pytest

from src import integrity, persist
from src.fetch import settled_mask


def _issues(rep):
    return {i["check"]: i for i in rep["issues"]}


def test_clean_series_has_no_issues():
    s = pd.Series(np.linspace(100, 120, 400), index=pd.bdate_range("2024-01-01", periods=400))
    assert integrity.check_series(s, "futures")["issues"] == []


def test_series_problems_are_flagged():
    idx = list(pd.bdate_range("2024-01-01", periods=400))
    vals = list(np.linspace(100, 120, 400))
    idx.append(idx[-1]); vals.append(120.0)                     # duplicate date
    vals[10] = np.nan                                           # null
    vals[20] = -1.0                                             # non-positive
    vals[30] = vals[29] * 1.5                                   # +40% in a day
    idx[40] = idx[40] + pd.Timedelta(days=(5 - idx[40].dayofweek) % 7)  # a Saturday
    s = pd.Series(vals, index=pd.DatetimeIndex(idx))
    iss = _issues(integrity.check_series(s, "futures"))
    assert iss["nulls"]["severity"] == "error"
    assert iss["duplicate_dates"]["severity"] == "error"
    assert iss["non_positive"]["severity"] == "error"
    assert "large_moves" in iss and "weekend_dates" in iss


def test_scale_change_is_an_error():
    s = pd.Series([150.0] * 380 + [1.5] * 20, index=pd.bdate_range("2024-01-01", periods=400))
    assert _issues(integrity.check_series(s, "futures"))["scale_change"]["severity"] == "error"


def test_calendar_gap():
    idx = pd.bdate_range("2024-01-01", periods=60).delete(range(20, 30))
    s = pd.Series(100.0, index=idx)
    assert "calendar_gaps" in _issues(integrity.check_series(s, "ptax"))


def _listed(contracts, days=5):
    rows = [{"date": d.date().isoformat(), "contract": c, "close": 100.0 + i}
            for c in contracts for i, d in enumerate(pd.bdate_range("2026-01-05", periods=days))]
    return pd.DataFrame(rows)


def test_listed_archive_must_not_shrink():
    prev = integrity.check_listed(_listed(["KCH27", "KCK27"]), "listed_coffee")
    now = integrity.check_listed(_listed(["KCK27"]), "listed_coffee", prev)
    assert _issues(now)["archive_shrank"]["severity"] == "error"
    grown = integrity.check_listed(_listed(["KCH27", "KCK27", "KCN27"]), "listed_coffee", prev)
    assert "archive_shrank" not in _issues(grown)


def test_backup_restore_and_save_keep_the_union(tmp_path):
    raw, backup = tmp_path / "raw", tmp_path / "backup"
    (backup / "data").mkdir(parents=True); raw.mkdir()
    _listed(["KCH25", "KCK27"]).to_csv(backup / "data" / "listed_coffee.csv", index=False)  # expired KCH25 only here
    local = _listed(["KCK27"], days=7)
    local.loc[local["date"] == local["date"].iloc[0], "close"] = 999.0                       # local wins on same key
    local.to_csv(raw / "listed_coffee.csv", index=False)
    pd.DataFrame({"date": ["2026-01-05"], "x": [1]}).to_csv(backup / "data" / "ptax.csv", index=False)

    out = persist.restore(backup, raw)
    merged = pd.read_csv(raw / "listed_coffee.csv")
    assert set(merged["contract"]) == {"KCH25", "KCK27"}
    assert len(merged) == 5 + 7
    assert merged.query("contract == 'KCK27'")["close"].iloc[0] == 999.0
    assert out["ptax.csv"] == "copied from backup"                      # missing locally -> fallback

    assert persist.save(backup, raw)["listed_coffee.csv"]["rows"] == 12
    (raw / "listed_coffee.csv").write_text(_listed(["KCK27"], days=2).to_csv(index=False))  # cache lost
    man = persist.save(backup, raw)
    assert man["listed_coffee.csv"]["rows"] == 12                        # nothing lost in the backup
    assert (backup / "MANIFEST.json").exists()


def test_live_and_weekend_bars_are_dropped():
    tz = "America/New_York"
    settled = [pd.Timestamp(f"2026-12-{d} 00:00", tz=tz) for d in (16, 17, 18)]
    live_sunday = pd.Timestamp("2026-12-20 20:07", tz=tz)
    ts = [int(t.timestamp()) for t in settled + [live_sunday]]
    assert settled_mask(ts, tz).tolist() == [True, True, True, False]
    live_weekday = pd.Timestamp("2026-12-21 06:30", tz=tz)
    ts = [int(t.timestamp()) for t in settled + [live_weekday]]
    assert settled_mask(ts, tz).tolist() == [True, True, True, False]
    assert settled_mask(ts[:3], tz).all()


@pytest.mark.parametrize("lag,kind,state", [(1, "futures", "ok"), (2, "ptax", "ok"), (4, "cepea", "stale"),
                                            (8, "cftc", "ok")])
def test_stale_thresholds(lag, kind, state):
    import update
    assert ("stale" if lag > update.STALE_AFTER[kind] else "ok") == state


@pytest.mark.parametrize("source,last,run_day,lag", [
    ("futures_coffee", "2026-12-23", "2026-12-26", 2),   # Christmas is not a late day
    ("cepea_soy", "2026-12-23", "2026-12-26", 1),        # no indicator on 24 and 25 December
    ("cepea_coffee", "2026-12-30", "2027-01-05", 2),     # New Year week
    ("futures_soy", "2026-12-31", "2027-01-05", 2),
    ("ptax", "2027-02-05", "2027-02-10", 1),             # Carnival
    ("futures_coffee", "2026-11-25", "2026-11-28", 2),   # Thanksgiving
    ("ptax", "2026-12-14", "2026-12-18", 4),             # an ordinary week still counts every day
])
def test_holidays_do_not_make_a_source_late(source, last, run_day, lag):
    from src.calendars import business_days_behind
    assert business_days_behind(source, last, run_day) == lag


def test_us_holidays_2026():
    from src.calendars import us_holidays
    assert {str(d.date()) for d in us_holidays(2026)} == {
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
        "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"}
