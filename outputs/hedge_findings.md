# Part 3 – Hedge simulation (10,000 sacas, buy physical, sell 90 days later), 2015 → Dec 2026

Code: `src/hedge.py` (`python -m src.hedge --commodity coffee|soy`). Input: `outputs/basis_<c>_daily.csv` from part 2.
One simulation per start date (~2,850 per commodity). Exit = last trading day on or before t+90.

Futures P&L uses the v2 roll-adjusted series (`src/rolls.py`); v1 (raw Yahoo) shown for comparison.

| | Coffee (CEPEA arabica vs ICE KC) | Soy (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Contracts at 1:1 | 35 (exact 35.3) | 4 (exact 4.4) |
| Std of 90-day result, unhedged | R$ 2.09 mn | R$ 0.12 mn |
| Variance cut, futures only (FX open) | **64%** (v1 71%) | **−1%** (v1 −4%) |
| Variance cut, futures + FX, 1:1 | **72%** (v1 78%) | **33%** (v1 34%) |
| Mean hedged 90-day result | −R$ 120k (v1 −R$ 66k) | −R$ 9k (v1 +R$ 3k) |
| Optimal ratio h* (in-sample) | 0.73 → cuts 83% | 0.69 → cuts 41% |
| Out of sample (h* fit to 2015–20, tested 2021+) | h*=0.55: 77% vs 73% at 1:1 | h*=1.02: 20% vs 21% at 1:1 |
| Only windows starting and ending on liquid days | 75% (1,154 of 2,848 windows) | 33% (1,582 of 2,846) |

## Headline
Coffee: a 1:1 ICE + dollar hedge cut the variance of the 90-day result by ~72%; what's left is basis. Soy: the same hedge only cut ~33%, because the Paranaguá premium moves on its own (harvest, China demand, 2022 crop failure).

## What the numbers say
- **v2 roll fix lowers coffee by 6pp.** v1 credited the short hedge with the drop at each contract switch in an inverted curve (2023, 2025–26), which a hedger who rolls never earns. Soy barely changes.
- **FX is half the soy story.** Shorting CBOT alone did nothing for soy (−1%): BRL soy price is CBOT × premium × dollar, and the dollar part stays open. For coffee the ICE leg does most of the work (64%) and the dollar adds 8pp.
- **Why coffee h* ≈ 0.73:** CEPEA arabica trades at ~81% of ICE in BRL (lower grade, part 2). If the discount is roughly a fixed %, physical moves ~0.8 R$ for each 1 R$ of futures, so a 100% hedge over-hedges. h* is roughly the price ratio, not a magic number.
- **Out of sample h* is only a little better than 1:1 for coffee** (77% vs 73%), and for soy no better (20% vs 21%). Takeaway for an interview: the minimum-variance ratio is unstable; a firm would pick a policy ratio (e.g. 75–100%) and not re-optimise.
- **Basis risk grows with price.** Hedged coffee results were tiny until 2020 and reach ± R$ 5 mn in 2025–26 because basis in R$/saca scales with the price level.

## Limitations / guesses
- Roll fix (v2) is an approximation: no free source keeps expired contracts, so the hedge sits in whatever contract Yahoo holds and rolls on its last trading day. Gap estimate error ≈ one day's move (validated on still-listed contracts, outputs/roll_validation.csv).
- The "futures + FX" hedge is a proxy (short futures converted at each day's PTAX): ignores DOL/NDF forward points (CDI − SOFR carry), costs, margin calls.
- Windows overlap (63 trading days each): ~45 independent observations per commodity, not 2,850. Treat the % as point estimates.
- Timing mismatch: CEPEA closing, ICE/CBOT settle and PTAX (~13h) are not simultaneous; adds noise and lowers R².
