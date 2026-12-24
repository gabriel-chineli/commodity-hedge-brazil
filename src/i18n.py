"""English and Portuguese versions of every chart: words, number format and file name.

Each plot function draws the same figure once per language. English keeps the original file name,
Portuguese adds "_pt" (coffee_margin.png / coffee_margin_pt.png); the page shows the one that matches
the selected language.
"""
from __future__ import annotations

from typing import Callable

LANGS = ("en", "pt")
SUFFIX = {"en": "", "pt": "_pt"}
TITLES = {"en": {"coffee": "Arabica coffee", "soy": "Soybeans"},
          "pt": {"coffee": "Café arábica", "soy": "Soja"}}
MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "pt": ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]}


def picker(lang: str) -> Callable[[str, str], str]:
    """L = picker(lang); L("Unhedged", "Sem hedge") returns the text in that language."""
    return lambda en, pt: pt if lang == "pt" else en


def num(x: float, spec: str, lang: str) -> str:
    """format(x, spec), with 1.234,5 instead of 1,234.5 in Portuguese."""
    t = format(x, spec)
    return t.translate(str.maketrans(",.", ".,")) if lang == "pt" else t


def number_axis(axis, spec: str, lang: str, prefix: str = "", suffix: str = "") -> None:
    from matplotlib.ticker import FuncFormatter
    axis.set_major_formatter(FuncFormatter(lambda x, _: (prefix + num(x, spec, lang) + suffix).replace("-", "−")))
