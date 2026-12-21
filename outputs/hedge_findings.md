# Part 3 – Hedge simulation (buy physical, sell 90 days later), 2015 → Dec 2026

Code: `src/hedge.py` (`python -m src.hedge --commodity coffee|soy`). Input: `outputs/basis_<c>_daily.csv` from part 2.
One simulation per start date (~2,850 per commodity). Exit = last trading day on or before t+90.
Position: coffee 10,000 sacas (35 ICE contracts), soy 1,000,000 sacas = one Panamax cargo (441 CBOT contracts).

**Risk is measured in % of the position value at the start of each window.** In BRL, windows starting
2021+ carry 97% of coffee's variance and 60% of soy's, because variance grows with the square of the price.
Futures P&L uses the v2 roll-adjusted series (`src/rolls.py`).

| | Coffee (CEPEA arabica vs ICE KC) | Soy (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Std of 90-day result, unhedged | 15.5% of position | 10.3% |
| Variance cut, futures only (FX open) | **46%** (2015–20 −30%, 2021–26 70%) | **does not reduce** (−4%; 1%, −15%) |
| Variance cut, futures + FX, whole contracts | **69%** (2015–20 40%, 2021–26 76%) | **47%** (56%, 27%) |
| Same, fractional contracts | 68% | 47% |
| Same, measured in BRL (old metric) | 72% | 33% |
| v1 raw Yahoo vs v2 | 75% → 69% | 46% → 47% |
| Optimal ratio h* (in-sample) | 0.71 (0.58, 0.77) | 0.81 (0.85, 0.69) |
| Out of sample (h* fit to 2015–20, tested 2021+) | h*=0.55: 76% vs 76% at 1:1 | h*=0.96: 28% vs 27% at 1:1 |
| Only windows starting and ending on liquid days | 71% (1,154 of 2,848 windows) | 46% (1,582 of 2,846) |
| Rounding: 35 vs 36 coffee contracts | 69% vs 66% | 440 vs 441: 47% vs 47% |

Tables: `<c>_hedge_summary.csv`, `<c>_hedge_periods.csv`, `<c>_hedge_rounding.csv`, `<c>_hedge_v1_vs_v2.csv`.

## What the numbers say
- **Soy: CBOT alone removes a natural hedge.** CBOT and the dollar move in opposite directions (−0.27 weekly, −0.39 over
  90 days), so physical soy in reais is already partly hedged. Selling CBOT alone removes the commodity risk and that
  cushion, leaving the dollar and the Paranaguá premium open. In variance CBOT is the bigger driver (86% vs 50% for the
  dollar, covariance −36%); the 76% "dollar share" is a level fact (Jan 2015 → Dec 2026), not a variance fact.
- **Coffee shows the same mechanism over time.** 2015–20: ICE vs dollar −0.32 over 90 days, ICE alone −30%.
  2021–26: +0.07, ICE alone 70%.
- **Soy hedge weakened after 2021** (56% → 27%): the Paranaguá premium swung on its own (2022 crop failure, record 2023 crop).
- **h* is unstable and does not beat 1:1 out of sample.** Coffee h* < 1 because the Brazilian discount to NY widens in
  reais when NY rises (more like a % than a fixed c/lb differential). Policy band 75–100%, no re-optimising.

## Limitations / guesses
- Futures data: Yahoo continuous front month; 37% coffee / 25% soy days are an expiring, illiquid contract; roll estimate
  1.4 pp off on the one checkable coffee roll; soy Jul–Sep front month is old crop. The robot now archives listed
  contracts daily (`src/listed_store.py`).
- No carry: stock financing at CDI and forward points on the short dollar (CDI − SOFR) are ignored; FX leg is a spot-PTAX proxy.
- Windows overlap (63 trading days each): ~45 independent observations per commodity, ~23 per period.
- Timing mismatch: CEPEA closing, ICE/CBOT settle and PTAX (~13h) are not simultaneous.
