"""v2 futures series: find where Yahoo's continuous contract switches months and remove the gap.

Why this exists
---------------
Yahoo's KC=F / ZS=F splice front contracts with no adjustment. Two facts found in the data:

1. Yahoo stays in the expiring contract until its LAST TRADING DAY, weeks after first notice,
   when almost nobody trades it (coffee: ~3 weeks at near-zero volume before each switch).
   On the expiring contract's last day, Yahoo's volume already jumps (it reports the new
   contract's volume) but the price is still the old contract. The price switches the next day.
2. The price change on the switch day mixes a real one-day move with the calendar spread
   between the two contracts. That spread is not a P&L anybody earns: a hedger who rolls
   holds the old contract up to the roll and the new one after it.

Free sources do not keep expired contracts (Yahoo returns "delisted" for KCH25.NYB etc.), so we
cannot rebuild the series contract by contract. What we can do, and do here:

* detect each switch from volume, anchored to the delivery-month calendar (exact count, no
  false positives from real shocks like the July 2021 frost);
* back-adjust: drop the price change on each switch day. The adjusted series has the same daily
  changes as Yahoo on every other day. Error per roll = one day's real move (~1-2%), with no
  systematic sign, instead of the calendar spread, which does have a sign (carry/backwardation);
* flag "illiquid" days, when the series is sitting in an expiring contract nobody trades;
* check the switch dates and gap estimate against contracts that are still listed.

Two adjustments are provided:
    additive ("diff"): adj_t = raw_t - sum of later gaps. Price CHANGES are exactly what a fixed
                       number of contracts earns when rolled. Used for hedge P&L.
    ratio:             adj_t = raw_t * prod of later gap factors. Preserves % returns.
Both are anchored to the latest raw price.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# delivery months (ICE KC: H K N U Z ; CBOT ZS: F H K N Q U X)
DELIVERY_MONTHS = {"coffee": [3, 5, 7, 9, 12], "soy": [1, 3, 5, 7, 8, 9, 11]}
MIN_VOLUME_JUMP = 5.0       # volume on volume-switch day / max of previous 3 days
ILLIQUID_SHARE = 0.10       # day volume < 10% of trailing 60-day median volume -> illiquid


def detect_switches(ohlcv: pd.DataFrame, commodity: str) -> pd.DataFrame:
    """One row per contract switch.

    vol_switch:   day Yahoo's volume jumps (= last trading day of the expiring contract)
    price_switch: next trading day, first close of the new contract (the gap sits here)
    Search window: days 1-28 of each delivery month; pick the largest volume jump.
    """
    v = ohlcv["volume"].fillna(0).clip(lower=1)
    jump = v / v.shift(1).rolling(3).max()
    rows = []
    idx = ohlcv.index
    for y in range(idx[0].year, idx[-1].year + 1):
        for m in DELIVERY_MONTHS[commodity]:
            w = jump[(idx.year == y) & (idx.month == m) & (idx.day <= 28)].dropna()
            if len(w) < 3 or w.max() < MIN_VOLUME_JUMP:
                continue
            t = w.idxmax()
            i = idx.get_loc(t)
            if i + 1 >= len(idx):          # switch not completed yet (latest bar)
                continue
            rows.append({"contract_month": f"{y}-{m:02d}", "vol_switch": t,
                         "price_switch": idx[i + 1], "volume_jump": w.max()})
    return pd.DataFrame(rows)


def back_adjust(close: pd.Series, switch_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Raw close + additive and ratio back-adjusted closes + the estimated gap per switch."""
    close = close.dropna()
    d = close.diff()
    lr = np.log(close).diff()
    on_switch = close.index.isin(switch_days)
    gap_diff = d.where(on_switch, 0.0).fillna(0.0)
    gap_log = lr.where(on_switch, 0.0).fillna(0.0)
    # subtract all gaps that happen AFTER each date -> anchored at the last raw price
    later_diff = gap_diff[::-1].cumsum()[::-1].shift(-1).fillna(0.0)
    later_log = gap_log[::-1].cumsum()[::-1].shift(-1).fillna(0.0)
    out = pd.DataFrame({"close": close,
                        "close_adj": close + later_diff,
                        "close_adj_ratio": close * np.exp(later_log),
                        "roll_gap": d.where(on_switch),
                        "roll_gap_pct": np.expm1(lr.where(on_switch))})
    return out


def illiquid_flag(volume: pd.Series) -> pd.Series:
    """True when the day's volume is < 10% of its trailing 60-day median (expiring contract)."""
    v = volume.fillna(0)
    base = v.rolling(60, min_periods=20).median().shift(1)
    return (v < ILLIQUID_SHARE * base).fillna(False)


