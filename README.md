# commodity-hedge-brazil

**English** · [Português](README.pt-BR.md) · [Visual summary (web page)](https://gabriel-chineli.github.io/commodity-hedge-brazil/)

**How much price and FX risk does a Brazilian firm carry when it buys coffee or soybeans, and how much of it does an exchange hedge remove?**

## Project overview

*An independent quantitative study of how well exchange hedges work for Brazilian agricultural commodities, combining the physical exposure, international futures, FX risk and basis risk. It is research, not investment advice or a strategy validated for execution.*

A firm buys physical coffee or soybeans in Brazil and sells them 90 days later: **10,000 sacas** (60 kg bags) of coffee, about R$17 mn at the December 2026 CEPEA price, and **1,000,000 sacas** of soy, one Panamax cargo (60,000 t). I ran that trade for every trading day from January 2015 to December 2026 (about 2,850 start dates per commodity), with and without a hedge on ICE / CBOT and the dollar, using real CEPEA, Yahoo Finance, Banco Central and CFTC data.

**Risk is measured as a % of the position value at the start of each window.** In reais, coffee went from about R$450 a saca in 2015 to over R$2,000 in 2025, and variance grows with the square of the price. Measured in BRL, windows starting in 2021 or later carry 97% of coffee's variance and 60% of soy's, so a BRL-based "since 2015" number is really a 2021–2026 number. Every result below is in % of position, and also shown separately for 2015–2020 and 2021–2026.

A one-page PDF summary with the same numbers: [English](https://gabriel-chineli.github.io/commodity-hedge-brazil/one-pager-en.pdf) · [Português](https://gabriel-chineli.github.io/commodity-hedge-brazil/one-pager-pt.pdf).

The story, end to end, is in [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb). A one-page visual summary is at [gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/).

> **Read this first: the futures data is the weak point.** Free sources only keep contracts that are still listed, so the hedge runs on Yahoo's continuous front-month series (`KC=F`, `ZS=F`), roll-adjusted by this project (v2). That series sits in the expiring contract until its last trading day: on **37% of coffee days and 25% of soy days** it is the price of a contract almost nobody trades, and only 1,154 of the 2,848 coffee windows start and end on liquid days. The roll adjustment was off by 1.4 pp on the one coffee roll that can be checked (−6.2% estimated vs −4.8% actual). For soy, July to September the front month is old crop, which nobody would use to hedge Brazilian beans. The daily robot now saves the full history of every listed contract every day (`src/listed_store.py`), so in about a year the project will have its own clean contract-by-contract series. Until then, treat the numbers as estimates with a few points of error.

## Executive summary

All numbers: 90-day windows starting January 2015 to September 2026, result as % of the position value, hedge in whole contracts. **The hedge study is a closed sample:** trades closed by 18 December 2026 (`STUDY_END` in `src/config.py`), so this README, the page and the PDFs show the same results. Prices, basis, scenarios and positioning on the page keep updating every weekday.

- **Coffee (10,000 sacas, 35 ICE contracts):** ICE + dollar cut the variance of the 90-day result by **69%**: 40% for windows starting 2015–2020, 76% for 2021–2026. Year by year it ranged from −63% to 92%, so the pooled number hides a lot.
- **Soy (1,000,000 sacas, 441 CBOT contracts):** CBOT alone **does not reduce risk** (−4%), because soy and the dollar move in opposite directions and selling CBOT removes that natural hedge. With the dollar leg: **47%** (56% before 2021, 27% after).
- **Hedge ratio:** the minimum-variance ratio (0.71 coffee, 0.81 soy) moves between periods and did no better than 1:1 out of sample. A policy band beats re-optimising.
- **Carry and cash:** financing the stock at CDI costs about 2.5% of the position per 90 days; the short dollar earns most of it back in forward points (2.4% coffee, 1.8% soy). Margin calls are the binding constraint: the typical coffee window needed 13% of the position in cash before the sale, the worst (2024–25 rally) 82%.
- **Tail:** VaR 95% falls from 19.5% to 15.7% of the position for coffee and from 15.1% to 14.2% for soy. What the hedge leaves is basis risk.
- **Main caveat:** free data only has the rolling front month, roll-adjusted here, and the ~2,850 overlapping windows are about 45 independent periods. Treat every number as an estimate with a few points of error.

## Key findings

**1. For soy, a CBOT hedge without the dollar does not reduce risk, because it removes a natural hedge.**
Shorting CBOT against physical soy in Paranaguá **does not reduce the variance** of the 90-day result (−4%, i.e. slightly worse). Adding the dollar leg cuts it by **47%**. The reason is not that the dollar dominates the risk. In variance, CBOT is the bigger driver of the BRL price (86% of weekly variance, the dollar 50%, the covariance −36%). The point is that soy and the dollar move in opposite directions (correlation −0.27 weekly, −0.39 over 90 days): when the real weakens, CBOT tends to fall, so physical soy priced in reais already carries a partial natural hedge. Selling CBOT alone removes the commodity risk but also that cushion, and leaves the dollar and the Paranaguá premium uncovered. Coffee shows the same mechanism over time, plus a second cause: in 2015–2020 ICE alone made the result *worse* (−30%). Part of it is the dollar: ICE and the dollar moved against each other (−0.32), so even sized at its best ratio (0.44) the ICE-only hedge cut only 52%, against 84% for ICE + dollar at its best. The other part is size: that period's minimum-variance ratio was 0.58, so a 1:1 hedge over-hedged by about 70%; the same ICE-only hedge at 0.58 would have cut 47% instead of adding 30%. In 2021–2026, with no link between ICE and the dollar (+0.07) and h* at 0.77, ICE alone cut variance by 70%.

**2. For coffee, ICE + dollar removes about two thirds of the risk, but it depends on the period.**
A hedge with 35 ICE "C" contracts plus the USD notional of those contracts cut the variance of the 90-day result by **69%** over 2015–2026: **40%** in 2015–2020 and **76%** in 2021–2026. The standard deviation of the result went from 15.5% to 8.7% of the position value. What is left is basis risk. Measured in BRL the cut would read 72%, which is mostly the 2021–2026 number.

**3. For soy, the hedge worked better before 2021.**
CBOT + dollar cut variance by **56%** in 2015–2020 and only **27%** in 2021–2026, when the Paranaguá premium swung on its own (2022 crop failure, record 2023 crop, China demand). Over the whole period: **47%**.

**4. The "optimal" hedge ratio does not survive out of sample.**
The minimum-variance ratio (in % terms) is **0.71** for coffee and **0.81** for soy, and it moves between periods (coffee 0.58 → 0.77, soy 0.85 → 0.69). Fitted on 2015–2020 and tested on 2021–2026, it did no better than a plain 1:1 hedge: coffee 76% vs 76%, soy 28% vs 27%. Why coffee comes out below 1: on the desk, physical coffee is priced as "NY plus a differential" in cents per pound and hedged 1:1 in volume. h* < 1 just says the Brazilian discount to NY widened in reais when NY rose (it behaves more like a percentage than a fixed differential), so physical moved about R$0.7–0.8 for each R$1 of futures. A firm should set a policy band (say 75–100%), not re-optimise.

**5. Basis behaves very differently in each market.**

| | Coffee (CEPEA arabica, São Paulo vs ICE KC) | Soy (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Average level | ~19% **below** ICE every year (lower grade: Brazilian natural vs washed arabica) | −3% to +13% by year, usually a premium |
| Seasonality (detrended) | Small, ~5 pp | Strong, ~11 pp: lowest Mar–May (harvest), highest Sep–Oct |
| Shock | 2021 frost: shock was in the flat price. Basis widened briefly in July, then normalised. ICE hedge worked. | 2022 crop failure: premium stayed at +6% through the harvest vs +2% normal. |

**6. Fixing the Yahoo roll made the coffee hedge look worse, which is the honest number.**
Yahoo's continuous series jumps when it switches contract months. v1 counted that jump as hedge P&L; a real hedger never earns it, because they hold the old contract up to the roll and the new one after. Removing the jumps (v2) lowered coffee's variance cut from 75% to **69%**. The jumps were not random noise: coffee was in contango until 2021 (the series jumped up at each switch, a fake loss for a short) and inverted in 2023 and 2025–26 (a fake gain), so they lined up with the price moves the hedge was supposed to offset. Soy barely moved (46% → 47%).

**7. The hedge is small next to market volume; positioning moves with price but does not predict it.**
35 coffee contracts are **0.24%** of a normal day's front-month volume (median 14.7k contracts in the last 12 months) and 0.02% of open interest. 441 soy contracts are **0.36%**. The hedge represents a small share of observed front-month volume, although execution costs and market impact cannot be fully assessed without bid-ask and order-book data. CFTC data shows the other side: producers and merchants are structurally net short (hedgers), funds swing between long and short. Weekly changes in fund positioning move with price (correlation **0.62** coffee, **0.63** soy), but the level of fund positioning has almost no link with the next 13 weeks of returns (**0.08** and **0.03**). Positioning tells you who is in the trade, not where the price goes.

**8. Carry eats most of the unhedged gain, the short dollar pays most of it back, and margin calls are the real constraint.**
Holding the stock for 90 days at CDI cost **2.5%** of the position on average (CDI averaged 10.4% a year; 2.8% per window in 2021–2026), which takes coffee's average unhedged result from +3.9% to **+1.4%** and soy's from +2.5% to **0.0%**. Selling the dollar forward instead of at spot earns the CDI − US rate differential on the dollar notional: **2.4%** for coffee (its notional is 1.23 times the position, since CEPEA trades ~19% below ICE) and **1.8%** for soy. Net of carry the hedged position averages −0.4% (coffee) and −0.6% (soy), and the variance cut barely moves (coffee 69%, soy 50% instead of 47%, because CDI swung from 2% to 15% a year over the sample). Cash is the catch: the short futures and dollar settle daily, the physical gain only turns into cash at the sale. The typical coffee window needed **13%** of the position in margin before the sale, 1 in 20 needed more than **50%**, the 2021 frost **56%** (R$6.0 mn on 10,000 sacas) and the 2024–25 rally **82%** (R$13.4 mn). Soy: median 7%, worst 37% (R$55 mn on a cargo, start December 2020). Details: `src/carry.py`, `outputs/<commodity>_carry_summary.csv`, `_carry_by_year.csv`.

**9. The 69% and 47% are averages over very different years, and the tail shrinks less than the variance.**
Computed separately for the windows starting in each complete year (2015–2025), coffee's variance cut ranged from **−63% (2018) to 92% (2024)**, median 52%; soy's from **−117% (2025) to 87% (2017)**, median 18%. The hedge added variance in 2 of 11 years for coffee and 3 for soy, mostly calm years when the flat price barely moved and basis was most of the risk. Historical VaR 95% (the loss 1 window in 20 exceeded) went from 19.5% to **15.7%** of the position for coffee and from 15.1% to **14.2%** for soy; ES 95% (average loss in the worst 5%) from 24.9% to 21.6% and from 17.7% to 16.5%. Cutting two thirds of the variance does not cut two thirds of the bad tail: what is left in the worst windows is basis shocks, and the unhedged side also keeps coffee's long price rise. Tables: `outputs/<commodity>_hedge_by_year.csv`, `_tail_risk.csv`.

### Summary table (90 days, start dates January 2015 → September 2026, risk in % of position value)

| | Coffee | Soy |
|---|---|---|
| Position | 10,000 sacas (~600 t) | 1,000,000 sacas (60,000 t, one Panamax) |
| Contracts at 1:1 | 35 ICE (exact 35.27) | 441 CBOT (exact 440.9) |
| Std of 90-day result, unhedged | 15.5% (2015–20: 9.6%, 2021–26: 19.8%) | 10.3% (11.1%, 8.9%) |
| Variance cut, futures only (FX open) | **46%** (2015–20: −30%, 2021–26: 70%) | **does not reduce** (−4%; 1%, −15%) |
| Variance cut, futures + FX, whole contracts | **69%** (2015–20: 40%, 2021–26: 76%) | **47%** (2015–20: 56%, 2021–26: 27%) |
| Same, fractional contracts (theoretical) | 68% | 47% |
| Same, measured in BRL instead of % | 72% | 33% |
| Minimum-variance ratio h* (in-sample) | 0.71 (0.58, 0.77) | 0.81 (0.85, 0.69) |
| Out of sample 2021–26: h* fitted on 2015–20 vs 1:1 | 76% vs 76% | 28% vs 27% |
| Only windows that start and end on liquid days | 71% | 46% |
| Hedge as % of daily front-month volume | 0.24% | 0.36% |

Whole vs fractional contracts: the futures + FX hedge uses whole contracts (35 coffee, 441 soy) and sells the USD notional of those contracts. The coffee cut is 68.54% with whole contracts and 67.80% with fractional ones. The cut-off date matters at that precision: with data to 23 December 2026 the whole-contract figure is 68.48%, which rounds to 68%, so read 68% and 69% as the same result. Rounding coffee up to 36 instead would give 66%; soy is the same at 440 or 441. Full tables: `outputs/<commodity>_hedge_periods.csv`, `_hedge_rounding.csv`, `_hedge_v1_vs_v2.csv`.

![Coffee 90-day result](outputs/coffee_pnl_timeseries.png)
![Soy 90-day result](outputs/soy_pnl_timeseries.png)
![Roll fix: v1 vs v2](outputs/rolls_v1_vs_v2.png)
![Coffee volume and positioning](outputs/volume_coffee.png)

## Interactive dashboard

[gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/), rebuilt every weekday with D-1 data, in English and Portuguese (EN/PT switch, or `?lang=pt`), light and dark.

- **Summary:** the question, the headline numbers, side-by-side table, year-by-year effectiveness, VaR / ES, carry and margin calls, method, limitations and a glossary.
- **Coffee / Soy:** the hedge result over time, the hedge ratio, margin calls, basis and seasonality, liquidity.
- **Appendix:** simulated 90-day scenarios from today's prices (clearly marked as a model, not history) and CFTC positioning.
- Under the intro, three reference dates (report generated, last market data, end of the last 90-day window) and a status line that shows whether every data source is current, which one failed if any (the page then keeps the last good data and says so), and the last complete update.

## Data sources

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

## Methodology

**Futures series, v2 roll fix** (`src/rolls.py`)

Free sources do not keep expired contracts (Yahoo returns "delisted" for `KCH25.NYB` and similar), so the series cannot be rebuilt contract by contract. Instead:

- Detect each contract switch in Yahoo's continuous series from volume, inside the delivery-month calendar (coffee H K N U Z, soy F H K N Q U X). Volume jumps on the expiring contract's last trading day; the price switches the next day. This finds every switch (62 coffee, 88 soy since mid-2014) and ignores real shocks like the July 2021 frost.
- Back-adjust: drop the price change on each switch day. Additive adjustment for hedge P&L (price changes equal what a fixed number of contracts earns when rolled), ratio adjustment for returns. Error per roll is one day's real move, with no systematic sign, instead of the calendar spread, which has one.
- Validate on contracts still listed: after the September 2026 switch Yahoo's series matched `KCZ26.NYB` on 98% of days; the estimated gap was −6.2% vs a true −4.8% (coffee) and −1.1% vs −0.9% (soy, `ZSF27.CBT`). See `outputs/roll_validation.csv`.
- Where each series is used: raw prices for BRL price levels (part 1) and basis (part 2), because the front contract's price on a given day is a real price; roll-adjusted for return volatility (part 1) and hedge P&L (part 3).

**Part 1. Price in BRL per saca** (`src/pricing.py`)

- Coffee: US cents/lb × 1.32277 × PTAX = BRL/saca (60 kg = 132.28 lb)
- Soy: US cents/bu × 0.0220462 × PTAX = BRL/saca (60 kg = 2.2046 bu)

Since BRL price = USD price × FX, the log change splits exactly into a commodity part and an FX part (`outputs/02_decomposition_annual.png`). In **levels**, between January 2015 (USD/BRL 2.69) and December 2026 (5.68), the dollar explains 58% of the rise in the BRL coffee price and 76% for soy; the share depends on the start date. In **variance**, which is what a hedge works on, the commodity leads: for soy, CBOT explains 86% of the weekly variance of the BRL price, the dollar 50%, and the covariance takes away 36%. Weekly correlation between commodity and FX is about −0.25 for both: when the real weakens, USD prices of Brazilian exports tend to fall, a partial natural hedge.

**Part 2. Basis** (`src/basis.py`)

Basis = CEPEA spot − futures converted to BRL/saca, daily, inner join with no forward fill. Monthly seasonality is computed after removing each year's average so a single extreme year does not drive the pattern. Shock windows: coffee Jul–Dec 2021, soy Jan–Jun 2022, compared with the same months in all other years.

**Part 3. Hedge simulation** (`src/hedge.py`)

For each start date *t*, buy Q sacas at CEPEA spot (Q = 10,000 coffee, 1,000,000 soy, set in `src/config.py`), sell at *T* = last trading day on or before *t* + 90.

- Unhedged: Q × (S_T − S_t)
- Futures only: short N whole contracts at *t*, buy back at *T*; P&L in USD converted at PTAX_T (FX open)
- Futures + FX: the same N contracts plus a short USD notional of those contracts, which leaves the change in basis. The theoretical version with fractional contracts is reported next to it
- **Risk metric:** each result is divided by the position value at the start, Q × S_t, so a window in 2016 and one in 2025 weigh the same. Variance cuts, h* and the out-of-sample test are all computed on these % results, for the full sample and for windows starting 2015–2020 and 2021–2026
- h* = OLS slope of ΔS/S_t on ΔF/S_t, the minimum-variance hedge ratio
- Out-of-sample: h* fitted on windows ending before 2021-01-01, tested on windows starting after
- Futures P&L uses the additive roll-adjusted series; the FX leg uses the real futures price as notional
- Liquidity check: drop windows that start or end on a day when the series sits in an illiquid expiring contract

**Volume and positioning** (`src/volume.py`)

- CFTC Commitments of Traders, disaggregated, futures only (weekly, positions as of Tuesday): open interest and net positions of producers/merchants, swap dealers and managed money, as % of open interest.
- Hedge size vs front-month daily volume (Yahoo, single contract, so it understates total exchange volume) and vs open interest, over the last 12 months.
- Does fund positioning predict prices? Managed-money net % of open interest vs the futures return over the next 13 weeks, starting the Friday the report is published. Quintile table in `outputs/volume_<commodity>_signal.csv`.

**Risk metrics, carry and cash** (`src/hedge.py`, `src/carry.py`)

- Effectiveness = 1 − var(hedged result) / var(unhedged result), results as % of position value; also computed separately for the windows starting in each calendar year.
- VaR 95% = minus the 5th percentile of the 90-day results; ES 95% = minus the average of the results at or below it. Historical, no distribution assumed, positive numbers are losses, same windows before and after the hedge.
- Carry: financing = (1 + CDI)^(business days) − 1 on the position value; forward points = USD notional × PTAX × ((1 + i_BRL) / (1 + i_USD) − 1), with CDI (SGS 12) and the 3-month T-bill (`^IRX`) fixed on the start date.
- Margin calls: daily settlement of the futures at each day's PTAX plus the dollar leg as a B3 dollar future; the largest cumulative outflow before the sale.
- Data checks before any of this: `src/integrity.py` (see Project architecture).

## Project architecture

```mermaid
flowchart LR
  subgraph Sources
    Y[Yahoo chart API<br/>KC=F, ZS=F, listed contracts, ^IRX]
    B[Banco Central SGS<br/>PTAX 1, CDI 12]
    C[CEPEA widget<br/>+ seeded history]
    F[CFTC COT]
  end
  subgraph Store["data/raw/ (Actions cache + private backup repo)"]
    R[(futures, PTAX, CDI,<br/>CEPEA store, listed archive, run log)]
  end
  subgraph Analysis["src/"]
    P[pricing / rolls<br/>BRL per saca, roll fix]
    BA[basis]
    H[hedge<br/>90-day windows, h*, by year, VaR/ES]
    CA[carry<br/>CDI, forward points, margin]
    V[volume]
    FW[forward<br/>scenarios]
    I[integrity checks]
  end
  Y & B & C & F --> R --> P --> BA --> H --> CA
  R --> V & FW & I
  H & CA & V & FW & I --> L[docs/data/latest.json] --> W[GitHub Pages]
```


```
commodity-hedge-brazil/
├── data/
│   ├── raw/          downloaded series (not in the repo, see Data sources)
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
│   ├── listed_store.py  daily archive of every listed futures contract
│   ├── cepea_live.py CEPEA D-1 from the official widget + history store
│   ├── carry.py      CDI financing, forward points, margin-call cash path
│   ├── onepager.py   one-page research note in PDF (EN, PT) from latest.json
│   ├── integrity.py  data checks (gaps, duplicates, scale, jumps, rolls)
│   ├── calendars.py  US and Brazilian market holidays (is a source late?)
│   └── persist.py    backup of data/raw/ to a private repository
├── assets/fonts/     Liberation Serif and Sans, used by the PDF note
├── tests/            unit tests (pytest): units, contracts, notional, P&L by leg, data checks
├── notebooks/
│   └── analysis.ipynb
├── outputs/          charts, tables and findings notes
├── docs/             visual summary page (GitHub Pages)
├── .github/workflows/daily.yml
├── update.py
└── run_part1.py
```

The engine lives in `src/`. A new commodity is one more entry in `config.py`.

### Scenarios (page appendix) and daily update

The [web page](https://gabriel-chineli.github.io/commodity-hedge-brazil/#appendix) rebuilds itself every weekday at 08:00 Brasília with D-1 data (`.github/workflows/daily.yml` → `update.py`). Its appendix ("Scenarios") is not a price forecast. It shows:

- **Futures curve:** every listed ICE KC / CBOT ZS contract month (Yahoo per-contract tickers such as `KCH27.NYB`), converted to BRL/saca at today's PTAX. That is the price a buyer can lock today for each delivery month.
- **90-day result distribution** for the same position bought today (10,000 sacas of coffee, 1,000,000 of soy), unhedged, futures only and futures + dollar: every historical 90-day window since 2015 applied to today's prices, with zero drift and scaled by today's volatility (EWMA, λ = 0.94, mean-reverting with a 3-month half-life). One common scale factor keeps the joint behaviour of physical, futures and FX intact.
- **24-month price band:** 10,000 block-bootstrapped paths of volatility-standardised daily shocks.

**Data sources in the robot.** Futures from the Yahoo chart API, PTAX from Banco Central SGS (official), CEPEA D-1 from CEPEA's own public widget, which works even though the site blocks scripted downloads of the full history. The CEPEA history never enters the repo: it travels once as a repository secret and then lives in the private Actions cache, growing by one value a day. The same cache keeps the archive of every listed ICE KC / CBOT ZS contract (`src/listed_store.py`): each run merges the full daily history Yahoo still serves for each listed month, so a contract's prices survive after it expires and Yahoo drops it. Nothing is committed daily; the page is deployed as a Pages artifact.

**Tests before publishing.** The unit tests run first; if they fail, nothing is built. After the update, the page and PDFs just generated are tested too (every live value filled, same numbers in both languages, headline and dates); if that fails, nothing is published and the last good page stays online. A failed run, or a source that stops bringing new data, ends red in Actions. The page also checks its own age in the reader's browser and shows an "outdated data" notice when the robot has not run for more than 4 days or market data is more than 4 business days old.

**Data persistence, integrity and status.** The Actions cache can be evicted (7 days unused, 10 GB cap), and the listed-contract archive cannot be downloaded again once a contract expires. So each run also copies `data/raw/` to a **private** backup repository (`src/persist.py`): restored and merged row by row before the update, saved after it, one commit a day and a `snapshot-YYYY-MM` tag a month. Archives are merged as a union, so a lost cache can never shrink the backup. After the refresh, `src/integrity.py` checks every series for missing values, duplicated or weekend dates, calendar holes, non-positive prices, one-day moves too big to be real, changes of scale and large roll gaps; an error fails the run. The page shows, per source, the latest date and whether it is current, behind or failed (in which case it keeps the last good data and says so), plus the last complete update, from a run log kept with the data. Yahoo's live intraday bar and Sunday-evening bars are dropped at download, so every price is a settle.

**One-time setup (repo owner):**
1. Settings → Pages → Source: **GitHub Actions**.
2. With the two CEPEA `.xls` files in `data/raw/`, run `python -m src.cepea_live --seed-out` and save the output as the repository secret `CEPEA_SEED` (Settings → Secrets and variables → Actions). Without it, the page still updates futures, PTAX and the curve, but skips the CEPEA-based parts.
3. Private backup: create a **private** repository (e.g. `commodity-hedge-data`) with a first commit, a fine-grained token with Contents read/write on that repository only, then add the repository variable `DATA_REPO` = `owner/name` and the secret `DATA_REPO_TOKEN` (Settings → Secrets and variables → Actions). Without them the run warns and the archive lives only in the cache.
4. Actions → daily-update → Run workflow, once.

Locally: `python update.py` runs the whole pipeline.

## Installation and execution

```bash
pip install -r requirements.txt

python run_part1.py               # part 1: downloads futures + PTAX, BRL prices, decomposition
python -m src.rolls               # roll table, validation vs listed contracts, v1 vs v2 chart
# put the two CEPEA files in data/raw/ first (see Data sources)
python -m src.basis               # part 2: basis vs CEPEA
python -m src.hedge --commodity coffee
python -m src.hedge --commodity soy
python -m src.volume              # CFTC COT + liquidity (downloads COT)
pip install notebook && jupyter notebook notebooks/analysis.ipynb
```

Run commands from the repository root. Tests: `pip install pytest && python -m pytest` (also run by the workflow on every push and pull request).

## Limitations

1. **Futures data (see the box at the top).** Without expired-contract data the hedge is simulated in whatever contract Yahoo holds, rolled on its last trading day; a real hedger would roll earlier, before first notice, and for soy would not use the July–September old-crop contract. Each roll gap estimate carries one day's real move (1.4 pp off on the one coffee roll that can be checked). Dropping windows that start or end in an illiquid expiring contract moves the answer by 1–2 pp. The robot now archives every listed contract daily (`data/raw/listed_<commodity>.csv`, kept in the private Actions cache); a paid source (exchange end-of-day files, Barchart, Databento) would fix it today.
2. **Carry and costs.** Carry (CDI financing, forward points at rates fixed on the start date; US rate = 3-month T-bill, since SOFR only starts in 2018) and margin calls (daily settlement, dollar leg as a B3 dollar future) are estimated in `src/carry.py` and reported next to the risk numbers, which keep the spot-PTAX dollar leg. Initial margin, brokerage, exchange fees, storage and bid-ask are not included: there is no free history for them.
3. **Overlapping windows.** ~2,850 start dates, but each 90-day window overlaps the next ~62, so there are roughly 45 independent observations per commodity. Treat the percentages as point estimates; the year-by-year range (finding 9) shows how wide the uncertainty really is.
4. **Timing mismatch.** CEPEA is a closing physical indicator, ICE/CBOT settle later, PTAX is fixed around 13h Brasília. This adds noise and lowers R².

## Next steps

- **Hedge in the contract a hedger would actually hold** (plan item 2.7), once the listed-contract archive has about a year: coffee rolled before first notice into the second month, soy in the November new-crop contract during the Brazilian harvest. Compare with the Yahoo-based series to measure how far off the v2 roll adjustment was.
- Add a new commodity (e.g. corn, B3 or CBOT) by adding one entry to `src/config.py`.

## References

- Johnson, L. (1960). The theory of hedging and speculation in commodity futures. *Review of Economic Studies*, 27(3).
- Ederington, L. (1979). The hedging performance of the new futures markets. *Journal of Finance*, 34(1). (Minimum-variance hedge ratio and variance reduction as effectiveness.)
- Hull, J. *Options, Futures, and Other Derivatives*. Chapters on hedging strategies, basis risk and interest-rate parity.
- Artzner, P., Delbaen, F., Eber, J.-M., Heath, D. (1999). Coherent measures of risk. *Mathematical Finance*, 9(3). (Expected shortfall.)
- Contract specifications: ICE Coffee "C" (37,500 lb), CBOT Soybeans (5,000 bu). Data documentation: CEPEA/ESALQ-USP indicators, Banco Central SGS (series 1 and 12), CFTC Commitments of Traders.

## Disclaimer

This is a historical simulation built for study. It is not investment advice or a ready-to-use hedging strategy: carry and margin calls are estimated, but transaction costs, initial margin and execution are left out, and the futures series is an approximation (see Limitations).
