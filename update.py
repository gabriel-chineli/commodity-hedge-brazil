"""Daily refresh, end to end. Used by .github/workflows/daily.yml and runnable locally.

    python update.py            refresh data, rerun all parts, rebuild docs/ (the web page)
    python update.py --offline  rerun from cached data only (no downloads)

Steps (each one is isolated: a failing source never blocks the others):
  1. Futures (Yahoo chart API) and PTAX (Banco Central SGS 1), D-1.
  2. CEPEA D-1 from the official widget, appended to data/raw/cepea_<c>_store.csv.
     Every listed futures contract (full daily history) merged into data/raw/listed_<c>.csv,
     so expired contracts are kept once Yahoo drops them (src/listed_store.py).
  3. Part 1 (BRL per saca), rolls (v2, if present), part 2 (basis), part 3 (hedge), volume.
     Parts 2-3 need the CEPEA history: skipped, keeping the last published results,
     when fewer than MIN_CEPEA_DAYS are available.
  4. Risk ahead: futures curve, 90-day result distribution, 24-month band (src/forward.py).
  5. Integrity checks on every raw file (src/integrity.py) and a status per source: latest date,
     ok / stale / failed, and whether the page is showing older data because a source failed.
     Each run is appended to data/raw/run_log.csv (kept with the other archives), which is where
     "last successful update" comes from.
  6. docs/: copies charts to docs/img, writes docs/data/latest.json for the page and the one-page
     PDF summaries docs/one-pager-en.pdf / -pt.pdf from the same numbers.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from src import calendars, cepea_live, forward
from src.config import COMMODITIES, STUDY_END
from src.fetch import ROOT, load_all
from src.rounding import half_up

OUT, DOCS = ROOT / "outputs", ROOT / "docs"
MIN_CEPEA_DAYS = 1500
LOG: dict[str, str] = {}


def step(name):
    def wrap(fn):
        def run(*a, **k):
            try:
                res = fn(*a, **k)
                LOG.setdefault(name, "ok")
                return res
            except Exception as e:  # keep going, report at the end
                LOG[name] = f"FAILED: {type(e).__name__}: {e}"
                traceback.print_exc()
                return None
        return run
    return wrap


@step("futures_ptax")
def refresh_market(offline: bool):
    return load_all(refresh=not offline)


@step("cepea_widget")
def refresh_cepea():
    return {c: str(cepea_live.update_store(c).index[-1].date()) for c in COMMODITIES}


@step("listed_contracts")
def archive_listed():
    from src import listed_store
    return {c: listed_store.update(c) for c in COMMODITIES}


@step("integrity")
def integrity_checks():
    from src import integrity
    prev = None
    if (ROOT / "data" / "raw" / "integrity_last.json").exists():
        prev = json.loads((ROOT / "data" / "raw" / "integrity_last.json").read_text())
    rep = integrity.run(prev)
    (ROOT / "data" / "raw").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "raw" / "integrity_last.json").write_text(json.dumps(rep, indent=1))
    if rep["errors"]:
        raise ValueError(f"{rep['errors']} integrity error(s): see latest.json -> integrity")
    return rep


@step("part1")
def part1():
    subprocess.run([sys.executable, "run_part1.py"], cwd=ROOT, check=True, capture_output=True)


def _optional_module(name: str):
    if importlib.util.find_spec(f"src.{name}") is None:
        LOG[name] = f"skipped (src/{name}.py not present)"
        return
    subprocess.run([sys.executable, "-m", f"src.{name}"], cwd=ROOT, check=True, capture_output=True)


@step("rolls")
def rolls():
    _optional_module("rolls")


@step("basis_hedge")
def basis_hedge(prices: dict[str, pd.DataFrame], cepea: dict[str, pd.Series]):
    from src import basis, hedge
    from src.config import START_DATE
    out = {}
    for c in COMMODITIES:
        if c not in cepea:
            continue
        basis.run(c, cepea[c], prices[c], START_DATE)
        out[c] = hedge.run(c)["summary"]
    return out


@step("carry")
def carry_margin(cepea: dict, offline: bool):
    from src import carry
    if not offline:                       # CDI (SGS 12) and the 3-month T-bill (^IRX), once
        carry.fetch_cdi(refresh=True), carry.fetch_usd_rate(refresh=True)
    return {c: carry.run(c)["summary"] for c in COMMODITIES if c in cepea}


@step("volume")
def volume():
    _optional_module("volume")


@step("forward")
def risk_ahead(prices, cepea):
    return {c: forward.to_json(forward.run(c, prices[c], cepea.get(c))) for c in COMMODITIES}


def _csv(name):
    p = OUT / name
    return pd.read_csv(p, index_col=0) if p.exists() else None


# max business days between a source's latest date and the run date before it counts as stale
# (D-1 data = 1; holidays are not counted, see src/calendars.py). CFTC publishes Friday for the Tuesday before.
STALE_AFTER = {"futures": 2, "ptax": 2, "cepea": 2, "listed": 2, "cftc": 10}
# a source this many business days past its limit has stopped, not just hit a holiday: the run fails
OVERDUE_EXTRA = 3
RUN_LOG = ROOT / "data" / "raw" / "run_log.csv"


def _last_date(path: Path, col: str | None = None) -> str | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    d = pd.to_datetime(df[col] if col else df.iloc[:, 0], errors="coerce").max()
    return None if pd.isna(d) else str(d.date())


def source_status(run_day: str | None = None) -> dict:
    """Latest date and state of every source. state: ok | stale | failed (showing cached data)."""
    run_day = run_day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    raw = ROOT / "data" / "raw"
    src = {}
    for c in COMMODITIES:
        src[f"futures_{c}"] = ("futures", _last_date(raw / f"futures_{c}_ohlcv.csv"), "futures_ptax")
    src["ptax"] = ("ptax", _last_date(raw / "ptax.csv"), "futures_ptax")
    src["cdi"] = ("ptax", _last_date(raw / "cdi.csv"), "carry")
    src["usd_3m"] = ("ptax", _last_date(raw / "usd_3m.csv"), "carry")
    for kind, step_name in (("cepea", "cepea_widget"), ("listed", "listed_contracts"), ("cftc", "volume")):
        for c in COMMODITIES:
            last = {"cepea": lambda: _cepea_last(c),
                    "listed": lambda: _last_date(raw / f"listed_{c}.csv", "date"),
                    "cftc": lambda: _last_date(raw / f"cot_{c}.csv", "date")}[kind]()
            src[f"{kind}_{c}"] = (kind, last, step_name)
    out = {}
    for name, (kind, last, step_name) in src.items():
        lag = None if last is None else calendars.business_days_behind(name, last, run_day)
        failed = str(LOG.get(step_name, "")).startswith("FAILED")
        state = "failed" if failed or last is None else ("stale" if lag > STALE_AFTER[kind] else "ok")
        out[name] = {"latest": last, "lag_business_days": lag, "state": state}
    return out


def overdue_sources(sources: dict) -> list[str]:
    """Sources that still answer but stopped bringing new data, so nothing else would turn the run red."""
    def limit(name: str) -> int:
        return STALE_AFTER.get(name.split("_")[0], STALE_AFTER["ptax"]) + OVERDUE_EXTRA
    return [n for n, v in sources.items()
            if v["lag_business_days"] is None or v["lag_business_days"] > limit(n)]


def _cepea_last(c: str) -> str | None:
    try:
        return str(cepea_live.load_full(c).index[-1].date())
    except FileNotFoundError:
        return None


def log_run(sources: dict, integrity: dict | None) -> dict:
    """Append this run to data/raw/run_log.csv and return the status block for latest.json."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    failed_steps = sorted(k for k, v in LOG.items() if str(v).startswith("FAILED"))
    bad = sorted(k for k, v in sources.items() if v["state"] != "ok")
    ok = not failed_steps and not bad
    row = pd.DataFrame([{"run_utc": now, "ok": int(ok), "failed_steps": " ".join(failed_steps),
                         "sources_not_ok": " ".join(bad),
                         "integrity_errors": (integrity or {}).get("errors"),
                         "integrity_warnings": (integrity or {}).get("warnings")}])
    log = pd.concat([pd.read_csv(RUN_LOG), row], ignore_index=True) if RUN_LOG.exists() else row
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    log.to_csv(RUN_LOG, index=False)
    good = log.loc[log["ok"] == 1, "run_utc"]
    return {"run_utc": now, "ok": ok, "last_success_utc": good.iloc[-1] if len(good) else None,
            "failed_steps": failed_steps, "sources": sources,
            "runs_logged": len(log), "failed_runs_last_30": int((log["ok"].tail(30) == 0).sum())}


