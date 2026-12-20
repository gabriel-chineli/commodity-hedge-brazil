"""Latest CEPEA indicator (D-1) from CEPEA's official embeddable widget, plus a local history store.

Why: the CEPEA site sits behind Cloudflare and refuses scripted downloads of the full
history (.xls), but the public widget that CEPEA offers for embedding on other sites
(www.cepea.org.br/br/widgetproduto.js.php) answers plain HTTP requests and returns the
most recent daily value. Checked Dec 2026: the widget value matches the .xls to the cent.

History store: data/raw/cepea_<commodity>_store.csv (git-ignored, CEPEA data is not
redistributed). Each run appends the widget value. load_full() merges the manual .xls
download (if present) with the store, so the series keeps growing without a manual step.

CI seed: GitHub Actions has no .xls, so the history travels once as a repository secret
(CEPEA_SEED = gzip + base64 of a small CSV since mid-2014, ~35 KB, under the 48 KB secret
limit) and then lives in the Actions cache, growing by one widget value a day. Secrets and
caches are not public, so CEPEA data is still not redistributed.

Run: python -m src.cepea_live              prints and stores today's values
     python -m src.cepea_live --seed-out   prints the CEPEA_SEED value (needs the .xls locally)
     python -m src.cepea_live --seed-in    loads $CEPEA_SEED into the store (CI)
"""
from __future__ import annotations

import base64
import gzip
import io
import os
import re
import sys
from pathlib import Path

import pandas as pd
import requests

from .basis import CEPEA, load_cepea

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
WIDGET = "https://www.cepea.org.br/br/widgetproduto.js.php"
WIDGET_ID = {"coffee": 23, "soy": 92}  # arabica São Paulo, soy Paranaguá (same ids as the .xls pages)
HEADERS = {"User-Agent": "Mozilla/5.0 (commodity-hedge-brazil research script)"}
ROW = re.compile(r"(\d{2}/\d{2}/\d{4})\s+(.*?)\s+R\$\s*([\d.,]+)", re.S)


def fetch_latest(commodity: str) -> tuple[pd.Timestamp, float]:
    """(date, BRL/saca) of the latest CEPEA indicator, straight from the widget."""
    r = requests.get(WIDGET, params={"id_indicador[]": WIDGET_ID[commodity]}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
    m = ROW.search(text)
    if not m:
        raise ValueError(f"CEPEA widget format changed for {commodity}: {r.text[-300:]!r}")
    day = pd.to_datetime(m.group(1), dayfirst=True)
    value = float(m.group(3).replace(".", "").replace(",", "."))
    return day, value


def store_path(commodity: str) -> Path:
    return RAW / f"cepea_{commodity}_store.csv"


def _read_store(commodity: str) -> pd.Series:
    p = store_path(commodity)
    if not p.exists():
        return pd.Series(dtype=float, name="cepea")
    s = pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0]
    return s.rename("cepea")


def update_store(commodity: str) -> pd.Series:
    """Append the widget value to the store (idempotent) and return the store."""
    day, value = fetch_latest(commodity)
    s = _read_store(commodity)
    s.loc[day] = value
    s = s[~s.index.duplicated(keep="last")].sort_index()
    RAW.mkdir(parents=True, exist_ok=True)
    s.index.name = "date"
    s.to_csv(store_path(commodity))
    return s


def load_full(commodity: str) -> pd.Series:
    """Manual .xls history (if present) + widget store. Store wins on overlapping dates
    only where the .xls has no value. Raises if neither source exists."""
    parts = []
    try:
        parts.append(load_cepea(commodity))
    except FileNotFoundError:
        pass
    store = _read_store(commodity)
    if len(store):
        parts.append(store)
    if not parts:
        raise FileNotFoundError(f"no CEPEA history for {commodity}: add data/raw/{CEPEA[commodity]['file']}.xls")
    s = pd.concat(parts)
    s = s[~s.index.duplicated(keep="first")].sort_index()
    return s.rename("cepea")


def seed_store_from_xls(commodity: str) -> int:
    """Write the full .xls history into the store CSV (used to seed the CI cache once)."""
    s = load_full(commodity)
    RAW.mkdir(parents=True, exist_ok=True)
    s.index.name = "date"
    s.to_csv(store_path(commodity))
    return len(s)


SEED_FROM = "2014-06-01"


def export_seed() -> str:
    df = pd.DataFrame({c: load_full(c) for c in WIDGET_ID}).loc[SEED_FROM:]
    df.index.name = "date"
    return base64.b64encode(gzip.compress(df.to_csv(float_format="%.2f").encode(), 9)).decode()


def import_seed(seed: str) -> dict[str, int]:
    """Merge a CEPEA_SEED value into the per-commodity stores (existing store values win)."""
    df = pd.read_csv(io.BytesIO(gzip.decompress(base64.b64decode(seed))), index_col=0, parse_dates=True)
    RAW.mkdir(parents=True, exist_ok=True)
    out = {}
    for c in WIDGET_ID:
        s = pd.concat([_read_store(c), df[c].dropna().rename("cepea")])
        s = s[~s.index.duplicated(keep="first")].sort_index()
        s.index.name = "date"
        s.to_csv(store_path(c))
        out[c] = len(s)
    return out


def history_days(commodity: str) -> int:
    try:
        return len(load_full(commodity))
    except FileNotFoundError:
        return 0


if __name__ == "__main__":
    if "--seed-out" in sys.argv:
        print(export_seed())
        sys.exit()
    if "--seed-in" in sys.argv:
        seed = os.environ.get("CEPEA_SEED", "").strip()
        print(import_seed(seed) if seed else "CEPEA_SEED not set: nothing to load")
        sys.exit()
    for c in WIDGET_ID:
        d, v = fetch_latest(c)
        n = len(update_store(c))
        print(f"{c:6s} {d.date()}  R$ {v:,.2f}/saca  (store: {n} days)")
