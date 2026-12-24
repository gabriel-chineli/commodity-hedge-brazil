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


# ---- charts in both languages
def test_every_chart_has_both_languages():
    img = ROOT / "docs" / "img"
    en = [i["src"] for i in _soup().select('img[data-l="en"]')]
    pt = [i["src"] for i in _soup().select('img[data-l="pt"]')]
    assert len(_soup().find_all("img")) == len(en) + len(pt)
    assert pt == [s.replace(".png", "_pt.png") for s in en]
    missing = [s for s in en + pt if not (img / Path(s).name).exists()]
    assert not missing, missing


ENGLISH = re.compile(r"\b(unhedged|hedged|by|the|futures|price|years?|range|contracts|variance|start|dates?|today|"
                     r"mean|frost|rally|crop|history|soybeans|coffee|change|and|of|if)\b", re.I)


@pytest.fixture
def chart_texts(monkeypatch):
    """Collect every text of every figure at the moment it is saved, by file name."""
    from matplotlib.figure import Figure
    from matplotlib.text import Text
    seen = {}

    def grab(fig, path, **k):
        fig.canvas.draw()
        seen[Path(path).name] = [t.get_text() for t in fig.findobj(Text) if t.get_text().strip()]
    monkeypatch.setattr(Figure, "savefig", grab)
    return seen


def test_portuguese_charts_have_no_english_words(chart_texts):
    import numpy as np
    import pandas as pd
    from src import basis, carry, forward, hedge, plots, volume
    idx = pd.bdate_range("2019-01-01", "2023-12-29")
    rng = np.random.default_rng(0)
    walk = lambda s: 100 * np.exp(np.cumsum(rng.normal(0, s, len(idx))))
    df = pd.DataFrame({"usc": walk(0.01), "usdbrl": walk(0.005) / 20, "cepea": walk(0.01) * 5}, index=idx)
    df["brl_bag"] = df["usc"] * 1.32277 * df["usdbrl"]
    df["basis"] = df["cepea"] - df["brl_bag"]
    df["basis_pct"] = df["basis"] / df["brl_bag"] * 100
    for c in ("coffee", "soy"):
        basis.plot(c, df, basis.seasonality(df, "basis_pct"))
        res = hedge.simulate(hedge.prepare_panel(df, c), c)
        hedge.plot_all(res, {"2015-2026": hedge.ratio_curve(res)}, hedge.optimal_hedge_ratio(res), c)
        carry.plot(c, res, pd.DataFrame({"max_draw_fut_fx_pct": res["unhedged_pct"].abs()}))
        pos = pd.DataFrame({"oi": 2e5, "mm_net_pct_oi": 5.0, "pm_net_pct_oi": -9.0}, index=idx[::5])
        fut = pd.DataFrame({"volume": 1e4, "illiquid": False}, index=idx)
        volume.plot(c, fut, pos, {"sacas": 10_000, "hedge_contracts": 35, "hedge_pct_of_daily_volume": 0.24})
        fan = pd.DataFrame({k: 1000.0 for k in ("p5", "p25", "p75", "p95")}, index=idx[-50:])
        curve = pd.DataFrame({"delivery": idx[-3:], "brl_bag": 1000.0})
        stats = {k: {"p5_brl": -1e6} for k in ("unhedged", "hedge_fut_fx")}
        forward.plot_outlook(c, df, curve, fan, "pt")
        forward.plot_pnl(c, res[["unhedged", "hedge_fut_fx"]],
                         {"contracts": 35, "sacas": 10_000, "n_scenarios": 2848, "stats": stats}, "pt")
    df["brl_bag_fx_fixed"] = df["brl_bag"]
    plots.plot_brl_prices({"coffee": df, "soy": df})
    dec = pd.DataFrame({"commodity": 0.1, "fx": 0.1, "total": 0.2}, index=[2019, 2020])
    plots.plot_annual_decomposition({"coffee": dec, "soy": dec})
    pt = {n: t for n, t in chart_texts.items() if n.endswith("_pt.png")}
    on_page = {Path(i["src"]).name for i in _soup().select('img[data-l="pt"]')}
    assert on_page <= set(pt), on_page - set(pt)
    # "hedge", "hedge ratio" and "managed money" are the terms used in Portuguese too
    bad = {n: [x for x in t if ENGLISH.search(x)] for n, t in pt.items()}
    assert not {n: x for n, x in bad.items() if x}


def test_overdue_source_fails_the_run():
    import update
    src = {"cepea_soy": {"lag_business_days": 3}, "futures_coffee": {"lag_business_days": 9},
           "cftc_soy": {"lag_business_days": 9}, "ptax": {"lag_business_days": None}}
    assert update.overdue_sources(src) == ["futures_coffee", "ptax"]


def test_workflow_blocks_publication_when_tests_fail():
    text = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
    build, deploy = text.index("\n  build:"), text.index("\n  deploy:")
    assert "needs: tests" in text[build:deploy]
    assert build < text.index("pytest -q tests/test_page.py") < text.index("upload-pages-artifact")
    assert "needs: build" in text[deploy:]


def test_portuguese_hedge_charts_name_the_commodity(chart_texts):
    import numpy as np
    import pandas as pd
    from src import hedge
    idx = pd.bdate_range("2019-01-01", "2023-12-29")
    rng = np.random.default_rng(1)
    df = pd.DataFrame({k: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx)))) for k in ("usc", "usdbrl", "cepea")}, index=idx)
    res = hedge.simulate(hedge.prepare_panel(df, "soy"), "soy")
    curves = {"2015-2026": hedge.ratio_curve(res), "2021-2026": hedge.ratio_curve(hedge.period(res, "2021-2026"))}
    hedge.plot_all(res, curves, hedge.optimal_hedge_ratio(res), "soy")
    for name, texts in chart_texts.items():
        assert any(t.startswith("Soja: " if name.endswith("_pt.png") else "Soybeans: ") for t in texts), name
