"""One rounding rule for every published number.

The page (JavaScript) rounds halves up: 68.5 -> 69. Python's format() rounds them to even: 68.5 -> 68.
Without this, the same 0.685 shows as 69% on the page and 68% in the PDF.
"""
from decimal import ROUND_HALF_UP, Decimal


def half_up(x: float, dec: int = 0) -> Decimal:
    """x with dec decimals, halves away from zero, as the browser does. repr() is the float as displayed."""
    return Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)
