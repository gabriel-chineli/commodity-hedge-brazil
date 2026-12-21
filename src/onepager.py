"""One-page PDF summary (English and Portuguese), built from docs/data/latest.json.

Same source as the web page, so the numbers always match the page and the README of the same
day. Written to docs/one-pager-en.pdf and docs/one-pager-pt.pdf by the daily robot.

Run: python -m src.onepager
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
NAVY, GREY, LIGHT, BLUE, RED = "#1b2a41", "#5c5c5c", "#e6e6e6", "#257de0", "#d62728"
URL = "gabriel-chineli.github.io/commodity-hedge-brazil"

MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"],
          "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                 "novembro", "dezembro"]}


def _pct(v: float, lang: str, dec: int = 0) -> str:
    t = f"{abs(v) * 100:.{dec}f}"
    if lang == "pt":
        t = t.replace(".", ",")
    return ("−" if v < 0 and round(abs(v) * 100, dec) else "") + t + "%"


def _num(v: float, lang: str, dec: int = 2) -> str:
    t = f"{v:.{dec}f}"
    return t.replace(".", ",") if lang == "pt" else t


def _mn(v: float, lang: str) -> str:
    return f"R$ {v / 1e6:.1f} mi".replace(".", ",") if lang == "pt" else f"R${v / 1e6:.1f} mn"


def _date(s: str, lang: str) -> str:
    y, m, d = (int(x) for x in s[:10].split("-"))
    return f"{d} de {MONTHS['pt'][m - 1]} de {y}" if lang == "pt" else f"{d} {MONTHS['en'][m - 1]} {y}"


def content(d: dict, lang: str) -> dict:
    H, C = d["historical"], d.get("carry", {})
    vr, bp, yr, tr = H["variance_reduction"], H["by_period"], H.get("by_year", {}), H.get("tail_risk", {})
    p = lambda v, dec=0: _pct(v, lang, dec)
    cc, cs = C.get("coffee", {}), C.get("soy", {})
    ex = H.get("extras", {})
    asof = _date(d["as_of"]["ptax"], lang)
    if lang == "en":
        return {
            "title": "Commodity Hedge Brazil",
            "subtitle": "Quantitative analysis of coffee and soybean price risk · independent research",
            "question": "How much price and FX risk does a Brazilian firm carry when it buys coffee or soy, "
                        "and how much does an exchange hedge remove?",
            "setup": f"A firm buys 10,000 sacas of coffee or 1,000,000 sacas of soy (one Panamax) at the CEPEA price "
                     f"and sells 90 days later. Run for every trading day since 2015 (~2,850 windows each), unhedged "
                     f"and hedged with ICE / CBOT futures and the dollar. Risk = variance of the result as % of position.",
            "findings_title": "Three findings",
            "findings": [
                f"For soy, CBOT alone does not reduce risk ({p(vr['soy']['hedge_futures'])}). Soy and the dollar "
                f"move in opposite directions (90-day correlation {_num(ex.get('soy', {}).get('corr_futures_usd_90d', -0.39), lang)}), "
                f"so physical soy in reais is already partly hedged; selling CBOT alone removes that cushion. "
                f"With the dollar leg the variance cut is {p(vr['soy']['hedge_fut_fx'])}.",
                f"For coffee, ICE + dollar cuts {p(vr['coffee']['hedge_fut_fx'])} "
                f"({p(bp['coffee']['2015-2020']['vr_fut_fx'])} in 2015–20, {p(bp['coffee']['2021-2026']['vr_fut_fx'])} in 2021–26), "
                f"but year by year it ranged from {p(yr['coffee']['min'])} to {p(yr['coffee']['max'])}, and the "
                f"'optimal' ratio (h* {_num(bp['coffee']['2015-2026']['h_star'], lang)}) did no better than 1:1 out of sample. "
                f"A 75–100% policy band beats re-optimising.",
                f"Carry nearly cancels for a hedged firm: CDI costs {p(cc.get('financing_cost_mean_pct', 0), 1)} of the "
                f"position per 90 days and the short dollar earns {p(cc.get('fwd_points_mean_pct', 0), 1)} back. Cash does "
                f"not: daily margin calls needed {p(cc.get('margin_median_pct', 0))} of the position in a typical coffee "
                f"window and up to {p(cc.get('margin_max_pct', 0))} ({_mn(cc.get('margin_max_brl', 0), lang)}) in the 2024–25 rally.",
            ],
            "chart_title": "Variance of the 90-day result removed by the hedge",
            "bars": ["Exchange only", "Exchange + dollar"],
            "periods": ["2015–20", "2021–26"],
            "tail": f"Tail: VaR 95% coffee {p(tr['coffee']['unhedged']['var95_pct'], 1)} → "
                    f"{p(tr['coffee']['hedge_fut_fx']['var95_pct'], 1)} of position, soy "
                    f"{p(tr['soy']['unhedged']['var95_pct'], 1)} → {p(tr['soy']['hedge_fut_fx']['var95_pct'], 1)}. "
                    f"What the hedge leaves is basis risk.",
            "lim_title": "Limitations",
            "lims": ["Futures: free data only has Yahoo's rolling front month, roll-adjusted here; a contract-by-contract "
                     "series is being archived daily.",
                     "Overlapping windows: ~2,850 start dates are ~45 independent 90-day periods; numbers are estimates.",
                     "Not included: initial margin, brokerage, fees, bid-ask. Dollar leg at PTAX; carry shown separately."],
            "footer": f"Data: CEPEA/ESALQ-USP, ICE and CBOT via Yahoo Finance, Banco Central (PTAX, CDI), CFTC. "
                      f"Data through {asof}. Code, notebook and live page: {URL}. Historical simulation for study, "
                      f"not investment advice.",
        }
    return {
        "title": "Commodity Hedge Brazil",
        "subtitle": "Análise quantitativa do risco de preço de café e soja · pesquisa independente",
        "question": "Quanto risco de preço e de câmbio uma empresa brasileira corre ao comprar café ou soja, "
                    "e quanto um hedge em bolsa reduz esse risco?",
        "setup": f"Uma empresa compra 10 mil sacas de café ou 1 milhão de sacas de soja (um Panamax) pelo preço CEPEA "
                 f"e vende 90 dias depois. Rodado para cada dia útil desde 2015 (~2.850 janelas cada), sem hedge e com "
                 f"hedge em futuros ICE / CBOT e dólar. Risco = variância do resultado em % da posição.",
        "findings_title": "Três achados",
        "findings": [
            f"Na soja, só a CBOT não reduz o risco ({p(vr['soy']['hedge_futures'])}). Soja e dólar andam em direções "
            f"opostas (correlação em 90 dias de {_num(ex.get('soy', {}).get('corr_futures_usd_90d', -0.39), lang)}), "
            f"então a soja física em reais já está parcialmente protegida; vender só a CBOT tira esse amortecedor. "
            f"Com a perna de dólar, a redução de variância vai a {p(vr['soy']['hedge_fut_fx'])}.",
            f"No café, ICE + dólar corta {p(vr['coffee']['hedge_fut_fx'])} "
            f"({p(bp['coffee']['2015-2020']['vr_fut_fx'])} em 2015–20, {p(bp['coffee']['2021-2026']['vr_fut_fx'])} em 2021–26), "
            f"mas ano a ano foi de {p(yr['coffee']['min'])} a {p(yr['coffee']['max'])}, e o ratio 'ótimo' "
            f"(h* {_num(bp['coffee']['2015-2026']['h_star'], lang)}) não ganhou do 1:1 fora da amostra. "
            f"Uma faixa de política de 75 a 100% é melhor que reotimizar.",
            f"O carrego quase se anula para quem faz hedge: o CDI custa {p(cc.get('financing_cost_mean_pct', 0), 1)} da "
            f"posição a cada 90 dias e o dólar vendido devolve {p(cc.get('fwd_points_mean_pct', 0), 1)}. O caixa não: "
            f"as chamadas de margem diárias exigiram {p(cc.get('margin_median_pct', 0))} da posição numa janela típica "
            f"do café e até {p(cc.get('margin_max_pct', 0))} ({_mn(cc.get('margin_max_brl', 0), lang)}) na alta de 2024–25.",
        ],
        "chart_title": "Variância do resultado de 90 dias eliminada pelo hedge",
        "bars": ["Só bolsa", "Bolsa + dólar"],
        "periods": ["2015–20", "2021–26"],
        "tail": f"Cauda: VaR 95% do café {p(tr['coffee']['unhedged']['var95_pct'], 1)} → "
                f"{p(tr['coffee']['hedge_fut_fx']['var95_pct'], 1)} da posição, soja "
                f"{p(tr['soy']['unhedged']['var95_pct'], 1)} → {p(tr['soy']['hedge_fut_fx']['var95_pct'], 1)}. "
                f"O que o hedge deixa é risco de diferencial.",
        "lim_title": "Limitações",
        "lims": ["Futuros: dados gratuitos só têm o primeiro vencimento contínuo do Yahoo, com ajuste de rolagem feito "
                 "aqui; uma série contrato a contrato está sendo arquivada todo dia.",
                 "Janelas sobrepostas: ~2.850 datas de início são ~45 períodos de 90 dias independentes; os números são estimativas.",
                 "Fora da conta: margem inicial, corretagem, emolumentos, bid-ask. Dólar na PTAX; carrego mostrado à parte."],
        "footer": f"Dados: CEPEA/ESALQ-USP, ICE e CBOT via Yahoo Finance, Banco Central (PTAX, CDI), CFTC. "
                  f"Dados até {asof}. Código, notebook e página ao vivo: {URL}. Simulação histórica para estudo, "
                  f"não é recomendação de investimento.",
    }


def _wrap(t: str, width: int) -> str:
    return "\n".join(textwrap.wrap(t, width))


def render(d: dict, lang: str, path: Path) -> Path:
    t = content(d, lang)
    H = d["historical"]
    fig = plt.figure(figsize=(8.27, 11.69))          # A4
    L = 0.08
    y = 0.95
    fig.text(L, y, t["title"], fontsize=22, fontweight="bold", color=NAVY, va="top")
    y -= 0.035
    fig.text(L, y, t["subtitle"], fontsize=10.5, color=GREY, va="top")
    y -= 0.03
    fig.add_artist(plt.Line2D([L, 1 - L], [y, y], color=LIGHT, lw=1))
    y -= 0.015
    fig.text(L, y, _wrap(t["question"], 78), fontsize=12.5, fontweight="bold", color=NAVY, va="top", linespacing=1.35)
    y -= 0.06
    fig.text(L, y, _wrap(t["setup"], 104), fontsize=9.5, color=GREY, va="top", linespacing=1.45)
    y -= 0.065
    fig.text(L, y, t["findings_title"], fontsize=12, fontweight="bold", color=NAVY, va="top")
    y -= 0.03
    for i, f in enumerate(t["findings"], 1):
        txt = _wrap(f, 96)
        fig.text(L, y, f"{i}", fontsize=12, fontweight="bold", color=BLUE, va="top")
        fig.text(L + 0.03, y, txt, fontsize=9.6, color="#191919", va="top", linespacing=1.45)
        y -= 0.0165 * (txt.count("\n") + 1) + 0.012

    # chart: variance cut by hedge type, full sample bars + period markers
    ax = fig.add_axes([L + 0.02, y - 0.215, 1 - 2 * L - 0.04, 0.19])
    coms = ["coffee", "soy"]
    names = {"en": ["Coffee (ICE)", "Soy (CBOT)"], "pt": ["Café (ICE)", "Soja (CBOT)"]}[lang]
    w = 0.36
    for j, (key, col, lab) in enumerate([("hedge_futures", BLUE, t["bars"][0]), ("hedge_fut_fx", NAVY, t["bars"][1])]):
        xs = [i + (j - 0.5) * w for i in range(2)]
        vals = [H["variance_reduction"][c][key] for c in coms]
        ax.bar(xs, vals, w * 0.92, color=col, label=lab)
        for x, v in zip(xs, vals):
            ax.text(x - w * 0.3, max(v, 0) + 0.025, _pct(v, lang), ha="center", fontsize=9, color="#191919")
        if key == "hedge_fut_fx":
            for i, c in enumerate(coms):
                for per, mk in zip(("2015-2020", "2021-2026"), ("o", "D")):
                    ax.plot(xs[i], H["by_period"][c][per]["vr_fut_fx"], mk, color=RED, ms=5, zorder=5,
                            label=None)
    ax.plot([], [], "o", color=RED, ms=5, label=f"{t['bars'][1]}, {t['periods'][0]}")
    ax.plot([], [], "D", color=RED, ms=5, label=f"{t['bars'][1]}, {t['periods'][1]}")
    ax.axhline(0, color=GREY, lw=0.6)
    ax.set_xticks(range(2), names)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylim(min(-0.1, min(H["variance_reduction"][c]["hedge_futures"] for c in coms) - 0.05), 0.9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(LIGHT); ax.spines["bottom"].set_color(LIGHT)
    ax.tick_params(colors=GREY, labelsize=9)
    ax.grid(axis="y", color=LIGHT, lw=0.6); ax.set_axisbelow(True)
    ax.set_title(t["chart_title"], loc="left", fontsize=10.5, color=NAVY, fontweight="bold")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=4)
    y -= 0.285
    fig.text(L, y, _wrap(t["tail"], 104), fontsize=9.5, color="#191919", va="top", linespacing=1.45)
    y -= 0.045
    fig.text(L, y, t["lim_title"], fontsize=12, fontweight="bold", color=NAVY, va="top")
    y -= 0.027
    for lim in t["lims"]:
        txt = _wrap(lim, 100)
        fig.text(L, y, "•", fontsize=9.5, color=RED, va="top")
        fig.text(L + 0.02, y, txt, fontsize=9.2, color="#191919", va="top", linespacing=1.4)
        y -= 0.0155 * (txt.count("\n") + 1) + 0.01
    fig.add_artist(plt.Line2D([L, 1 - L], [0.06, 0.06], color=LIGHT, lw=1))
    fig.text(L, 0.05, _wrap(t["footer"], 118), fontsize=7.8, color=GREY, va="top", linespacing=1.4)
    fig.savefig(path, format="pdf")
    plt.close(fig)
    return path


def run(latest: dict | None = None) -> list[Path]:
    d = latest or json.loads((DOCS / "data" / "latest.json").read_text())
    return [render(d, lang, DOCS / f"one-pager-{lang}.pdf") for lang in ("en", "pt")]


if __name__ == "__main__":
    for p in run():
        print(p)