REPORT_TZ = ZoneInfo("America/Sao_Paulo")


def reference_dates(as_of: dict, samples: dict, now: datetime | None = None) -> dict:
    """The three dates every page and PDF quotes, defined once.

    report        day the report was generated (Brasília)
    market        last day with every price in: exchange, PTAX and CEPEA, both commodities. PTAX can
                  be a day ahead of the exchange; the status table keeps the date of each source.
    last_window_* start and end of the last 90-day window in the hedge study
    """
    now = now or datetime.now(timezone.utc)
    last = [*as_of["futures"].values(), as_of["ptax"], *as_of["cepea"].values()]
    ends = [s for s in samples.values() if s]
    return {"report": str(now.astimezone(REPORT_TZ).date()),
            "market": min((d for d in last if d), default=None),
            "study_end": STUDY_END,
            "last_window_start": max((s["last_window_start"] for s in ends), default=None),
            "last_window_end": max((s["last_window_end"] for s in ends), default=None)}


def build_docs(data, fwd, cepea_full, widget, status=None, integrity=None):
    img = DOCS / "img"
    img.mkdir(parents=True, exist_ok=True)
    keep = {p.name.replace("_pt.png", ".png") for p in img.glob("*.png")}
    keep |= {f"forward_{c}_{k}.png" for c in COMMODITIES for k in ("outlook", "pnl")}
    keep |= {f"{c}_{k}.png" for c in COMMODITIES for k in ("margin", "vr_by_year")}
    keep |= {n.replace(".png", "_pt.png") for n in keep}        # Portuguese version of each chart
    for name in keep:
        if (OUT / name).exists():
            shutil.copy2(OUT / name, img / name)

    hist = {}
    for c in COMMODITIES:
        s = _csv(f"{c}_hedge_summary.csv")
        if s is not None:
            hist[c] = {k: round(float(s.loc[k, "variance_reduction"]), 4) for k in ("hedge_futures", "hedge_fut_fx", "hedge_fut_fx_exact")} | {
                "variance_reduction_brl": round(float(s.loc["hedge_fut_fx", "variance_reduction_brl"]), 4)}
    periods = {}
    for c in COMMODITIES:
        pr = _csv(f"{c}_hedge_periods.csv")
        if pr is not None:
            periods[c] = {p: {k: round(float(pr.loc[k, p]), 4) for k in pr.index}
                          for p in pr.columns}
    tails, years = {}, {}
    for c in COMMODITIES:
        t = _csv(f"{c}_tail_risk.csv")
        if t is not None:
            tails[c] = {k: {m: round(float(t.loc[k, m]), 4) for m in ("var95_pct", "es95_pct")} for k in t.index}
        y = _csv(f"{c}_hedge_by_year.csv")
        if y is not None:
            full = y[y["windows"] >= 200]["vr_fut_fx"]          # complete years only
            years[c] = {"min": round(float(full.min()), 4), "max": round(float(full.max()), 4),
                        "median": round(float(full.median()), 4), "min_year": int(full.idxmin()),
                        "max_year": int(full.idxmax()), "years": int(len(full)),
                        "negative_years": int((full < 0).sum()),
                        "by_year": {int(k): round(float(v), 4) for k, v in y["vr_fut_fx"].items()}}
    extras = {}
    for c in COMMODITIES:
        e = _csv(f"{c}_hedge_extras.csv")
        if e is not None:
            extras[c] = {k: round(float(v), 4) for k, v in e.iloc[:, 0].items()}
    carry_out = {}
    for c in COMMODITIES:
        cs = _csv(f"{c}_carry_summary.csv")
        if cs is not None:
            carry_out[c] = {k: (round(float(v), 4) if k != "margin_max_date" else v)
                            for k, v in cs.iloc[:, 0].items()}
    p1 = _csv("part1_summary.csv")
    as_of = {"futures": {c: str(data[c].index[-1].date()) for c in COMMODITIES} if data else {},
             "ptax": str(data["usdbrl"].index[-1].date()) if data else None,
             "cepea": {c: str(s.index[-1].date()) for c, s in cepea_full.items()}}
    samples = {}
    for c in COMMODITIES:
        smp = _csv(f"{c}_hedge_sample.csv")
        samples[c] = None if smp is None else {k: str(v) for k, v in smp.iloc[:, 0].items()}
    vol = {}
    liq = _csv("volume_liquidity.csv")
    for c in COMMODITIES:
        v = {}
        if liq is not None and c in liq:
            for k in ("hedge_pct_of_daily_volume", "front_month_median_daily_volume", "hedge_pct_of_open_interest"):
                v[k] = round(float(liq.loc[k, c]), 4)
        pos = _csv(f"volume_{c}_positioning.csv")
        if pos is not None and len(pos):
            v["mm_net_pct_oi"] = round(float(pos["mm_net_pct_oi"].iloc[-1]), 1)
            v["cot_date"] = str(pos.index[-1])[:10]
        vol[c] = v
    latest = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "dates": reference_dates(as_of, samples),
        "as_of": as_of,
        "steps": LOG,
        "historical": {"variance_reduction": hist, "by_period": periods, "tail_risk": tails, "by_year": years, "extras": extras,
                       "part1": {c: {k: round(float(p1.loc[k, c]), 4) for k in
                                     ("corr_commodity_fx", "share_commodity", "share_fx", "share_covariance",
                                      "usdbrl_start", "usdbrl_end")} for c in COMMODITIES} if p1 is not None else {},
                       "part1_end": str(p1.loc["end"].iloc[0]) if p1 is not None else None,
                       "fx_share_of_brl_rise": {c: round(float(p1.loc["fx_share_of_total", c]), 4)
                                                for c in COMMODITIES} if p1 is not None else {}},
        "carry": carry_out,
        "forward": fwd or {},
        "volume": vol,
        "status": status or {},
        "integrity": _integrity_summary(integrity),
    }
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data" / "latest.json").write_text(json.dumps(latest, indent=1, ensure_ascii=False))
    return latest


