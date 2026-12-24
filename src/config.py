"""Commodity configuration. Adding a new commodity = adding one entry here.

Conversion to BRL per 60 kg bag ("saca"):
    brl_per_bag = futures_price * to_usd_per_bag * usdbrl

to_usd_per_bag turns the exchange quote into USD per 60 kg bag:
    coffee: quote in US cents/lb.  60 kg = 132.277 lb -> 1.32277 USD/bag per 1 c/lb
    soy:    quote in US cents/bu.  1 bu soy = 27.2155 kg -> 60 kg = 2.20462 bu
            -> 2.20462 / 100 = 0.0220462 USD/bag per 1 c/bu
"""

LB_PER_KG = 2.20462262
BAG_KG = 60.0
SOY_BUSHEL_KG = 27.2155422  # 60 lb bushel

START_DATE = "2015-01-01"

# The hedge study (part 3, carry and margin) uses trades closed by this date, the sample the README
# quotes. Prices, basis, scenarios and positioning keep updating daily. Without a closed sample each
# new window moves the headline by a few hundredths of a point, and coffee sits next to a rounding
# edge (68.54% on this date, 68.48% with data to 2026-12-23). To revise the study: move the date,
# rerun update.py and update the numbers in the two READMEs.
STUDY_END = "2026-12-18"

COMMODITIES = {
    "coffee": {
        "name": "Arabica coffee (ICE KC)",
        "yahoo_ticker": "KC=F",
        "yahoo_contract": "KC{code}{yy}.NYB",                 # listed contracts, e.g. KCH27.NYB
        "cftc_code": "083731",                              # CFTC COT market code
        "ticker": "KC=F",  # alias used by other modules
        "quote_unit": "USc/lb",
        "quote_unit_pt": "centavos de US$/lb",
        "to_usd_per_bag": BAG_KG * LB_PER_KG / 100,          # 1.32277
        "contract_size": 37_500,                            # lb per contract
        "contract_unit": "lb",
        "sacas": 10_000,                                    # simulated position (~600 t, ~R$17 mn at Dec 2026 prices)
    },
    "soy": {
        "name": "Soybeans (CBOT ZS)",
        "yahoo_ticker": "ZS=F",
        "yahoo_contract": "ZS{code}{yy}.CBT",                 # listed contracts, e.g. ZSF27.CBT
        "cftc_code": "005602",                              # CFTC COT market code
        "ticker": "ZS=F",  # alias used by other modules
        "quote_unit": "USc/bu",
        "quote_unit_pt": "centavos de US$/bushel",
        "to_usd_per_bag": BAG_KG / SOY_BUSHEL_KG / 100,     # 0.0220462
        "contract_size": 5_000,                             # bu per contract
        "contract_unit": "bu",
        "sacas": 1_000_000,                                 # 60,000 t = one Panamax cargo
    },
}

MONTH_CODES = {1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M",
               7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z"}

FX = {
    "name": "PTAX USD/BRL (BCB SGS series 1, selling rate)",
    "sgs_series": 1,
}
