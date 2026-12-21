"""Unit conversions, contract counts and rounding at the boundaries."""
import math

import pytest

from src.config import COMMODITIES, LB_PER_KG, SOY_BUSHEL_KG
from src.hedge import whole_contracts
from src.pricing import brl_per_saca, contracts_for


def test_conversion_factors():
    # 60 kg = 132.277 lb; quote in US cents -> /100
    assert COMMODITIES["coffee"]["to_usd_per_bag"] == pytest.approx(1.32277, abs=1e-5)
    # 1 bu soy = 60 lb = 27.2155 kg -> 60 kg = 2.20462 bu
    assert SOY_BUSHEL_KG == pytest.approx(60 / LB_PER_KG, rel=1e-6)
    assert COMMODITIES["soy"]["to_usd_per_bag"] == pytest.approx(0.0220462, abs=1e-7)


def test_brl_per_saca():
    # coffee 200 USc/lb at R$5.00 = 2.00 USD/lb * 132.277 lb * 5 = R$1,322.77
    assert brl_per_saca(200.0, 5.0, "coffee") == pytest.approx(1322.77, abs=0.01)
    # soy 1,200 USc/bu at R$5.00 = 12 USD/bu * 2.20462 bu * 5 = R$132.28
    assert brl_per_saca(1200.0, 5.0, "soy") == pytest.approx(132.277, abs=0.01)


def test_contract_sizes():
    assert COMMODITIES["coffee"]["contract_size"] == 37_500   # lb, ICE "C"
    assert COMMODITIES["soy"]["contract_size"] == 5_000       # bu, CBOT


def test_contracts_for_default_positions():
    c = contracts_for(COMMODITIES["coffee"]["sacas"], "coffee")
    s = contracts_for(COMMODITIES["soy"]["sacas"], "soy")
    assert c == pytest.approx(35.27, abs=0.01)
    assert s == pytest.approx(440.92, abs=0.01)
    assert whole_contracts(c) == 35
    assert whole_contracts(s) == 441


def _sacas_for(contracts: float, commodity: str) -> float:
    return contracts / contracts_for(1, commodity)


@pytest.mark.parametrize("commodity,lo,hi", [("coffee", 35, 36), ("soy", 440, 441)])
def test_rounding_boundary(commodity, lo, hi):
    """Just below the half goes down, the half itself and above go up."""
    half = _sacas_for(lo + 0.5, commodity)
    assert whole_contracts(contracts_for(half * 0.9999, commodity)) == lo
    assert whole_contracts(contracts_for(half, commodity)) == hi
    assert whole_contracts(contracts_for(half * 1.0001, commodity)) == hi


def test_half_rounds_up_not_to_even():
    assert whole_contracts(440.5) == 441
    assert whole_contracts(36.5) == 37
    assert round(440.5) == 440  # the Python default this guards against


@pytest.mark.parametrize("commodity", list(COMMODITIES))
@pytest.mark.parametrize("k", [0.5, 2, 10])
def test_contracts_scale_linearly(commodity, k):
    base = contracts_for(10_000, commodity)
    assert contracts_for(10_000 * k, commodity) == pytest.approx(base * k)
    assert math.isclose(contracts_for(0, commodity), 0)