def _integrity_summary(rep: dict | None) -> dict:
    if not rep:
        return {}
    return {"errors": rep["errors"], "warnings": rep["warnings"],
            "datasets": [{k: v for k, v in r.items() if k != "contract_list"} for r in rep["datasets"]]}


@step("one_pager")
def one_pager(latest):
    from src import onepager
    return [p.name for p in onepager.run(latest)]


# ---- static values in docs/index.html (for readers without JavaScript: link previews, search engines)
_MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                  "October", "November", "December"],
           "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                  "outubro", "novembro", "dezembro"]}


def _fmt(v, f: str, lang: str) -> str | None:
    """Python mirror of the page's JS formatters (same output, so the JS refresh changes nothing)."""
    M, nb = "\u2212", "\u00a0"

    def num(x, dec):
        t = f"{half_up(abs(x), dec):,}"
        return t.translate(str.maketrans(",.", ".,")) if lang == "pt" else t
    if f == "date" and isinstance(v, str):
        y, m, d = (int(x) for x in v[:10].split("-"))
        return f"{d} de {_MONTHS['pt'][m - 1]} de {y}" if lang == "pt" else f"{d} {_MONTHS['en'][m - 1]} {y}"
    if not isinstance(v, (int, float)):
        return None
    sign = M if v < 0 else ""
    if f == "pct":
        return sign + num(v * 100, 0) + "%"
    if f == "mn":
        return sign + (f"R${nb}{num(v / 1e6, 1)}{nb}mi" if lang == "pt" else f"R${num(v / 1e6, 1)}{nb}mn")
    if f in ("brl", "brl0"):
        return ("R$" + nb if lang == "pt" else "R$") + num(v, 2 if f == "brl" else 0)
    if f == "ratio":
        return sign + num(abs(v), 2)
    if f == "pct1":
        return sign + num(abs(v) * 100, 1) + "%"
    if f == "pct2":
        return num(v, 3 if v < 0.01 else 2) + "%"
    if f == "int":
        return str(int(v)) if 1900 <= v < 2100 else num(v, 0)     # years without a thousands separator
    if f == "signed":
        word = ("vendida em " if lang == "pt" else "short ") if v < 0 else ("comprada em " if lang == "pt" else "long ")
        return word + num(v, 0) + "%"
    return None


