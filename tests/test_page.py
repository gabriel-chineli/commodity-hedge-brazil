"""The web page says the same thing in English and Portuguese, and every live value has a source.

1. Every element marked data-l="en" has a Portuguese twin right after it (and vice versa).
2. Each EN/PT pair contains the same numbers once the decimal and thousands separators are
   normalised ("1,234.5" == "1.234,5"). Only the words may differ.
3. Every data-k path the page asks for exists in docs/data/latest.json.
"""
import json
import re
from pathlib import Path

import pytest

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


def test_one_pager_uses_page_numbers(tmp_path):
    from src import onepager
    for lang in ("en", "pt"):
        t = onepager.content(LATEST, lang)
        assert len(t["findings"]) == 3
        p = onepager.render(LATEST, lang, tmp_path / f"o-{lang}.pdf")
        assert p.read_bytes()[:4] == b"%PDF"
    vr = LATEST["historical"]["variance_reduction"]["coffee"]["hedge_fut_fx"]
    assert onepager._pct(vr, "en") in onepager.content(LATEST, "en")["findings"][1]
