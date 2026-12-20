# Part 2 – Basis (CEPEA physical − exchange futures in BRL), 2015 → Dec 2026

Basis = CEPEA spot (BRL/60kg) − Yahoo continuous futures × conversion × PTAX. Daily, inner join (2,909 coffee days).
Code: `src/basis.py` (`python -m src.basis`). Tables: `outputs/basis_<commodity>_*.csv`. Charts: `basis_<commodity>_timeseries.png`, `basis_<commodity>_seasonality.png`.

## Coffee (CEPEA arabica São Paulo vs ICE KC)
- Structural discount: physical trades ~19% below ICE all year (yearly avg −14% to −28%). Reason (interpretation): CEPEA is Brazilian natural arabica type 6 "bebida dura", ICE KC is washed arabica delivered in consumer countries. Quality + freight + origin, not an arbitrage.
- Harvest effect is small: after removing each year's level, basis is ~+2pp Jan–Apr (off-season) and ~−2pp Aug–Oct (right after harvest). ~4–5pp peak-to-trough.
- 2021 frost: the shock was in flat price, not in basis. Basis widened briefly in July (down to −25%, physical lagging the ICE spike), then went back to ~−17.5% from Aug to Dec. Shock window avg −18.2% vs −20.8% normal for those months (z +0.6). A hedger with ICE would have been protected.
- In BRL the basis gets much bigger as price rises (−R$100/bag in 2017, −R$445 in 2025): basis risk scales with price level.

## Soy (CEPEA Paranaguá vs CBOT ZS)
- Clear harvest effect: Paranaguá premium is ~+1% in Mar–May (Brazilian harvest, port flooded with soy) and ~+12% in Sep–Oct (off-season, US harvest pressure on CBOT). Detrended swing ~11pp.
- 2022 crop failure: premium was already high before (Q4 2021 avg +9.7%, peak ~+15% in Oct 2021) and stayed above normal in Jan–Jun 2022 (+6.0% vs +1.7% normal for those months, z +0.9). Short crop = firmer Brazilian premium during harvest, which normally kills it.
- 2023 was the opposite: record crop, basis negative (−3.3% avg).

## Preview for part 3
- Weekly change in physical vs change in futures (BRL): beta ≈ 0.58 for both, R² 0.79 coffee / 0.48 soy. Hints the optimal hedge ratio is well below 100%, but part of this is Yahoo roll jumps + timing mismatch (CEPEA vs ICE/CBOT close vs PTAX ~13h). Check in part 3.

## Guesses / limitations
- Shock windows are my choice: coffee Jul–Dec 2021, soy Jan–Jun 2022 (`SHOCKS` in basis.py).
- Yahoo continuous series jumps on rolls, so daily basis has artificial spikes on roll dates (v1 limitation).
- CEPEA .xls files fail xlrd's corruption check; loaded with `ignore_workbook_corruption=True` (data verified: first/last rows match).