def bake_static(latest: dict, path: Path | None = None) -> int:
    """Write the latest values into every [data-k] element of docs/index.html. Elements inside a
    Portuguese paragraph/span get Portuguese formatting, the rest English (the default language)."""
    import re
    path = path or DOCS / "index.html"
    html = path.read_text()
    pat = re.compile(r'<(\w+)([^>]*?)\sdata-k="([^"]+)"\s+data-f="([^"]+)"([^>]*)>([^<]*)</\1>')
    n = 0

    def lang_at(pos: int) -> str:
        opened = [m for m in re.finditer(r'<(p|span|h2|div|li)\b[^>]*\sdata-l="(en|pt)"', html[:pos])]
        for m in reversed(opened):
            tag = m.group(1)
            if html.count(f"<{tag}", m.start(), pos) - html.count(f"</{tag}>", m.start(), pos) > 0:
                return m.group(2)
        return "en"

    def sub(m):
        nonlocal n
        v = latest
        for k in m.group(3).split("."):
            v = v.get(k) if isinstance(v, dict) else None
        txt = _fmt(v, m.group(4), lang_at(m.start()))
        if txt is None:
            return m.group(0)
        n += 1
        return f'<{m.group(1)}{m.group(2)} data-k="{m.group(3)}" data-f="{m.group(4)}"{m.group(5)}>{txt}</{m.group(1)}>'
    html = pat.sub(sub, html)

    def width(m):   # compare bars: <div ... data-w="path" style="width:NN%">
        v = latest
        for key in m.group(1).split("."):
            v = v.get(key) if isinstance(v, dict) else None
        if not isinstance(v, (int, float)):
            return m.group(0)
        return f'data-w="{m.group(1)}" style="width:{max(0.0, min(1.0, v)) * 100:.0f}%"'
    html = re.sub(r'data-w="([^"]+)" style="width:[\d.]+%"', width, html)
    path.write_text(html)
    return n


