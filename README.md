# commodity-hedge-brazil

**English** · [Português](README.pt-BR.md) · [Visual summary (web page)](https://gabriel-chineli.github.io/commodity-hedge-brazil/)

**How much price and FX risk does a Brazilian firm carry when it buys coffee or soybeans, and how much of it does an exchange hedge remove?**

A firm buys 10,000 sacas (60 kg bags) in the Brazilian physical market and sells them 90 days later. I ran that trade for every trading day from 2015 to December 2026 (about 2,850 start dates per commodity), with and without a hedge on ICE / CBOT and the dollar, using real CEPEA, Yahoo Finance, Banco Central and CFTC data. Futures P&L uses a roll-adjusted series (v2), so contract-switch gaps are not counted as hedge gains or losses.

The story, end to end, is in [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb). A one-page visual summary is at [gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/).

## Key findings

**1. For soy, a CBOT hedge without the dollar does nothing.**
Shorting CBOT soybean futures against physical soy in Paranaguá cut the variance of the 90-day result by **−1%** (no reduction at all). Adding the dollar leg takes it to **33%**. The BRL price of soy is CBOT × Paranaguá premium × USD/BRL. Since 2015 the dollar explains **76%** of the rise in the BRL soy price, so leaving FX open leaves the main driver unhedged. Even with both legs, two thirds of the risk stays, because the Paranaguá premium has its own cycle (harvest, China demand, the 2022 crop failure).

**2. For coffee, ICE + dollar removes about 70% of the risk.**
A 1:1 hedge (35 ICE "C" contracts plus the USD notional) cut the variance by **72%**. ICE alone already does 64%. The worst 5% of 90-day outcomes went from −R$3.1 mn to −R$2.0 mn. What is left is basis risk, and it grows with price: hedged results were small until 2020 and reach ±R$5 mn per quarter in 2025–26.

**3. The "optimal" hedge ratio does not survive out of sample.**
The minimum-variance ratio is **0.73** for coffee and **0.69** for soy. For coffee there is a reason: CEPEA arabica trades at ~81% of ICE in BRL, so a 100% hedge over-hedges. But fitted on 2015–2020 and tested on 2021–2026, h* did a bit better than 1:1 for coffee (77% vs 73%) and no better for soy (20% vs 21%). A firm should set a policy band (say 75–100%), not re-optimise.

**4. Basis behaves very differently in each market.**

| | Coffee (CEPEA arabica, São Paulo vs ICE KC) | Soy (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Average level | ~19% **below** ICE every year (lower grade: Brazilian natural vs washed arabica) | −3% to +13% by year, usually a premium |
| Seasonality (detrended) | Small, ~5 pp | Strong, ~11 pp: lowest Mar–May (harvest), highest Sep–Oct |
| Shock | 2021 frost: shock was in the flat price. Basis widened briefly in July, then normalised. ICE hedge worked. | 2022 crop failure: premium stayed at +6% through the harvest vs +2% normal. |

**5. Fixing the Yahoo roll made the coffee hedge look worse, which is the honest number.**
Yahoo's continuous series jumps when it switches contract months. v1 counted that jump as hedge P&L; a real hedger never earns it, because they hold the old contract up to the roll and the new one after. Removing the jumps (v2) lowered coffee's variance cut from 78% to **72%** and the average hedged result from −R$66k to **−R$120k** per 90 days. That is the cost of rolling a short hedge on an inverted curve (next contract cheaper than the expiring one), concentrated in 2023 and 2025–26, when coffee was at record prices. Soy barely moved (34% → 33%). The data also showed that Yahoo stays in the expiring contract until its last trading day, so **37% of coffee days and 25% of soy days** in the raw series are prices of a contract almost nobody trades.

**6. Liquidity is not a constraint; positioning moves with price but does not predict it.**
35 coffee contracts are **0.24%** of a normal day's front-month volume (median 14.7k contracts in the last 12 months) and 0.02% of open interest. 4 soy contracts are 0.003%. At 10% of daily volume a firm could hedge about **420 thousand sacas of coffee in one day**. CFTC data shows the other side: producers and merchants are structurally net short (hedgers), funds swing between long and short. Weekly changes in fund positioning move with price (correlation **0.62** coffee, **0.63** soy), but the level of fund positioning has almost no link with the next 13 weeks of returns (**0.08** and **0.03**). Positioning tells you who is in the trade, not where the price goes.

### Summary table (10,000 sacas, 90 days, 2015 → Dec 2026)

| | Coffee | Soy |
|---|---|---|
| Contracts at 1:1 | 35 ICE (exact 35.3) | 4 CBOT (exact 4.4) |
| Std of 90-day result, unhedged | R$ 2.09 mn | R$ 0.12 mn |
| Variance cut, futures only (FX open) | **64%** | **−1%** |
| Variance cut, futures + FX, 1:1 | **72%** | **33%** |
| Minimum-variance ratio h* (in-sample) | 0.73 | 0.69 |
| Out of sample, h* vs 1:1 (2021+) | 77% vs 73% | 20% vs 21% |
| Only windows that start and end on liquid days | 75% | 33% |
| Hedge as % of daily front-month volume | 0.24% | 0.003% |

v1 (raw Yahoo series) vs v2 (roll-adjusted), variance cut with futures + FX at 1:1: coffee 78% → 72%, soy 34% → 33%. Full comparison in `outputs/<commodity>_hedge_v1_vs_v2.csv`.

![Coffee 90-day result](outputs/coffee_pnl_timeseries.png)
![Soy 90-day result](outputs/soy_pnl_timeseries.png)
![Roll fix: v1 vs v2](outputs/rolls_v1_vs_v2.png)
![Coffee volume and positioning](outputs/volume_coffee.png)

## Method

**Futures series, v2 roll fix** (`src/rolls.py`)

Free sources do not keep expired contracts (Yahoo returns "delisted" for `KCH25.NYB` and similar), so the series cannot be rebuilt contract by contract. Instead:

- Detect each contract switch in Yahoo's continuous series from volume, inside the delivery-month calendar (coffee H K N U Z, soy F H K N Q U X). Volume jumps on the expiring contract's last trading day; the price switches the next day. This finds every switch (62 coffee, 88 soy since mid-2014) and ignores real shocks like the July 2021 frost.
- Back-adjust: drop the price change on each switch day. Additive adjustment for hedge P&L (price changes equal what a fixed number of contracts earns when rolled), ratio adjustment for returns. Error per roll is one day's real move, with no systematic sign, instead of the calendar spread, which has one.
- Validate on contracts still listed: after the September 2026 switch Yahoo's series matched `KCZ26.NYB` on 98% of days; the estimated gap was −6.2% vs a true −4.8% (coffee) and −1.1% vs −0.9% (soy, `ZSF27.CBT`). See `outputs/roll_validation.csv`.
- Where each series is used: raw prices for BRL price levels (part 1) and basis (part 2), because the front contract's price on a given day is a real price; roll-adjusted for return volatility (part 1) and hedge P&L (part 3).

**Part 1. Price in BRL per saca** (`src/pricing.py`)

- Coffee: US cents/lb × 1.32277 × PTAX = BRL/saca (60 kg = 132.28 lb)
- Soy: US cents/bu × 0.0220462 × PTAX = BRL/saca (60 kg = 2.2046 bu)

Since BRL price = USD price × FX, the log change splits exactly into a commodity part and an FX part (`outputs/02_decomposition_annual.png`). Weekly correlation between commodity and FX is about −0.25 for both: when the real weakens, USD prices of Brazilian exports tend to fall, a partial natural hedge.

**Part 2. Basis** (`src/basis.py`)

Basis = CEPEA spot − futures converted to BRL/saca, daily, inner join with no forward fill. Monthly seasonality is computed after removing each year's average so a single extreme year does not drive the pattern. Shock windows: coffee Jul–Dec 2021, soy Jan–Jun 2022, compared with the same months in all other years.

**Part 3. Hedge simulation** (`src/hedge.py`)

For each start date *t*, buy at CEPEA spot, sell at *T* = last trading day on or before *t* + 90.

- Unhedged: 10,000 × (S_T − S_t)
- Futures only: short N contracts at *t*, buy back at *T*; P&L in USD converted at PTAX_T (FX open)
- Futures + FX: futures plus a short USD notional, which leaves exactly the change in basis
- h* = OLS slope of ΔS on ΔF (BRL/saca), the minimum-variance hedge ratio
- Out-of-sample: h* fitted on windows ending before 2021-01-01, tested on windows starting after
- Futures P&L uses the additive roll-adjusted series; the FX leg uses the real futures price as notional
- Liquidity check: drop windows that start or end on a day when the series sits in an illiquid expiring contract

**Volume and positioning** (`src/volume.py`)

- CFTC Commitments of Traders, disaggregated, futures only (weekly, positions as of Tuesday): open interest and net positions of producers/merchants, swap dealers and managed money, as % of open interest.
- Hedge size vs front-month daily volume (Yahoo, single contract, so it understates total exchange volume) and vs open interest, over the last 12 months.
- Does fund positioning predict prices? Managed-money net % of open interest vs the futures return over the next 13 weeks, starting the Friday the report is published. Quintile table in `outputs/volume_<commodity>_signal.csv`.

## Limitations

1. **Roll fix is an approximation (v2).** Without expired-contract data the hedge is simulated in whatever contract Yahoo holds, rolled on its last trading day; a real hedger would roll earlier, before first notice. Each roll gap estimate carries one day's real move (validated within ~1.5 pp on the contracts still listed). Dropping windows that start or end in an illiquid expiring contract moves the answer by 0–3 pp. A clean version needs paid contract-level data (exchange end-of-day files, Barchart, Databento).
2. **FX hedge is a proxy.** It shorts the USD notional at spot PTAX and ignores DOL/NDF forward points (CDI − SOFR carry), transaction costs and margin calls.
3. **Overlapping windows.** ~2,850 start dates, but each 90-day window overlaps the next ~62, so there are roughly 45 independent observations per commodity. Treat the percentages as point estimates.
4. **Timing mismatch.** CEPEA is a closing physical indicator, ICE/CBOT settle later, PTAX is fixed around 13h Brasília. This adds noise and lowers R².

## Next steps

- With contract-level data, simulate the hedge in the contract actually held, rolled a fixed number of days before first notice.
- Price the FX leg with real DOL futures / NDF forward points so the carry cost of hedging shows up in the result.
- Add a new commodity (e.g. corn, B3 or CBOT) by adding one entry to `src/config.py`.

## Risk ahead and daily update

The [web page](https://gabriel-chineli.github.io/commodity-hedge-brazil/#risk) rebuilds itself every weekday at 08:00 Brasília with D-1 data (`.github/workflows/daily.yml` → `update.py`). Its "Risk ahead" tab is not a price forecast. It shows:

- **Futures curve:** every listed ICE KC / CBOT ZS contract month (Yahoo per-contract tickers such as `KCH27.NYB`), converted to BRL/saca at today's PTAX. That is the price a buyer can lock today for each delivery month.
- **90-day result distribution** for 10,000 sacas bought today, unhedged, futures only and futures + dollar: every historical 90-day window since 2015 applied to today's prices, with zero drift and scaled by today's volatility (EWMA, λ = 0.94, mean-reverting with a 3-month half-life). One common scale factor keeps the joint behaviour of physical, futures and FX intact.
- **24-month price band:** 10,000 block-bootstrapped paths of volatility-standardised daily shocks.

**Data sources in the robot.** Futures from the Yahoo chart API, PTAX from Banco Central SGS (official), CEPEA D-1 from CEPEA's own public widget, which works even though the site blocks scripted downloads of the full history. The CEPEA history never enters the repo: it travels once as a repository secret and then lives in the private Actions cache, growing by one value a day. Nothing is committed daily; the page is deployed as a Pages artifact.

**One-time setup (repo owner):**
1. Settings → Pages → Source: **GitHub Actions**.
2. With the two CEPEA `.xls` files in `data/raw/`, run `python -m src.cepea_live --seed-out` and save the output as the repository secret `CEPEA_SEED` (Settings → Secrets and variables → Actions). Without it, the page still updates futures, PTAX and the curve, but skips the CEPEA-based parts.
3. Actions → daily-update → Run workflow, once.

Locally: `python update.py` runs the whole pipeline.

## Repository structure

```
commodity-hedge-brazil/
├── data/
│   ├── raw/          downloaded series (not in the repo, see Data)
│   └── processed/    BRL/saca price panels (generated)
├── src/
│   ├── config.py     commodity settings (ticker, unit conversion, contract size)
│   ├── fetch.py      downloads and caches futures (OHLCV) and PTAX
│   ├── rolls.py      contract-switch detection, roll-adjusted series, validation
│   ├── pricing.py    BRL/saca conversion and commodity vs FX decomposition
│   ├── plots.py      part 1 charts
│   ├── basis.py      CEPEA loader, basis, seasonality, shocks
│   ├── hedge.py      90-day simulation, hedge ratio, robustness checks, v1 vs v2
│   ├── volume.py     CFTC COT positioning, liquidity vs hedge size
│   ├── forward.py    futures curve, forward 90-day risk, 24-month band
│   └── cepea_live.py CEPEA D-1 from the official widget + history store
├── notebooks/
│   └── analysis.ipynb
├── outputs/          charts, tables and findings notes
├── docs/             visual summary page (GitHub Pages)
├── .github/workflows/daily.yml
├── update.py
└── run_part1.py
```

The engine lives in `src/`. A new commodity is one more entry in `config.py`.

## How to run

```bash
pip install -r requirements.txt

python run_part1.py               # part 1: downloads futures + PTAX, BRL prices, decomposition
python -m src.rolls               # roll table, validation vs listed contracts, v1 vs v2 chart
# put the two CEPEA files in data/raw/ first (see Data)
python -m src.basis               # part 2: basis vs CEPEA
python -m src.hedge --commodity coffee
python -m src.hedge --commodity soy
python -m src.volume              # CFTC COT + liquidity (downloads COT)
pip install notebook && jupyter notebook notebooks/analysis.ipynb
```

Run commands from the repository root.

## Data

| Series | Source |
|---|---|
| Arabica coffee futures `KC=F` (US cents/lb) | Yahoo Finance chart API |
| Soybean futures `ZS=F` (US cents/bu) | Yahoo Finance chart API |
| USD/BRL PTAX, selling rate | Banco Central do Brasil, SGS series 1 |
| Commitments of Traders, disaggregated, futures only (coffee 083731, soybeans 005602) | CFTC Public Reporting API |
| Arabica coffee physical, São Paulo (BRL/saca) | CEPEA/ESALQ-USP indicator |
| Soybean physical, Paranaguá (BRL/saca) | CEPEA/ESALQ-USP indicator |

**Raw data is not included in this repository.** Futures and PTAX are downloaded automatically; CEPEA needs a manual step.

1. **Futures, PTAX and COT:** `python run_part1.py` downloads futures and PTAX from the Yahoo Finance chart API and the Banco Central SGS API; `python -m src.volume` downloads COT from the CFTC. All are cached in `data/raw/`.
2. **CEPEA (manual):** the site blocks scripts, so download the historical series as Excel from [cepea.org.br](https://www.cepea.org.br/br/indicador/cafe.aspx) (arabica coffee indicator) and [cepea.org.br](https://www.cepea.org.br/br/indicador/soja.aspx) (soybean indicator, **Paranaguá**, not Paraná). Save them as:
   - `data/raw/cepea_cafe_arabica.xls`
   - `data/raw/cepea_soja_paranagua.xls`

   The files fail xlrd's corruption check; `basis.py` loads them with `ignore_workbook_corruption=True`.
3. Then run parts 2 and 3 as in "How to run".

Physical price data: **Source: CEPEA/ESALQ-USP** (Centro de Estudos Avançados em Economia Aplicada). Futures prices are from Yahoo Finance, exchange rates from the Banco Central do Brasil and positions from the U.S. Commodity Futures Trading Commission. All data belongs to its respective sources; this repository only publishes code, aggregated results and charts.
