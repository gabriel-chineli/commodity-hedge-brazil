# commodity-hedge-brazil

[English](README.md) · **Português** · [Resumo visual (página web)](https://gabriel-chineli.github.io/commodity-hedge-brazil/)

**Quanto risco de preço e de câmbio uma empresa brasileira corre ao comprar café ou soja, e quanto um hedge em bolsa reduz esse risco?**

Uma empresa compra 10 mil sacas de 60 kg no mercado físico brasileiro e vende 90 dias depois. Rodei essa operação para cada dia útil de 2015 a dezembro de 2026 (cerca de 2.850 datas de início por commodity), com e sem hedge na ICE / CBOT e no dólar, usando dados reais do CEPEA, do Yahoo Finance, do Banco Central e da CFTC. O resultado dos futuros usa uma série ajustada pela rolagem (v2), então os saltos na troca de vencimento não contam como ganho ou perda do hedge.

A história completa está em [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb) (em inglês). O resumo visual em uma página está em [gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/).

## Principais achados

**1. Na soja, hedge na CBOT sem travar o dólar não reduz nada.**
Vender futuros de soja na CBOT contra soja física em Paranaguá mudou a variância do resultado de 90 dias em **−1%**, ou seja, nenhuma redução. Com a perna de dólar junto, a redução vai a **33%**. O preço da soja em reais é CBOT × prêmio de Paranaguá × dólar. Desde 2015, o câmbio explica **76%** da alta do preço da soja em reais, então deixar o dólar aberto é deixar o principal fator sem proteção. Mesmo com as duas pernas, dois terços do risco ficam, porque o prêmio de Paranaguá tem ciclo próprio (colheita, demanda chinesa, quebra de safra de 2022).

**2. No café, ICE + dólar tira cerca de 70% do risco.**
O hedge 1:1 (35 contratos "C" da ICE mais o nocional em dólar) cortou **72%** da variância. Só a ICE já faz 64%. Os 5% piores resultados de 90 dias passaram de −R$ 3,1 mi para −R$ 2,0 mi. O que sobra é risco de diferencial, e ele cresce com o preço: os resultados com hedge eram pequenos até 2020 e chegam a ±R$ 5 mi por trimestre em 2025–26.

**3. O hedge ratio "ótimo" não se sustenta fora da amostra.**
A razão de mínima variância dá **0,73** no café e **0,69** na soja. No café há um motivo: o arábica CEPEA vale ~81% da ICE em reais, então um hedge de 100% fica acima do necessário. Mas, estimado em 2015–2020 e testado em 2021–2026, o h* foi um pouco melhor que o 1:1 no café (77% contra 73%) e não melhor na soja (20% contra 21%). Uma empresa deveria definir uma faixa de política (por exemplo, 75 a 100%), e não reotimizar a cada trimestre.

**4. O diferencial se comporta de forma muito diferente em cada mercado.**

| | Café (arábica CEPEA, São Paulo vs ICE KC) | Soja (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Nível médio | ~19% **abaixo** da ICE todo ano (tipo inferior: natural brasileiro vs lavado) | De −3% a +13% por ano, em geral prêmio |
| Sazonalidade (sem tendência) | Pequena, ~5 p.p. | Forte, ~11 p.p.: mínimo em mar–mai (colheita), máximo em set–out |
| Choque | Geada de 2021: o choque foi no preço cheio. O diferencial abriu rápido em julho e depois normalizou. O hedge na ICE funcionou. | Quebra de 2022: o prêmio ficou em +6% durante a colheita, contra +2% normal. |

**5. Corrigir a rolagem do Yahoo piorou o hedge do café, e esse é o número honesto.**
A série contínua do Yahoo dá um salto quando troca de vencimento. A v1 contava esse salto como resultado do hedge; um hedger de verdade nunca ganha isso, porque carrega o contrato antigo até a rolagem e o novo depois. Tirando os saltos (v2), a redução de variância do café caiu de 78% para **72%** e o resultado médio com hedge foi de −R$ 66 mil para **−R$ 120 mil** a cada 90 dias. É o custo de rolar um hedge vendido numa curva invertida (contrato seguinte mais barato que o que vence), concentrado em 2023 e 2025–26, com o café em preço recorde. Na soja quase nada mudou (34% → 33%). Os dados também mostraram que o Yahoo fica no contrato que está vencendo até o último dia de negociação, então **37% dos dias do café e 25% da soja** na série bruta são preços de um contrato que quase ninguém negocia.

**6. Liquidez não é restrição; o posicionamento anda junto com o preço, mas não o prevê.**
35 contratos de café são **0,24%** do volume diário normal do primeiro vencimento (mediana de 14,7 mil contratos nos últimos 12 meses) e 0,02% do contrato em aberto. 4 contratos de soja são 0,003%. Usando 10% do volume do dia, uma empresa conseguiria travar cerca de **420 mil sacas de café em um único dia**. Os dados da CFTC mostram quem está do outro lado: produtores e tradings ficam estruturalmente vendidos (hedgers), e os fundos alternam entre comprados e vendidos. A variação semanal da posição dos fundos anda junto com o preço (correlação **0,62** no café, **0,63** na soja), mas o nível da posição quase não tem relação com o retorno das 13 semanas seguintes (**0,08** e **0,03**). Posicionamento diz quem está no trade, não para onde o preço vai.

### Tabela resumo (10 mil sacas, 90 dias, 2015 → dez/2026)

| | Café | Soja |
|---|---|---|
| Contratos no 1:1 | 35 ICE (exato 35,3) | 4 CBOT (exato 4,4) |
| Desvio-padrão do resultado em 90 dias, sem hedge | R$ 2,09 mi | R$ 0,12 mi |
| Redução de variância, só futuros (câmbio aberto) | **64%** | **−1%** |
| Redução de variância, futuros + dólar, 1:1 | **72%** | **33%** |
| Hedge ratio de mínima variância h* (na amostra) | 0,73 | 0,69 |
| Fora da amostra, h* vs 1:1 (2021+) | 77% vs 73% | 20% vs 21% |
| Só janelas que começam e terminam em dias líquidos | 75% | 33% |
| Hedge como % do volume diário do 1º vencimento | 0,24% | 0,003% |

v1 (série bruta do Yahoo) vs v2 (ajustada pela rolagem), redução de variância com futuros + dólar 1:1: café 78% → 72%, soja 34% → 33%. Comparação completa em `outputs/<commodity>_hedge_v1_vs_v2.csv`.

![Resultado de 90 dias, café](outputs/coffee_pnl_timeseries.png)
![Resultado de 90 dias, soja](outputs/soy_pnl_timeseries.png)
![Correção da rolagem: v1 vs v2](outputs/rolls_v1_vs_v2.png)
![Volume e posicionamento, café](outputs/volume_coffee.png)

## Método

**Série de futuros, correção da rolagem v2** (`src/rolls.py`)

Fontes gratuitas não guardam contratos vencidos (o Yahoo responde "delisted" para `KCH25.NYB` e parecidos), então não dá para reconstruir a série contrato a contrato. Em vez disso:

- Detecta cada troca de vencimento na série contínua do Yahoo pelo volume, dentro do calendário de meses de entrega (café H K N U Z, soja F H K N Q U X). O volume salta no último dia de negociação do contrato que vence; o preço troca no dia seguinte. Isso acha todas as trocas (62 no café, 88 na soja desde meados de 2014) e ignora choques reais como a geada de julho de 2021.
- Back-adjustment: tira a variação de preço do dia de cada troca. Ajuste aditivo para o resultado do hedge (as variações de preço são o que um número fixo de contratos ganha ao rolar), ajuste por razão para retornos. O erro por rolagem é o movimento real de um dia, sem viés de sinal, no lugar do spread entre vencimentos, que tem viés.
- Validação com contratos ainda listados: depois da troca de setembro de 2026, a série do Yahoo bateu com `KCZ26.NYB` em 98% dos dias; o salto estimado foi −6,2% contra −4,8% real (café) e −1,1% contra −0,9% (soja, `ZSF27.CBT`). Ver `outputs/roll_validation.csv`.
- Onde cada série entra: preço bruto para o nível em R$ (parte 1) e para o diferencial (parte 2), porque o preço do primeiro vencimento em um dia é um preço real; série ajustada para a volatilidade dos retornos (parte 1) e para o resultado do hedge (parte 3).

**Parte 1. Preço em reais por saca** (`src/pricing.py`)

- Café: centavos de dólar/lb × 1,32277 × PTAX = R$/saca (60 kg = 132,28 lb)
- Soja: centavos de dólar/bushel × 0,0220462 × PTAX = R$/saca (60 kg = 2,2046 bu)

Como preço em reais = preço em dólar × câmbio, a variação em log se divide exatamente entre uma parte da commodity e uma parte do câmbio (`outputs/02_decomposition_annual.png`). A correlação semanal entre commodity e câmbio é de cerca de −0,25 nas duas: quando o real se desvaloriza, o preço em dólar das exportações brasileiras tende a cair, o que funciona como um hedge natural parcial.

**Parte 2. Diferencial (basis)** (`src/basis.py`)

Diferencial = preço CEPEA − futuro convertido para R$/saca, diário, só nas datas comuns, sem preencher feriados. A sazonalidade mensal é calculada depois de tirar a média de cada ano, para um ano extremo não dominar o padrão. Janelas de choque: café jul–dez/2021, soja jan–jun/2022, comparadas com os mesmos meses dos outros anos.

**Parte 3. Simulação de hedge** (`src/hedge.py`)

Para cada data de início *t*, compra pelo preço CEPEA e vende em *T* = último dia útil até *t* + 90.

- Sem hedge: 10.000 × (S_T − S_t)
- Só futuros: vende N contratos em *t* e recompra em *T*; o resultado em dólar é convertido pela PTAX de *T* (câmbio aberto)
- Futuros + dólar: futuros mais a venda do nocional em dólar, o que deixa exatamente a variação do diferencial
- h* = inclinação da regressão (MQO) de ΔS contra ΔF em R$/saca, o hedge ratio de mínima variância
- Fora da amostra: h* estimado com janelas que terminam antes de 01/01/2021 e testado nas que começam depois
- O resultado dos futuros usa a série com ajuste aditivo da rolagem; a perna de dólar usa o preço real do futuro como nocional
- Checagem de liquidez: tira as janelas que começam ou terminam num dia em que a série está num contrato vencendo sem liquidez

**Volume e posicionamento** (`src/volume.py`)

- Commitments of Traders da CFTC, desagregado, só futuros (semanal, posições de terça): contrato em aberto e posição líquida de produtores/tradings, swap dealers e fundos (managed money), em % do contrato em aberto.
- Tamanho do hedge contra o volume diário do primeiro vencimento (Yahoo, um contrato só, então subestima o volume total da bolsa) e contra o contrato em aberto, nos últimos 12 meses.
- O posicionamento dos fundos prevê o preço? Posição líquida dos fundos em % do contrato em aberto contra o retorno do futuro nas 13 semanas seguintes, a partir da sexta em que o relatório sai. Tabela por quintil em `outputs/volume_<commodity>_signal.csv`.

## Limitações

1. **A correção da rolagem é uma aproximação (v2).** Sem dados de contratos vencidos, o hedge é simulado no contrato que o Yahoo carrega, rolado no último dia de negociação; um hedger de verdade rolaria antes, antes do first notice. Cada salto estimado carrega o movimento real de um dia (validado com erro de ~1,5 p.p. nos contratos ainda listados). Tirar as janelas que começam ou terminam num contrato vencendo sem liquidez muda a resposta em 0 a 3 p.p. Uma versão limpa precisa de dados pagos por contrato (arquivos de fechamento da bolsa, Barchart, Databento).
2. **O hedge cambial é uma aproximação.** Vende o nocional em dólar pela PTAX à vista e ignora os pontos a termo do DOL/NDF (carrego CDI − SOFR), custos e chamadas de margem.
3. **Janelas sobrepostas.** São ~2.850 datas de início, mas cada janela de 90 dias se sobrepõe às ~62 seguintes, então há cerca de 45 observações independentes por commodity. Os percentuais são estimativas pontuais.
4. **Descasamento de horário.** O CEPEA é um indicador de fechamento do físico, ICE/CBOT fecham mais tarde e a PTAX sai por volta das 13h de Brasília. Isso adiciona ruído e reduz o R².

## Próximos passos

- Com dados por contrato, simular o hedge no contrato realmente carregado, rolado um número fixo de dias antes do first notice.
- Precificar a perna de câmbio com DOL futuro / pontos de NDF reais, para o custo de carrego do hedge aparecer no resultado.
- Incluir uma nova commodity (por exemplo, milho na B3 ou na CBOT) adicionando uma entrada em `src/config.py`.

## Risco à frente e atualização diária

A [página](https://gabriel-chineli.github.io/commodity-hedge-brazil/#risk) se reconstrói sozinha todo dia útil às 8h de Brasília com dados de D-1 (`.github/workflows/daily.yml` → `update.py`). A aba "Risco à frente" não é previsão de preço. Ela mostra:

- **Curva de futuros:** todos os vencimentos listados de ICE KC / CBOT ZS (tickers por contrato do Yahoo, como `KCH27.NYB`), convertidos para R$/saca no PTAX de hoje. É o preço que um comprador consegue travar hoje para cada mês de entrega.
- **Distribuição do resultado em 90 dias** para 10 mil sacas compradas hoje, sem hedge, só futuros e futuros + dólar: cada janela histórica de 90 dias desde 2015 aplicada aos preços de hoje, sem tendência e escalada pela volatilidade de hoje (EWMA, λ = 0,94, voltando à média com meia-vida de 3 meses). Um único fator de escala preserva o comportamento conjunto de físico, futuro e câmbio.
- **Faixa de preço de 24 meses:** 10 mil caminhos por bootstrap em blocos de choques diários padronizados pela volatilidade.

**Fontes do robô.** Futuros pelo chart API do Yahoo, PTAX pelo SGS do Banco Central (oficial), CEPEA D-1 pelo widget público do próprio CEPEA, que funciona mesmo com o site bloqueando o download automático do histórico. O histórico do CEPEA nunca entra no repositório: vai uma vez como secret do repositório e depois fica no cache privado do Actions, crescendo um valor por dia. Nada é commitado diariamente; a página é publicada como artefato do Pages.

**Configuração única (dono do repositório):**
1. Settings → Pages → Source: **GitHub Actions**.
2. Com os dois `.xls` do CEPEA em `data/raw/`, rode `python -m src.cepea_live --seed-out` e salve a saída como secret `CEPEA_SEED` (Settings → Secrets and variables → Actions). Sem ele, a página continua atualizando futuros, PTAX e a curva, mas pula as partes que dependem do CEPEA.
3. Actions → daily-update → Run workflow, uma vez.

Localmente: `python update.py` roda o pipeline inteiro.

## Estrutura do repositório

```
commodity-hedge-brazil/
├── data/
│   ├── raw/          séries baixadas (fora do repositório, ver Dados)
│   └── processed/    preços em R$/saca (gerados)
├── src/
│   ├── config.py     configuração das commodities (ticker, conversão, tamanho do contrato)
│   ├── fetch.py      baixa e guarda futuros (OHLCV) e PTAX
│   ├── rolls.py      detecção da troca de vencimento, série ajustada, validação
│   ├── pricing.py    conversão para R$/saca e decomposição commodity vs câmbio
│   ├── plots.py      gráficos da parte 1
│   ├── basis.py      leitura do CEPEA, diferencial, sazonalidade, choques
│   ├── hedge.py      simulação de 90 dias, hedge ratio, testes de robustez, v1 vs v2
│   ├── volume.py     posicionamento COT da CFTC, liquidez vs tamanho do hedge
│   ├── forward.py    curva de futuros, risco 90 dias à frente, faixa de 24 meses
│   └── cepea_live.py CEPEA D-1 pelo widget oficial + histórico local
├── notebooks/
│   └── analysis.ipynb
├── outputs/          gráficos, tabelas e notas dos achados
├── docs/             página de resumo visual (GitHub Pages)
├── .github/workflows/daily.yml
├── update.py
└── run_part1.py
```

O motor fica em `src/`. Uma commodity nova é só mais uma entrada em `config.py`.

## Como rodar

```bash
pip install -r requirements.txt

python run_part1.py               # parte 1: baixa futuros + PTAX, preços em R$, decomposição
python -m src.rolls               # tabela de rolagens, validação, gráfico v1 vs v2
# coloque os dois arquivos do CEPEA em data/raw/ antes (ver Dados)
python -m src.basis               # parte 2: diferencial contra o CEPEA
python -m src.hedge --commodity coffee
python -m src.hedge --commodity soy
python -m src.volume              # COT da CFTC + liquidez (baixa o COT)
pip install notebook && jupyter notebook notebooks/analysis.ipynb
```

Rode os comandos a partir da raiz do repositório.

## Dados

| Série | Fonte |
|---|---|
| Futuro de café arábica `KC=F` (centavos de dólar/lb) | API de gráficos do Yahoo Finance |
| Futuro de soja `ZS=F` (centavos de dólar/bushel) | API de gráficos do Yahoo Finance |
| Dólar PTAX, venda | Banco Central do Brasil, SGS série 1 |
| Commitments of Traders, desagregado, só futuros (café 083731, soja 005602) | API Public Reporting da CFTC |
| Café arábica físico, São Paulo (R$/saca) | Indicador CEPEA/ESALQ-USP |
| Soja física, Paranaguá (R$/saca) | Indicador CEPEA/ESALQ-USP |

**Os dados brutos não estão no repositório.** Futuros e PTAX são baixados automaticamente; o CEPEA precisa de um passo manual.

1. **Futuros, PTAX e COT:** `python run_part1.py` baixa futuros e PTAX da API do Yahoo Finance e da API SGS do Banco Central; `python -m src.volume` baixa o COT da CFTC. Tudo fica guardado em `data/raw/`.
2. **CEPEA (manual):** o site bloqueia scripts, então baixe a série histórica em Excel em [cepea.org.br](https://www.cepea.org.br/br/indicador/cafe.aspx) (indicador do café arábica) e [cepea.org.br](https://www.cepea.org.br/br/indicador/soja.aspx) (indicador da soja **Paranaguá**, não Paraná). Salve como:
   - `data/raw/cepea_cafe_arabica.xls`
   - `data/raw/cepea_soja_paranagua.xls`

   Os arquivos falham na checagem de corrupção do xlrd; o `basis.py` lê com `ignore_workbook_corruption=True`.
3. Depois rode as partes 2 e 3 como em "Como rodar".

Preços físicos: **Fonte: CEPEA/ESALQ-USP** (Centro de Estudos Avançados em Economia Aplicada). Futuros vêm do Yahoo Finance, câmbio do Banco Central do Brasil e posições da Commodity Futures Trading Commission dos EUA. Todos os dados pertencem às respectivas fontes; este repositório publica apenas código, resultados agregados e gráficos.
