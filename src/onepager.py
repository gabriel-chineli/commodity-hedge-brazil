"""One-page research note in PDF (English and Portuguese), built from docs/data/latest.json.

Same source as the web page, so the numbers always match the page and the README of the same
day. Written to docs/one-pager-en.pdf and docs/one-pager-pt.pdf by the daily robot.

Run: python -m src.onepager
"""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from src.rounding import half_up

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
FONTS = ROOT / "assets" / "fonts"
URL = "gabriel-chineli.github.io/commodity-hedge-brazil"
AUTHOR = "Gabriel Chineli"

# black and greys; the only colour marks the years when the hedge increased risk
INK, GREY, RULE, BAR, BAR_NEG = (HexColor(c) for c in ("#000000", "#4d4d4d", "#c4c4c4", "#404040", "#831c31"))
W, H = A4
MARGIN = 45
GAP = 20                               # between the text column and the table
TABLE_W = 196
TEXT_W = W - 2 * MARGIN - GAP - TABLE_W

MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"],
          "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                 "novembro", "dezembro"]}


# ---- number formats
def _pct(v: float, lang: str, dec: int = 0) -> str:
    t = str(half_up(abs(v) * 100, dec))
    if lang == "pt":
        t = t.replace(".", ",")
    return ("−" if v < 0 and half_up(abs(v) * 100, dec) else "") + t + "%"


def _num(v: float, lang: str, dec: int = 2) -> str:
    t = ("−" if v < 0 else "") + str(half_up(abs(v), dec))
    return t.replace(".", ",") if lang == "pt" else t


def _int(v: float, lang: str) -> str:
    t = f"{half_up(v):,}"
    return t.replace(",", ".") if lang == "pt" else t


def _mn(v: float, lang: str) -> str:
    return f"R$ {half_up(v / 1e6, 1)} milhões".replace(".", ",") if lang == "pt" else f"R${half_up(v / 1e6, 1)} mn"


def _date(s: str, lang: str) -> str:
    y, m, d = (int(x) for x in s[:10].split("-"))
    return f"{d} de {MONTHS['pt'][m - 1]} de {y}" if lang == "pt" else f"{d} {MONTHS['en'][m - 1]} {y}"


def _month(s: str, lang: str) -> str:
    y, m = (int(x) for x in s[:7].split("-"))
    return f"{MONTHS['pt'][m - 1]} de {y}" if lang == "pt" else f"{MONTHS['en'][m - 1]} {y}"


