"""Daily refresh, end to end. Used by .github/workflows/daily.yml and runnable locally.

    python update.py            refresh data, rerun all parts, rebuild docs/ (the web page)
    python update.py --offline  rerun from cached data only (no downloads)

Steps (each one is isolated: a failing source never blocks the others):
  1. Futures (Yahoo chart API) and PTAX (Banco Central SGS 1), D-1.
  2. CEPEA D-1 from the official widget, appended to data/raw/cepea_<c>_store.csv.
  3. Part 1 (BRL per saca), rolls (v2, if present), part 2 (basis), part 3 (hedge), volume.
     Parts 2-3 need the CEPEA history: skipped, keeping the last published results,
     when fewer than MIN_CEPEA_DAYS are available.
  4. Risk ahead: futures curve, 90-day result distribution, 24-month band (src/forward.py).
  5. docs/: copies charts to docs/img and writes docs/data/latest.json for the page.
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

import pandas as pd

from src import cepea_live, forward
from src.config import COMMODITIES
from src.fetch import ROOT, load_all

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


@step("volume")
def volume():
    _optional_module("volume")


@step("forward")
def risk_ahead(prices, cepea):
    return {c: forward.to_json(forward.run(c, prices[c], cepea.get(c))) for c in COMMODITIES}


def _csv(name):
    p = OUT / name
    return pd.read_csv(p, index_col=0) if p.exists() else None


def build_docs(data, fwd, cepea_full, widget):
    img = DOCS / "img"
    img.mkdir(parents=True, exist_ok=True)
    keep = {p.name for p in img.glob("*.png")} | {f"forward_{c}_{k}.png" for c in COMMODITIES
                                                  for k in ("outlook", "pnl")}
    for name in keep:
        if (OUT / name).exists():
            shutil.copy2(OUT / name, img / name)

    hist = {}
    for c in COMMODITIES:
        s = _csv(f"{c}_hedge_summary.csv")
        if s is not None:
            hist[c] = {k: round(float(s.loc[k, "variance_reduction"]), 4) for k in ("hedge_futures", "hedge_fut_fx")}
    p1 = _csv("part1_summary.csv")
    as_of = {"futures": {c: str(data[c].index[-1].date()) for c in COMMODITIES} if data else {},
             "ptax": str(data["usdbrl"].index[-1].date()) if data else None,
             "cepea": {c: str(s.index[-1].date()) for c, s in cepea_full.items()}}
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
        "as_of": as_of,
        "steps": LOG,
        "historical": {"variance_reduction": hist,
                       "fx_share_of_brl_rise": {c: round(float(p1.loc["fx_share_of_total", c]), 4)
                                                for c in COMMODITIES} if p1 is not None else {}},
        "forward": fwd or {},
        "volume": vol,
    }
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data" / "latest.json").write_text(json.dumps(latest, indent=1, ensure_ascii=False))
    return latest


def main(offline: bool = False) -> int:
    data = refresh_market(offline)
    if data is None:
        data = load_all(refresh=False)  # fall back to the cache
    widget = None if offline else refresh_cepea()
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
    volume()
    fwd = risk_ahead(prices, cepea)
    latest = build_docs(data, fwd, cepea, widget)
    print(json.dumps({"as_of": latest["as_of"], "steps": LOG}, indent=1))
    return 1 if any(v.startswith("FAILED") for v in LOG.values()) else 0


if __name__ == "__main__":
    sys.exit(main(offline="--offline" in sys.argv))
