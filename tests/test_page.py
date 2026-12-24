"""The web page says the same thing in English and Portuguese, and every live value has a source.

1. Every element marked data-l="en" has a Portuguese twin right after it (and vice versa).
2. Each EN/PT pair contains the same numbers once the decimal and thousands separators are
   normalised ("1,234.5" == "1.234,5"). Only the words may differ.
3. Every data-k path the page asks for exists in docs/data/latest.json.
4. The headline variance cuts are never typed into the text (they would go stale), and the page and
   the PDF round them the same way.
"""
import json
import re
from pathlib import Path

import pytest

from src.rounding import half_up

bs4 = pytest.importorskip("bs4")

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "docs" / "index.html").read_text()
LATEST = json.loads((ROOT / "docs" / "data" / "latest.json").read_text())

NUM = re.compile(r"(?<![\w.,])[−\-+]?\d[\d.,]*")


def _soup():
    return bs4.BeautifulSoup(HTML, "html.parser")


def _pairs():
    out = []
    for en in _soup().find_all(attrs={"data-l": "en"}):
        sib = en.find_next_sibling()
        if sib is not None and sib.get("data-l") == "pt" and sib.name == en.name:
            out.append((en, sib))
        else:
            out.append((en, None))
    return out


def _numbers(text: str, lang: str) -> list[float]:
    if lang == "pt":   # "10 mil sacas" = 10,000; "1 milhão" = 1,000,000; "1º vencimento" = front month
        text = re.sub(r"(\d+) milh(ão|ões)\b", lambda m: m.group(1) + ".000.000", text)
        text = re.sub(r"(\d+) mil\b", lambda m: m.group(1) + ".000", text)
        text = re.sub(r"\d+º", "", text)
    else:
        text = re.sub(r"(\d+) million\b", lambda m: m.group(1) + ",000,000", text)
        text = re.sub(r"\b\d+(st|nd|rd|th)\b", "", text)
    vals = []
    for tok in NUM.findall(text):
        t = tok.replace("−", "-").rstrip(".,")
        if lang == "pt":
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
        try:
            vals.append(round(float(t), 6))
        except ValueError:
            continue
    return sorted(vals)


def test_every_english_element_has_a_portuguese_twin():
    missing = [str(en)[:90] for en, pt in _pairs() if pt is None]
    assert not missing, missing
    n_en = len(_soup().find_all(attrs={"data-l": "en"}))
    n_pt = len(_soup().find_all(attrs={"data-l": "pt"}))
    # a lone PT note ("chart labels are in English") is the only allowed extra
    assert n_pt - n_en == len(_soup().select('p.note[data-l="pt"]'))


def test_same_numbers_in_both_languages():
    diffs = []
    for en, pt in _pairs():
        if pt is None:
            continue
        a, b = _numbers(en.get_text(" "), "en"), _numbers(pt.get_text(" "), "pt")
        if a != b:
            diffs.append((en.get_text(" ")[:80], sorted(set(a) ^ set(b))))
    assert not diffs, "\n".join(f"{t!r}: {d}" for t, d in diffs)


def _get(path):
    v = LATEST
    for k in path.split("."):
        if not isinstance(v, dict) or k not in v:
            return None
        v = v[k]
    return v


def test_every_live_value_has_a_source():
    keys = {el["data-k"] for el in _soup().find_all(attrs={"data-k": True})}
    missing = sorted(k for k in keys if _get(k) is None)
    assert not missing, missing


def test_headline_numbers_are_live():
    """A sentence quoting a headline variance cut must use data-k, or be dated ("December 2026")."""
    soup = _soup()
    for el in soup.select("script, style, [data-k]"):
        el.decompose()
    vr = LATEST["historical"]["variance_reduction"]
    typed = {f"{half_up(vr[c]['hedge_fut_fx'] * 100)}%" for c in vr}
    texts = [el.get_text(" ") for el in soup.select("p, li, dd, td, .sub")]
    texts += [m.get("content", "") for m in soup.find_all("meta")]
    bad = [t[:120] for t in texts if any(re.search(rf"(?<!\d){n}", t) for n in typed)
           and "December 2026" not in t and "dezembro de 2026" not in t]
    assert not bad, bad


