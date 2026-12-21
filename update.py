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


@step("listed_contracts")
def archive_listed():
    from src import listed_store
    return {c: listed_store.update(c) for c in COMMODITIES}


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
    periods = {}
    for c in COMMODITIES:
        pr = _csv(f"{c}_hedge_periods.csv")
        if pr is not None:
            periods[c] = {p: {k: round(float(pr.loc[k, p]), 4) for k in ("vr_fut_fx", "vr_futures_only", "h_star")}
                          for p in pr.columns}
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
        "historical": {"variance_reduction": hist, "by_period": periods,
                       "fx_share_of_brl_rise": {c: round(float(p1.loc["fx_share_of_total", c]), 4)
                                                for c in COMMODITIES} if p1 is not None else {}},
        "forward": fwd or {},
        "volume": vol,
    }
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data" / "latest.json").write_text(json.dumps(latest, indent=1, ensure_ascii=False))
    return latest


# ---- static values in docs/index.html (for readers without JavaScript: link previews, search engines)
_MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                  "October", "November", "December"],
           "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                  "outubro", "novembro", "dezembro"]}


def _fmt(v, f: str, lang: str) -> str | None:
    """Python mirror of the page's JS formatters (same output, so the JS refresh changes nothing)."""
    M, nb = "\u2212", "\u00a0"

    def num(x, dec):
        t = f"{abs(x):,.{dec}f}"
        return t.translate(str.maketrans(",.", ".,")) if lang == "pt" else t
    if f == "date" and isinstance(v, str):
        y, m, d = (int(x) for x in v[:10].split("-"))
        return f"{d} de {_MONTHS['pt'][m - 1]} de {y}" if lang == "pt" else f"{d} {_MONTHS['en'][m - 1]} {y}"
    if not isinstance(v, (int, float)):
        return None
    sign = M if v < 0 else ""
    if f == "pct":
        return sign + num(round(v * 100), 0) + "%"
    if f == "mn":
        return sign + (f"R${nb}{num(v / 1e6, 1)}{nb}mi" if lang == "pt" else f"R${num(v / 1e6, 1)}{nb}mn")
    if f in ("brl", "brl0"):
        return ("R$" + nb if lang == "pt" else "R$") + num(v, 2 if f == "brl" else 0)
    if f == "pct2":
        return num(v, 3 if v < 0.01 else 2) + "%"
    if f == "int":
        return num(v, 0)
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
    volume()
    fwd = risk_ahead(prices, cepea)
    latest = build_docs(data, fwd, cepea, widget)
    LOG["static_html"] = f"{bake_static(latest)} values written"
    print(json.dumps({"as_of": latest["as_of"], "steps": LOG}, indent=1))
    return 1 if any(v.startswith("FAILED") for v in LOG.values()) else 0


if __name__ == "__main__":
    sys.exit(main(offline="--offline" in sys.argv))