def build_v2(ohlcv: pd.DataFrame, commodity: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Full v2 frame (ohlcv + close_adj + close_adj_ratio + roll_gap + illiquid) and switch table."""
    sw = detect_switches(ohlcv, commodity)
    adj = back_adjust(ohlcv["close"], pd.DatetimeIndex(sw["price_switch"]) if len(sw) else pd.DatetimeIndex([]))
    df = ohlcv.join(adj.drop(columns="close"), how="inner")
    df["illiquid"] = illiquid_flag(df["volume"])
    if len(sw):
        g = adj.loc[sw["price_switch"], ["roll_gap", "roll_gap_pct"]].reset_index(drop=True)
        sw = pd.concat([sw, g], axis=1)
    return df, sw


def validate_with_listed(cont: pd.Series, listed: pd.Series, price_switch) -> dict | None:
    """Compare the estimated gap with the true one, using a contract that is still listed.

    true gap = ln(new_{t-1} / old_{t-1}) (both contracts on the same day, before the switch)
    estimate = ln(cont_t / cont_{t-1})   (what back_adjust removes)
    Also checks that the continuous series equals the listed contract after the switch.
    """
    t = pd.Timestamp(price_switch)
    if t not in cont.index:
        return None
    i = cont.index.get_loc(t)
    prev = cont.index[i - 1]
    if prev not in listed.index or t not in listed.index:
        return None
    after = cont.loc[t:].index.intersection(listed.index)
    match = float((np.isclose(cont.loc[after], listed.loc[after], rtol=1e-4)).mean())
    return {"price_switch": t.date(), "true_gap_pct": float(np.expm1(np.log(listed[prev] / cont[prev]))),
            "estimated_gap_pct": float(np.expm1(np.log(cont[t] / cont[prev]))),
            "days_matching_listed_after_switch": match}


def next_contract(commodity: str, contract_month: str) -> tuple[int, int]:
    """Delivery month that follows `contract_month` ("YYYY-MM") in the commodity's cycle."""
    y, m = map(int, contract_month.split("-"))
    months = DELIVERY_MONTHS[commodity]
    later = [x for x in months if x > m]
    return (y, later[0]) if later else (y + 1, months[0])


def report(refresh: bool = False) -> dict:
    """Write roll tables, validation against listed contracts and the v1 vs v2 chart."""
    import matplotlib.pyplot as plt
    from .config import COMMODITIES, MONTH_CODES, START_DATE
    from .fetch import ROOT, fetch_futures_ohlcv, fetch_listed
    from .i18n import LANGS, SUFFIX, TITLES, number_axis, picker
    from .plots import C_CMD, C_FX

    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    vals, frames = [], {}
    for c, cfg in COMMODITIES.items():
        df, sw = build_v2(fetch_futures_ohlcv(c, refresh), c)
        frames[c] = df
        sw.to_csv(out_dir / f"rolls_{c}.csv", index=False)
        for _, row in sw.tail(4).iterrows():           # only recent incoming contracts are still listed
            y, m = next_contract(c, row["contract_month"])
            sym = cfg["yahoo_contract"].format(code=MONTH_CODES[m], yy=f"{y % 100:02d}")
            try:
                listed = fetch_listed(sym)["close"]
            except Exception:
                continue
            v = validate_with_listed(df["close"], listed, row["price_switch"])
            if v:
                vals.append({"commodity": c, "incoming_contract": sym, **v})
    val = pd.DataFrame(vals)
    val.to_csv(out_dir / "roll_validation.csv", index=False)

    for lang in LANGS:
        L = picker(lang)
        fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
        for ax, (c, df) in zip(axes, frames.items()):
            d = df.loc[START_DATE:]
            unit = L(COMMODITIES[c]["quote_unit"], COMMODITIES[c]["quote_unit_pt"])
            ax.plot(d.index, d["close"], color=C_CMD, lw=1.2,
                    label=L("v1: Yahoo continuous as published", "v1: série contínua do Yahoo, como publicada"))
            ax.plot(d.index, d["close_adj"], color=C_FX, lw=1.2,
                    label=L("v2: roll gaps removed (back-adjusted)", "v2: sem os saltos de rolagem (ajustada)"))
            ax.set_title(f"{TITLES[lang].get(c, c)} ({unit})" + L(
                ": the gap between the lines is the sum of later roll gaps",
                ": a distância entre as linhas é a soma dos saltos de rolagem seguintes"), loc="left", fontsize=11)
            number_axis(ax.yaxis, ",.0f", lang)
            ax.legend(frameon=False, loc="upper left")
        fig.tight_layout(); fig.savefig(out_dir / f"rolls_v1_vs_v2{SUFFIX[lang]}.png"); plt.close(fig)
    return {"frames": frames, "validation": val}


if __name__ == "__main__":
    import sys
    r = report(refresh="--refresh" in sys.argv)
    for c, df in r["frames"].items():
        g = df["roll_gap_pct"].dropna()
        print(f"{c}: {len(g)} switches, gap mean {g.mean():+.2%}, std {g.std():.2%}, "
              f"illiquid days {df['illiquid'].mean():.0%}")
    print(r["validation"])
