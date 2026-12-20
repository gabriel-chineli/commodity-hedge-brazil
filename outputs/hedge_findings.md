# Part 3 – Hedge simulation (10,000 sacas, buy physical, sell 90 days later), 2015 → Dec 2026

Code: `src/hedge.py` (`python -m src.hedge --commodity coffee|soy`). Input: `outputs/basis_<c>_daily.csv` from part 2.
One simulation per start date (~2,850 per commodity). Exit = last trading day on or before t+90.

| | Coffee (CEPEA arabica vs ICE KC) | Soy (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Contracts at 1:1 | 35 (exact 35.3) | 4 (exact 4.4) |
| Std of 90-day result, unhedged | R$ 2.09 mn | R$ 0.12 mn |
| Variance cut, futures only (FX open) | **71%** | **−4%** (no help) |
| Variance cut, futures + FX, 1:1 | **78%** | **34%** |
| Optimal ratio h* (in-sample) | 0.76 → cuts 86% | 0.68 → cuts 43% |
| Out of sample (h* fit to 2015–20, tested 2021+) | h*=0.54: 79% vs 79% at 1:1 | h*=1.08: 15% vs 21% at 1:1 |
| Excluding windows with a roll-jump day | 82% (h*=0.78) | 41% (h*=0.75) |

## Headline
Coffee: a 1:1 ICE + dollar hedge cut the variance of the 90-day result by ~78%; what's left is basis. Soy: the same hedge only cut ~34%, because the Paranaguá premium moves on its own (harvest, China demand, 2022 crop failure).

## What the numbers say
- **FX is half the soy story.** Shorting CBOT alone did nothing for soy (−4%): BRL soy price is CBOT × premium × dollar, and the dollar part stays open. For coffee the ICE leg does most of the work (71%) and the dollar adds 7pp.
- **Why coffee h* ≈ 0.76:** CEPEA arabica trades at ~81% of ICE in BRL (lower grade, part 2). If the discount is roughly a fixed %, physical moves ~0.8 R$ for each 1 R$ of futures, so a 100% hedge over-hedges. h* is roughly the price ratio, not a magic number.
- **But 100% vs h* barely matters out of sample for coffee** (79% either way), and for soy the train-period h* was worse than 1:1. Takeaway for an interview: the minimum-variance ratio is unstable; a firm would pick a policy ratio (e.g. 75–100%) and not re-optimise.
- **Basis risk grows with price.** Hedged coffee results were tiny until 2020 and reach ± R$ 5 mn in 2025–26 because basis in R$/saca scales with the price level.

## Limitations / guesses
- Yahoo continuous series jumps on rolls (v1). Dropping windows that contain a >4σ futures day moves the answer by 4–7pp only, so rolls are not driving the result. Some flagged days are real shocks (July 2021 frost).
- The "futures + FX" hedge is a proxy (short futures converted at each day's PTAX): ignores DOL/NDF forward points (CDI − SOFR carry), costs, margin calls.
- Windows overlap (63 trading days each): ~45 independent observations per commodity, not 2,850. Treat the % as point estimates.
- Timing mismatch: CEPEA closing, ICE/CBOT settle and PTAX (~13h) are not simultaneous; adds noise and lowers R².