# ---- text and table
def content(d: dict, lang: str) -> dict:
    hist, carry = d["historical"], d["carry"]
    vr, per, yr = hist["variance_reduction"], hist["by_period"], hist["by_year"]
    tail, ex = hist["tail_risk"], hist["extras"]
    A, B, ALL = "2015-2020", "2021-2026", "2015-2026"
    cc, cs = carry["coffee"], carry["soy"]
    p = lambda v, dec=0: _pct(v, lang, dec)
    dt = {k: _date(v, lang) for k, v in d["dates"].items()}
    cof, soy, soy_cbot = vr["coffee"]["hedge_fut_fx"], vr["soy"]["hedge_fut_fx"], vr["soy"]["hedge_futures"]
    corr = _num(ex["soy"]["corr_futures_usd_90d"], lang)
    n = _int(round(per["coffee"][ALL]["windows"], -1), lang)
    yc, ys = yr["coffee"], yr["soy"]
    pair = lambda f: [f("coffee"), f("soy")]

    def rows(lab: list[str]) -> list:
        """(label, coffee, soy, kind): kind 'head' = group title, 'sub' = indented, '' = plain."""
        P = lambda c, k: per[c][k]
        vals = [
            None,
            pair(lambda c: p(vr[c]["hedge_futures"])),
            pair(lambda c: p(vr[c]["hedge_fut_fx"])),
            pair(lambda c: p(vr[c]["hedge_fut_fx_exact"])),
            pair(lambda c: p(P(c, A)["vr_fut_fx"])),
            pair(lambda c: p(P(c, B)["vr_fut_fx"])),
            None,
            pair(lambda c: p(P(c, ALL)["std_unhedged_pct"], 1)),
            pair(lambda c: p(P(c, ALL)["std_hedged_pct"], 1)),
            pair(lambda c: p(tail[c]["unhedged"]["var95_pct"], 1)),
            pair(lambda c: p(tail[c]["hedge_fut_fx"]["var95_pct"], 1)),
            None,
            pair(lambda c: p(carry[c]["financing_cost_mean_pct"], 1)),
            pair(lambda c: p(carry[c]["fwd_points_mean_pct"], 1)),
            pair(lambda c: p(carry[c]["margin_median_pct"])),
            pair(lambda c: p(carry[c]["margin_max_pct"])),
            None,
            pair(lambda c: _num(P(c, ALL)["h_star"], lang)),
            pair(lambda c: _int(ex[c]["contracts"], lang)),
        ]
        sub = {3, 4, 5}
        return [(l, *(v or ("", "")), "head" if v is None else "sub" if i in sub else "")
                for i, (l, v) in enumerate(zip(lab, vals, strict=True))]

    if lang == "en":
        cbot = (f"A CBOT hedge on its own left variance {p(-soy_cbot)} higher than no hedge at all."
                if soy_cbot < 0 else f"A CBOT hedge on its own cut variance by only {p(soy_cbot)}.")
        return {
            "kicker": "Commodity Hedge Brazil", "section": "Coffee and soybeans", "date": dt["report"],
            "title": "Coffee and soy hedging in Brazil: CBOT alone "
                     + ("does not cut soy risk" if soy_cbot < 0 else "does little for soy risk"),
            "byline": f"{AUTHOR}  |  90-day hedge results for physical coffee and soybeans in Brazil, 2015–2026",
            "lede": f"A Brazilian firm that buys physical coffee or soybeans and sells 90 days later is exposed to the "
                    f"futures price, the dollar and the local basis. Selling futures and dollars against the stock "
                    f"cut the variance of the result by {p(cof)} in coffee and {p(soy)} in soybeans, measured over "
                    f"about {n} purchase dates since January 2015. The risk that remains is basis.",
            "findings": [
                ("Soybeans.", f"{cbot} Soybeans and the dollar tend to move in opposite directions (90-day "
                 f"correlation of {corr}), so soy priced in reais is already partly hedged, and selling CBOT alone "
                 f"removes that offset. Adding the dollar leg takes the reduction to {p(soy)}. The hedge was weaker "
                 f"for purchases made from 2021 on ({p(per['soy'][B]['vr_fut_fx'])}, against "
                 f"{p(per['soy'][A]['vr_fut_fx'])} before), when the Paranaguá premium moved more on its own. The "
                 f"worst year was {ys['min_year']}, when the hedge raised variance by {p(-ys['min'])}."),
                ("Coffee.", f"ICE plus dollar removed {p(cof)} of the variance, with wide differences between years: "
                 f"{p(yc['max'])} for purchases made in {yc['max_year']} and {p(yc['min'])} in {yc['min_year']}, when "
                 f"the hedge added risk. A minimum-variance ratio fitted on 2015–20 delivered "
                 f"{p(ex['coffee']['oos_vr_test_at_h_star'])} from 2021 on, against "
                 f"{p(ex['coffee']['oos_vr_test_at_1'])} for a plain 1:1 hedge. That favours a fixed policy band, "
                 f"say 75–100%, over re-estimating the ratio."),
                ("Carry and margin.", f"Financing the stock at CDI cost {p(cc['financing_cost_mean_pct'], 1)} of the "
                 f"position per 90 days. The short dollar earned back {p(cc['fwd_points_mean_pct'], 1)} in coffee and "
                 f"{p(cs['fwd_points_mean_pct'], 1)} in soy. Margin is the harder constraint. The median coffee "
                 f"trade had to fund {p(cc['margin_median_pct'])} of the position in daily calls before the sale; the "
                 f"worst, opened in {_month(cc['margin_max_date'], lang)}, needed {p(cc['margin_max_pct'])}, or "
                 f"{_mn(cc['margin_max_brl'], lang)} on 10,000 bags."),
            ],
            "table_title": "Figure 1. Hedge results, 2015–2026",
            "table_cols": ["Coffee", "Soy"],
            "rows": rows(["Variance reduction", "Exchange only", "Exchange + dollar", "Fractional contracts (theory)", "2015–20", "2021–26",
                          "Risk, % of position", "Std. deviation, unhedged", "Std. deviation, hedged",
                          "VaR 95%, unhedged", "VaR 95%, hedged",
                          "Cost and cash, % of position", "Financing at CDI", "Forward points earned",
                          "Margin calls, median", "Margin calls, worst",
                          "Hedge size", "Minimum-variance ratio", "Contracts at 1:1"]),
            "table_note": "90-day trades. Hedged = futures + dollar. Coffee: 10,000 bags of 60 kg, ICE. "
                          "Soy: 1,000,000 bags (one Panamax), CBOT. Whole contracts unless stated.",
            "chart_title": "Figure 2. Variance removed by the futures + dollar hedge, by year of purchase",
            "panels": ["Coffee (ICE)", "Soybeans (CBOT)"],
            "chart_note": "Negative = the hedge increased risk. The last bar covers only trades already closed.",
            "method_title": "Method and limitations",
            "method": f"Physical prices are the CEPEA indicators (arabica in São Paulo, soybeans in Paranaguá). One "
                      f"trade is opened on every business day, and risk is the variance of its result as a percentage of the "
                      f"position. The {n} trades overlap, which leaves about 45 independent 90-day periods, so the "
                      f"figures are estimates. Free futures data covers only the rolling front month; the series is "
                      f"adjusted for rolls here. Initial margin, brokerage, exchange fees and bid-ask spreads are not included.",
            "source": f"Source: CEPEA/ESALQ-USP, ICE and CBOT via Yahoo Finance, Banco Central do Brasil, author's "
                      f"calculations. Report generated on {dt['report']}; last market data {dt['market']}; last 90-day "
                      f"trade closed on {dt['last_window_end']}. The hedge study is a sample closed on {dt['study_end']}; "
                      f"only prices and scenarios on the web page are updated daily. Code: {URL}. Independent study based on a "
                      f"historical simulation; not investment advice.",
        }
    cbot = (f"O hedge só com CBOT deixou a variância {p(-soy_cbot)} maior do que ficar sem hedge."
            if soy_cbot < 0 else f"O hedge só com CBOT reduziu a variância em apenas {p(soy_cbot)}.")
    return {
        "kicker": "Commodity Hedge Brazil", "section": "Café e soja", "date": dt["report"],
        "title": "Hedge de café e soja no Brasil: a CBOT sozinha "
                 + ("não reduz o risco da soja" if soy_cbot < 0 else "reduz pouco o risco da soja"),
        "byline": f"{AUTHOR}  |  Resultado do hedge de 90 dias para café e soja físicos no Brasil, 2015–2026",
        "lede": f"Uma empresa brasileira que compra café ou soja no físico e vende 90 dias depois fica exposta ao preço "
                f"em bolsa, ao dólar e ao diferencial. Vender futuros e dólar contra o estoque reduziu a "
                f"variância do resultado em {p(cof)} no café e {p(soy)} na soja, em cerca de {n} datas de compra "
                f"desde janeiro de 2015. O risco que sobra é o diferencial.",
        "findings": [
            ("Soja.", f"{cbot} Soja e dólar costumam andar em direções opostas (correlação de {corr} em 90 dias). Por "
             f"isso a soja em reais já tem parte do risco compensada, e vender só CBOT elimina essa compensação. Com o "
             f"dólar, a redução chega a {p(soy)}. O hedge funcionou pior nas compras de 2021 em diante "
             f"({p(per['soy'][B]['vr_fut_fx'])}, contra {p(per['soy'][A]['vr_fut_fx'])} antes), quando o prêmio de "
             f"Paranaguá oscilou mais por conta própria. O pior ano foi {ys['min_year']}, em que o hedge "
             f"aumentou a variância em {p(-ys['min'])}."),
            ("Café.", f"ICE mais dólar eliminou {p(cof)} da variância, com muita diferença entre os anos: "
             f"{p(yc['max'])} nas compras de {yc['max_year']} e {p(yc['min'])} nas de {yc['min_year']}, quando o hedge "
             f"aumentou o risco. A razão de hedge de variância mínima, estimada em 2015–20, entregou "
             f"{p(ex['coffee']['oos_vr_test_at_h_star'])} de 2021 em diante, contra "
             f"{p(ex['coffee']['oos_vr_test_at_1'])} do hedge 1:1. Isso favorece uma faixa fixa na política de hedge, "
             f"de 75% a 100%, em vez de reestimar a razão."),
            ("Carrego e margem.", f"Financiar o estoque a CDI custou {p(cc['financing_cost_mean_pct'], 1)} da posição a "
             f"cada 90 dias. O dólar vendido devolveu {p(cc['fwd_points_mean_pct'], 1)} no café e "
             f"{p(cs['fwd_points_mean_pct'], 1)} na soja. A margem pesa mais. A operação mediana de café precisou "
             f"de {p(cc['margin_median_pct'])} da posição em chamadas diárias antes da venda; a pior, aberta em "
             f"{_month(cc['margin_max_date'], lang)}, exigiu {p(cc['margin_max_pct'])}, ou "
             f"{_mn(cc['margin_max_brl'], lang)} para 10 mil sacas."),
        ],
        "table_title": "Figura 1. Resultado do hedge, 2015–2026",
        "table_cols": ["Café", "Soja"],
        "rows": rows(["Redução da variância", "Só bolsa", "Bolsa + dólar", "Contratos fracionados (teórico)", "2015–20", "2021–26",
                      "Risco, % da posição", "Desvio-padrão, sem hedge", "Desvio-padrão, com hedge",
                      "VaR 95%, sem hedge", "VaR 95%, com hedge",
                      "Custo e caixa, % da posição", "Financiamento a CDI", "Ganho no dólar a termo",
                      "Chamadas de margem, mediana", "Chamadas de margem, pior",
                      "Tamanho do hedge", "Razão de variância mínima", "Contratos no 1:1"]),
        "table_note": "Operações de 90 dias. Com hedge = futuros + dólar. Café: 10 mil sacas de 60 kg, ICE. "
                      "Soja: 1 milhão de sacas (um Panamax), CBOT. Contratos inteiros, salvo indicação.",
        "chart_title": "Figura 2. Variância eliminada pelo hedge de futuros + dólar, por ano de compra",
        "panels": ["Café (ICE)", "Soja (CBOT)"],
        "chart_note": "Negativo = o hedge aumentou o risco. A última barra só tem as operações já encerradas.",
        "method_title": "Método e limitações",
        "method": f"O preço físico é o indicador CEPEA (arábica em São Paulo, soja em Paranaguá). Uma operação é aberta em "
                  f"cada dia útil, e o risco é a variância do resultado em percentual da posição. As {n} operações se "
                  f"sobrepõem e equivalem a cerca de 45 períodos independentes de 90 dias, então os números são "
                  f"estimativas. Os dados gratuitos de futuros só trazem o primeiro vencimento contínuo; a série foi "
                  f"ajustada pelas rolagens. Margem inicial, corretagem, emolumentos e bid-ask ficaram fora da conta.",
        "source": f"Fonte: CEPEA/ESALQ-USP, ICE e CBOT via Yahoo Finance, Banco Central do Brasil, cálculos do autor. "
                  f"Relatório gerado em {dt['report']}; última observação de mercado em {dt['market']}; "
                  f"última operação de 90 dias encerrada em {dt['last_window_end']}. O estudo do hedge é uma amostra fechada "
                  f"em {dt['study_end']}; só os preços e cenários da página são atualizados todo dia. Código: {URL}. Estudo independente com simulação histórica; "
                  f"não é recomendação de investimento.",
    }