@pytest.mark.parametrize("v,dec,expected", [(0.685, 0, "69"), (0.675, 0, "68"), (0.6849, 0, "68"),
                                            (0.1565, 1, "15.7"), (0.1025, 1, "10.3")])
def test_page_and_pdf_round_like_the_browser(v, dec, expected):
    import update
    from src import onepager
    assert str(half_up(v * 100, dec)) == expected
    assert update._fmt(v, "pct1" if dec else "pct", "en") == onepager._pct(v, "en", dec) == expected + "%"


def _note_texts(lang):
    from src import onepager
    t = onepager.content(LATEST, lang)
    return t, [t["lede"], *(txt for _, txt in t["findings"])]


def test_one_pager_uses_page_numbers():
    from src import onepager
    vr = LATEST["historical"]["variance_reduction"]
    for lang in ("en", "pt"):
        t, texts = _note_texts(lang)
        assert len(t["findings"]) == 3
        for c in ("coffee", "soy"):
            assert onepager._pct(vr[c]["hedge_fut_fx"], lang) in texts[0]


def test_one_pager_same_table_in_both_languages():
    en, pt = _note_texts("en")[0]["rows"], _note_texts("pt")[0]["rows"]
    norm = lambda rows: [(a.replace(",", "."), b.replace(",", "."), kind) for _, a, b, kind in rows]
    assert norm(en) == norm(pt)


def test_one_pager_is_a_single_page(tmp_path):
    from src import onepager
    for lang in ("en", "pt"):
        raw = onepager.render(LATEST, lang, tmp_path / f"o-{lang}.pdf").read_bytes()   # raises if it overflows
        assert raw[:4] == b"%PDF" and raw.count(b"/Type /Page\n") == 1


# ---- reference dates and the closed study sample
def test_reference_dates_are_defined_once():
    import update
    from datetime import datetime, timezone
    as_of = {"futures": {"coffee": "2026-12-23", "soy": "2026-12-23"}, "ptax": "2026-12-24",
             "cepea": {"coffee": "2026-12-23", "soy": "2026-12-23"}}
    smp = {c: {"last_window_start": "2026-09-18", "last_window_end": "2026-12-17"} for c in ("coffee", "soy")}
    d = update.reference_dates(as_of, smp, datetime(2026, 12, 25, 1, 0, tzinfo=timezone.utc))
    assert d["report"] == "2026-12-24"                       # still the 24th in Brasília
    assert d["market"] == "2026-12-23"                       # PTAX alone being ahead does not count
    assert (d["last_window_start"], d["last_window_end"]) == ("2026-09-18", "2026-12-17")


def test_page_and_pdf_quote_the_same_dates():
    from src import onepager
    keys = {el["data-k"] for el in _soup().find_all(attrs={"data-k": True})}
    assert {"dates.report", "dates.market", "dates.last_window_end", "dates.study_end"} <= keys
    assert not any(k.startswith("as_of.") for k in keys)
    for lang in ("en", "pt"):
        t = onepager.content(LATEST, lang)
        assert t["date"] == onepager._date(LATEST["dates"]["report"], lang)
        for k in ("report", "market", "last_window_end", "study_end"):
            assert onepager._date(LATEST["dates"][k], lang) in t["source"]


def test_hedge_study_is_a_closed_sample():
    from src.config import STUDY_END
    assert LATEST["dates"]["study_end"] == STUDY_END >= LATEST["dates"]["last_window_end"]


def test_whole_contracts_are_the_headline_and_fractional_is_labelled():
    vr = LATEST["historical"]["variance_reduction"]["coffee"]
    assert (half_up(vr["hedge_fut_fx"] * 100), half_up(vr["hedge_fut_fx_exact"] * 100)) == (69, 68)
    for el in _soup().select('[data-k$="hedge_fut_fx_exact"]'):
        text = (el.find_parent("tr") or el.find_parent(attrs={"data-l": True})).get_text(" ").lower()
        assert "theor" in text or "teor" in text or "teóric" in text