def main(offline: bool = False) -> int:
    data = refresh_market(offline)
    if data is None:
        data = load_all(refresh=False)  # fall back to the cache
    widget = None if offline else refresh_cepea()
    listed = None if offline else archive_listed()
    part1()
    rolls()
    prices = {c: forward.prices_for(c, data["usdbrl"]) for c in COMMODITIES}

    cepea = {}
    for c in COMMODITIES:
        n = cepea_live.history_days(c)
        if n >= MIN_CEPEA_DAYS:
            cepea[c] = cepea_live.load_full(c)
        else:
            LOG[f"cepea_history_{c}"] = f"only {n} days: parts 2-3 and forward P&L skipped"
    if cepea:
        basis_hedge(prices, cepea)
        carry_margin(cepea, offline)
    volume()
    fwd = risk_ahead(prices, cepea)
    rep = integrity_checks()
    status = log_run(source_status(), rep)
    latest = build_docs(data, fwd, cepea, widget, status, rep)
    LOG["static_html"] = f"{bake_static(latest)} values written"
    one_pager(latest)
    behind = overdue_sources(status["sources"])
    for name, v in status["sources"].items():
        if v["state"] != "ok":
            level = "error" if name in behind else "warning"
            print(f"::{level}::{name}: {v['state']}, latest data {v['latest']}, "
                  f"{v['lag_business_days']} business days behind")       # annotation on the Actions run
    print(json.dumps({"dates": latest["dates"], "as_of": latest["as_of"], "steps": LOG}, indent=1))
    return 1 if behind or any(v.startswith("FAILED") for v in LOG.values()) else 0


if __name__ == "__main__":
    sys.exit(main(offline="--offline" in sys.argv))