# ---- drawing
def _fonts() -> None:
    for name, f in {"Serif": "LiberationSerif-Regular", "Serif-B": "LiberationSerif-Bold",
                    "Serif-I": "LiberationSerif-Italic", "Sans": "LiberationSans-Regular",
                    "Sans-B": "LiberationSans-Bold"}.items():
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, FONTS / f"{f}.ttf"))


def _style(font="Sans", size=9.4, lead=12.9, color=INK, **k) -> ParagraphStyle:
    return ParagraphStyle(font, fontName=font, fontSize=size, leading=lead, textColor=color, **k)


def _para(c: Canvas, text: str, style: ParagraphStyle, x: float, y: float, w: float) -> float:
    """Draw a paragraph with its top at y; returns the y below it."""
    par = Paragraph(text, style)
    _, h = par.wrap(w, H)
    par.drawOn(c, x, y - h)
    return y - h


def _rule(c: Canvas, x0: float, x1: float, y: float, w: float = 0.5, color=RULE) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(w)
    c.line(x0, y, x1, y)


def _text(c: Canvas, x: float, y: float, t: str, font="Sans", size=7.8, color=INK, align="left") -> None:
    c.setFont(font, size)
    c.setFillColor(color)
    {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, y, t)


def _table(c: Canvas, t: dict, x: float, y: float, w: float) -> float:
    y = _para(c, t["table_title"], _style("Sans-B", 8.4, 10.5), x, y, w) - 5
    _rule(c, x, x + w, y, 0.8, INK)
    c1, c2, lh = x + w - 38, x + w, 14
    y -= 11
    for cx, name in zip((c1, c2), t["table_cols"]):
        _text(c, cx, y, name, "Sans-B", align="right")
    y -= 4.5
    _rule(c, x, x + w, y)
    for i, (label, a, b, kind) in enumerate(t["rows"]):
        y -= lh + (3 if kind == "head" and i else 0)
        if kind == "head":
            _text(c, x, y + 4, label, "Sans-B")
            continue
        _text(c, x + (16 if kind == "sub" else 7), y + 4, label)
        _text(c, c1, y + 4, a, align="right")
        _text(c, c2, y + 4, b, align="right")
    _rule(c, x, x + w, y, 0.8, INK)
    return _para(c, t["table_note"], _style(size=6.8, lead=8.6, color=GREY), x, y - 4, w)


