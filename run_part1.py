"""Part 1: BRL price per bag + commodity vs FX decomposition. Run: python run_part1.py [--refresh]"""
import sys

import pandas as pd

from src.config import COMMODITIES
from src.fetch import fetch_futures_v2, load_all, ROOT
from src.pricing import (annual_decomposition, build_prices, period_decomposition,
                         roll_jump_candidates, variance_decomposition)
from src.plots import plot_annual_decomposition, plot_brl_prices

data = load_all(refresh="--refresh" in sys.argv)
v2 = {c: fetch_futures_v2(c) for c in COMMODITIES}   # roll-adjusted closes (cache filled above)
frames = {c: build_prices(c, data[c], data["usdbrl"], v2[c]) for c in COMMODITIES}
proc = ROOT / "data" / "processed"
proc.mkdir(parents=True, exist_ok=True)
for c, df in frames.items():
    df.to_csv(proc / f"prices_{c}.csv")

decs = {c: annual_decomposition(df) for c, df in frames.items()}
summary = pd.DataFrame({c: pd.concat([period_decomposition(df), variance_decomposition(df)])
                        for c, df in frames.items()})
summary.to_csv(ROOT / "outputs" / "part1_summary.csv")
pd.concat(decs, names=["commodity"]).to_csv(ROOT / "outputs" / "part1_annual_decomposition.csv")

plot_brl_prices(frames)
plot_annual_decomposition(decs)

pd.set_option("display.width", 140, "display.float_format", "{:,.3f}".format)
print(summary)
for c, d in decs.items():
    print(f"\n{c}\n", d)
for c, df in frames.items():
    j = roll_jump_candidates(df)
    print(f"\n{c}: {len(j)} outsized daily moves (possible roll splices)")