def _bars(c: Canvas, title: str, by_year: dict, lang: str, lo: float, x: float, y: float, w: float, h: float) -> None:
    """Column chart by year; y is the top of the panel, h its full height."""
    _text(c, x, y - 9, title, "Sans-B", 7.8)
    ax, top, bot = x + 26, y - 26, y - h + 12
    hi = 1.0
    pos = lambda v: bot + (v - lo) / (hi - lo) * (top - bot)
    tick = lo
    while tick <= hi + 1e-9:
        _rule(c, ax, x + w, pos(tick), 0.35, RULE)
        _text(c, ax - 4, pos(tick) - 2.4, _pct(tick, lang), size=7, color=GREY, align="right")
        tick += 0.5
    years = sorted(by_year)
    step = (x + w - ax) / len(years)
    for i, yr in enumerate(years):
        v, cx = by_year[yr], ax + (i + 0.5) * step
        c.setFillColor(BAR if v >= 0 else BAR_NEG)
        c.setStrokeColor(INK)
        c.setLineWidth(0.4)
        y0, y1 = sorted((pos(0), pos(v)))
        c.rect(cx - step * 0.32, y0, step * 0.64, y1 - y0, stroke=1, fill=1)
        ly = y1 + 2.5 if v >= 0 else y0 - 7.5
        lab = _pct(v, lang)[:-1]
        c.setFillColor(white)                      # keeps gridlines from running through the label
        lw = pdfmetrics.stringWidth(lab, "Sans", 7)
        c.rect(cx - lw / 2 - 0.5, ly - 1, lw + 1, 7, stroke=0, fill=1)
        _text(c, cx, ly, lab, size=7, align="center")
        _text(c, cx, bot - 10, f"{int(yr) % 100:02d}", size=7, color=GREY, align="center")
    _rule(c, ax, x + w, pos(0), 0.7, INK)


def render(d: dict, lang: str, path: Path) -> Path:
    _fonts()
    t = content(d, lang)
    c = Canvas(str(path), pagesize=A4, invariant=1, lang="pt-BR" if lang == "pt" else "en")
    c.setTitle(t["title"])
    c.setAuthor(AUTHOR)
    L, R, full = MARGIN, W - MARGIN, W - 2 * MARGIN

    # masthead
    y = H - 44
    _text(c, L, y, t["kicker"], "Sans-B", 8.6)
    _text(c, L + pdfmetrics.stringWidth(t["kicker"], "Sans-B", 8.6) + 10, y, t["section"], size=8.6)
    _text(c, R, y, t["date"], size=8.6, align="right")
    _rule(c, L, R, y - 7, 0.8, INK)
    # headline on one line when it fits at a readable size, otherwise two lines
    fit = 20 * (full - 1) / pdfmetrics.stringWidth(t["title"], "Serif-B", 20)
    size = min(20, fit) if fit >= 15.5 else 20
    y = _para(c, t["title"], _style("Serif-B", size, size * 1.15), L, y - 19, full)
    y = _para(c, t["byline"], _style("Serif-I", 10.5, 13), L, y - 7, full) - 13

    # text on the left, table on the right
    body = _style("Serif", 10.4, 12.7, alignment=TA_JUSTIFY)
    ty = _para(c, t["lede"], _style("Serif-B", 10.4, 12.7), L, y, TEXT_W)
    for head, txt in t["findings"]:
        ty = _para(c, f'<font name="Serif-B">{head}</font> {txt}', body, L, ty - 7.5, TEXT_W)
    by = _table(c, t, R - TABLE_W, y + 1, TABLE_W)
    y = min(ty, by) - 17

    # chart
    y = _para(c, t["chart_title"], _style("Sans-B", 8.4, 10.5), L, y, full) - 5
    _rule(c, L, R, y, 0.8, INK)
    years = [d["historical"]["by_year"][k]["by_year"] for k in ("coffee", "soy")]
    low = min(min(v.values()) for v in years)
    lo = 0.5 * int((low - 0.12) / 0.5 - 1) if low < 0 else 0.0
    pw, ph = (full - GAP) / 2, 165
    for i, (name, vals) in enumerate(zip(t["panels"], years)):
        _bars(c, name, vals, lang, lo, L + i * (pw + GAP), y - 3, pw, ph)
    y = _para(c, t["chart_note"], _style(size=6.8, lead=8.6, color=GREY), L, y - ph - 5, full) - 13

    # method, source
    y = _para(c, t["method_title"], _style("Serif-B", 10.4, 12), L, y, full) - 2
    y = _para(c, t["method"], _style("Serif", 9.2, 11, alignment=TA_JUSTIFY), L, y, full)
    src = Paragraph(t["source"], _style(size=6.8, lead=8.8, color=GREY))
    _, sh = src.wrap(full, H)
    if y - 8 < 30 + sh:
        raise ValueError(f"one-pager ({lang}) does not fit on one page: {30 + sh - y + 8:.0f} pt over")
    src.drawOn(c, L, 30)
    _rule(c, L, R, 30 + sh + 5)
    c.showPage()
    c.save()
    return path


def run(latest: dict | None = None) -> list[Path]:
    d = latest or json.loads((DOCS / "data" / "latest.json").read_text())
    return [render(d, lang, DOCS / f"one-pager-{lang}.pdf") for lang in ("en", "pt")]


if __name__ == "__main__":
    for p in run():
        print(p)
