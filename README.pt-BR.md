# commodity-hedge-brazil

[English](README.md) · **Português** · [Resumo visual (página web)](https://gabriel-chineli.github.io/commodity-hedge-brazil/)

**Quanto risco de preço e de câmbio uma empresa brasileira corre ao comprar café ou soja, e quanto um hedge em bolsa reduz esse risco?**

## Visão geral do projeto

*Estudo quantitativo independente sobre a efetividade de hedge em bolsa para commodities agrícolas brasileiras, integrando exposição no físico, derivativos internacionais, risco cambial e risco de base. É pesquisa, não recomendação de investimento nem estratégia validada para execução.*

Uma empresa compra café ou soja no físico no Brasil e vende 90 dias depois: **10 mil sacas** de 60 kg de café, cerca de R$ 17 milhões no preço CEPEA de dezembro de 2026, e **1 milhão de sacas** de soja, um navio Panamax (60 mil toneladas). Rodei essa operação para cada dia útil de janeiro de 2015 a dezembro de 2026 (cerca de 2.850 datas de início por commodity), com e sem hedge na ICE / CBOT e no dólar, usando dados reais do CEPEA, do Yahoo Finance, do Banco Central e da CFTC.

**O risco é medido em % do valor da posição no início de cada janela.** Em reais, o café foi de cerca de R$ 450 a saca em 2015 para mais de R$ 2.000 em 2025, e a variância cresce com o quadrado do preço. Medido em reais, as janelas que começam em 2021 ou depois respondem por 97% da variância do café e 60% da soja, então um número "desde 2015" em reais é, na prática, um número de 2021 a 2026. Todos os resultados abaixo estão em % da posição, e também separados em 2015–2020 e 2021–2026.

Um resumo de 1 página em PDF, com os mesmos números: [Português](https://gabriel-chineli.github.io/commodity-hedge-brazil/one-pager-pt.pdf) · [English](https://gabriel-chineli.github.io/commodity-hedge-brazil/one-pager-en.pdf).

A história completa está em [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb) (em inglês). Um resumo visual de uma página está em [gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/?lang=pt).

> **Leia antes: os dados de futuros são o ponto fraco.** Fontes gratuitas só guardam contratos ainda listados, então o hedge roda na série contínua do primeiro vencimento do Yahoo (`KC=F`, `ZS=F`), com o ajuste de rolagem feito neste projeto (v2). Essa série fica no contrato que está vencendo até o último dia de negociação: em **37% dos dias do café e 25% da soja** ela é o preço de um contrato que quase ninguém negocia, e só 1.154 das 2.848 janelas do café começam e terminam em dias líquidos. O ajuste de rolagem errou por 1,4 p.p. na única rolagem do café que dá para conferir (−6,2% estimado contra −4,8% real). Na soja, de julho a setembro o primeiro vencimento é de safra velha, que ninguém usaria para fazer hedge da soja brasileira. O robô diário agora salva todo dia o histórico completo de cada contrato listado (`src/listed_store.py`), então em cerca de um ano o projeto vai ter uma série própria e limpa, contrato a contrato. Até lá, trate os números como estimativas com alguns pontos de erro.

## Resumo executivo

Todos os números: janelas de 90 dias com início de janeiro de 2015 a setembro de 2026, resultado em % do valor da posição, hedge em contratos inteiros. **O estudo do hedge é uma amostra fechada:** operações encerradas até 18 de dezembro de 2026 (`STUDY_END` em `src/config.py`), então este README, a página e os PDFs mostram os mesmos resultados. Preços, diferencial, cenários e posicionamento na página seguem atualizados todo dia útil.

- **Café (10 mil sacas, 35 contratos ICE):** ICE + dólar cortou **69%** da variância do resultado de 90 dias: 40% nas janelas que começam em 2015–2020, 76% em 2021–2026. Ano a ano, foi de −63% a 92%, então o número agregado esconde muita coisa.
- **Soja (1 milhão de sacas, 441 contratos CBOT):** só a CBOT **não reduz o risco** (−4%), porque soja e dólar andam em direções opostas e vender CBOT tira esse hedge natural. Com a perna de dólar: **47%** (56% antes de 2021, 27% depois).
- **Hedge ratio:** o ratio de mínima variância (0,71 café, 0,81 soja) muda entre períodos e não ganhou do 1:1 fora da amostra. Uma faixa de política funciona melhor que reotimizar.
- **Carrego e caixa:** financiar o estoque ao CDI custa cerca de 2,5% da posição a cada 90 dias; o dólar vendido devolve a maior parte em pontos a termo (2,4% café, 1,8% soja). A chamada de margem é a restrição de verdade: a janela típica do café precisou de 13% da posição em caixa antes da venda, a pior (alta de 2024–25) de 82%.
- **Cauda:** o VaR 95% cai de 19,5% para 15,7% da posição no café e de 15,1% para 14,2% na soja. O que o hedge deixa é risco de diferencial.
- **Principal ressalva:** dados gratuitos só têm o primeiro vencimento contínuo, com ajuste de rolagem feito aqui, e as ~2.850 janelas sobrepostas são cerca de 45 períodos independentes. Trate cada número como estimativa com alguns pontos de erro.

## Principais achados

**1. Na soja, hedge na CBOT sem o dólar não reduz o risco, porque tira um hedge natural.**
Vender CBOT contra soja física em Paranaguá **não reduz a variância** do resultado de 90 dias (−4%, ou seja, um pouco pior). Com a perna de dólar junto, a redução vai a **47%**. O motivo não é o dólar dominar o risco. Na variância, a CBOT é o fator maior do preço em reais (86% da variância semanal, o dólar 50%, e a covariância tira 36%). O ponto é que soja e dólar andam em direções opostas (correlação de −0,27 na semana e −0,39 em 90 dias): quando o real se desvaloriza, a CBOT tende a cair, então quem tem soja física em reais já tem um hedge natural parcial. Vender só a CBOT tira o risco da commodity, mas também tira esse amortecedor, e deixa o dólar e o prêmio de Paranaguá descobertos. O café mostra o mesmo mecanismo ao longo do tempo, com uma segunda causa: em 2015–2020 só a ICE *piorou* o resultado (−30%). Parte é o dólar: ICE e dólar andaram em direções opostas (−0,32), então mesmo no melhor ratio (0,44) o hedge só com ICE cortou 52%, contra 84% com ICE + dólar no melhor ratio. A outra parte é o tamanho: o ratio de mínima variância do período foi 0,58, então o hedge 1:1 protegia cerca de 70% a mais do que devia; o mesmo hedge só com ICE em 0,58 teria cortado 47%, em vez de piorar 30%. Em 2021–2026, sem relação entre ICE e dólar (+0,07) e com h* de 0,77, só a ICE cortou 70% da variância.

**2. No café, ICE + dólar elimina cerca de dois terços do risco, mas depende do período.**
Um hedge com 35 contratos "C" da ICE mais o nocional em dólar desses contratos cortou **69%** da variância do resultado de 90 dias em 2015–2026: **40%** em 2015–2020 e **76%** em 2021–2026. O desvio padrão do resultado caiu de 15,5% para 8,7% do valor da posição. O que sobra é risco de diferencial. Medido em reais, o corte seria 72%, que é basicamente o número de 2021–2026.

**3. Na soja, o hedge funcionou melhor antes de 2021.**
CBOT + dólar cortou **56%** da variância em 2015–2020 e só **27%** em 2021–2026, quando o prêmio de Paranaguá oscilou por conta própria (quebra de safra de 2022, safra recorde de 2023, demanda chinesa). No período todo: **47%**.

**4. O hedge ratio "ótimo" não se sustenta fora da amostra.**
O ratio de mínima variância (em %) é **0,71** no café e **0,81** na soja, e muda entre períodos (café 0,58 → 0,77, soja 0,85 → 0,69). Estimado em 2015–2020 e testado em 2021–2026, não ganhou de um hedge 1:1 simples: café 76% contra 76%, soja 28% contra 27%. Por que no café fica abaixo de 1: na mesa, o café físico é negociado como "NY mais diferencial" em centavos por libra, e o hedge é 1:1 em volume. O h* < 1 só diz que o desconto do café brasileiro contra NY abriu em reais quando NY subiu (ele se comporta mais como um percentual do que como um diferencial fixo), então o físico andou cerca de R$ 0,70 a 0,80 para cada R$ 1 do futuro. Uma empresa deveria definir uma faixa de política (por exemplo, 75% a 100%), e não reotimizar.

**5. O diferencial se comporta de forma muito diferente em cada mercado.**

| | Café (arábica CEPEA, São Paulo vs ICE KC) | Soja (CEPEA Paranaguá vs CBOT ZS) |
|---|---|---|
| Nível médio | ~19% **abaixo** da ICE todo ano (qualidade inferior: arábica natural brasileiro vs arábica lavado) | De −3% a +13% por ano, em geral um prêmio |
| Sazonalidade (sem tendência) | Pequena, ~5 p.p. | Forte, ~11 p.p.: mínima em mar–mai (colheita), máxima em set–out |
| Choque | Geada de 2021: o choque foi no preço cheio. O diferencial abriu rápido em julho e depois voltou. O hedge na ICE funcionou. | Quebra de safra de 2022: o prêmio ficou em +6% durante a colheita, contra +2% normal. |

**6. Corrigir a rolagem do Yahoo piorou o resultado do hedge no café, e esse é o número honesto.**
A série contínua do Yahoo dá saltos quando troca de vencimento. A v1 contava esse salto como resultado do hedge; um hedger de verdade nunca ganha isso, porque fica no contrato antigo até a rolagem e no novo depois. Tirando os saltos (v2), a redução de variância do café caiu de 75% para **69%**. Os saltos não eram ruído aleatório: o café estava em contango até 2021 (a série saltava para cima em cada troca, uma perda falsa para quem está vendido) e invertido em 2023 e 2025–26 (um ganho falso), então eles coincidiam com os movimentos de preço que o hedge deveria compensar. A soja quase não mudou (46% → 47%).

**7. O hedge é pequeno perto do volume do mercado; o posicionamento anda com o preço, mas não o prevê.**
35 contratos de café são **0,24%** do volume de um dia normal do primeiro vencimento (mediana de 14,7 mil contratos nos últimos 12 meses) e 0,02% do contrato em aberto. 441 contratos de soja são **0,36%**. O hedge representa uma parcela pequena do volume observado no primeiro vencimento, mas custos de execução e impacto no mercado não podem ser totalmente avaliados sem dados de bid-ask e do livro de ofertas. Os dados da CFTC mostram o outro lado: produtores e tradings ficam vendidos de forma estrutural (fazem hedge), e os fundos alternam entre comprados e vendidos. A variação semanal da posição dos fundos anda com o preço (correlação de **0,62** no café e **0,63** na soja), mas o nível da posição quase não tem relação com o retorno das 13 semanas seguintes (**0,08** e **0,03**). O posicionamento mostra quem está no trade, não para onde o preço vai.

**8. O carrego come a maior parte do ganho sem hedge, o dólar vendido devolve a maior parte, e a chamada de margem é a restrição de verdade.**
Carregar o estoque por 90 dias ao CDI custou em média **2,5%** da posição (CDI médio de 10,4% ao ano; 2,8% por janela em 2021–2026), o que leva o resultado médio sem hedge do café de +3,9% para **+1,4%** e o da soja de +2,5% para **0,0%**. Vender o dólar a termo em vez de à vista ganha o diferencial CDI − juro americano sobre o nocional em dólar: **2,4%** no café (o nocional é 1,23 vez a posição, porque o CEPEA fica ~19% abaixo da ICE) e **1,8%** na soja. Líquido de carrego, a posição com hedge fica em média em −0,4% (café) e −0,6% (soja), e a redução de variância quase não muda (café 69%, soja 50% em vez de 47%, porque o CDI foi de 2% a 15% ao ano no período). O problema é o caixa: futuro e dólar vendidos ajustam todo dia, e o ganho no físico só vira dinheiro na venda. A janela típica do café precisou de **13%** da posição em margem antes da venda, 1 em 20 precisou de mais de **50%**, a geada de 2021 de **56%** (R$ 6,0 mi em 10 mil sacas) e a alta de 2024–25 de **82%** (R$ 13,4 mi). Soja: mediana de 7%, pior caso 37% (R$ 55 mi num navio, início em dezembro de 2020). Detalhes: `src/carry.py`, `outputs/<commodity>_carry_summary.csv`, `_carry_by_year.csv`.

**9. Os 69% e 47% são médias de anos muito diferentes, e a cauda encolhe menos que a variância.**
Calculada separadamente para as janelas que começam em cada ano completo (2015–2025), a redução de variância do café foi de **−63% (2018) a 92% (2024)**, mediana de 52%; a da soja, de **−117% (2025) a 87% (2017)**, mediana de 18%. O hedge aumentou a variância em 2 de 11 anos no café e em 3 na soja, em geral anos calmos, em que o preço cheio quase não andou e o diferencial era a maior parte do risco. O VaR 95% histórico (a perda que 1 janela em 20 superou) caiu de 19,5% para **15,7%** da posição no café e de 15,1% para **14,2%** na soja; o ES 95% (perda média nas 5% piores) de 24,9% para 21,6% e de 17,7% para 16,5%. Cortar dois terços da variância não corta dois terços da cauda ruim: o que sobra nas piores janelas são choques de diferencial, e o lado sem hedge ainda fica com a alta longa do café. Tabelas: `outputs/<commodity>_hedge_by_year.csv`, `_tail_risk.csv`.

### Tabela resumo (90 dias, datas de início de janeiro de 2015 a setembro de 2026, risco em % do valor da posição)

| | Café | Soja |
|---|---|---|
| Posição | 10 mil sacas (~600 t) | 1 milhão de sacas (60 mil t, um Panamax) |
| Contratos no 1:1 | 35 ICE (exato 35,27) | 441 CBOT (exato 440,9) |
| Desvio do resultado em 90 dias, sem hedge | 15,5% (2015–20: 9,6%, 2021–26: 19,8%) | 10,3% (11,1%, 8,9%) |
| Redução de variância, só futuros (câmbio aberto) | **46%** (2015–20: −30%, 2021–26: 70%) | **não reduz** (−4%; 1%, −15%) |
| Redução de variância, futuros + dólar, contratos inteiros | **69%** (2015–20: 40%, 2021–26: 76%) | **47%** (2015–20: 56%, 2021–26: 27%) |
| O mesmo, contratos fracionados (teórico) | 68% | 47% |
| O mesmo, medido em reais em vez de % | 72% | 33% |
| Hedge ratio de mínima variância h* (na amostra) | 0,71 (0,58, 0,77) | 0,81 (0,85, 0,69) |
| Fora da amostra 2021–26: h* estimado em 2015–20 vs 1:1 | 76% vs 76% | 28% vs 27% |
| Só janelas que começam e terminam em dias líquidos | 71% | 46% |
| Hedge em % do volume diário do primeiro vencimento | 0,24% | 0,36% |

Contratos inteiros contra fracionados: o hedge futuros + dólar usa contratos inteiros (35 no café, 441 na soja) e vende o nocional em dólar desses contratos. A redução do café é de 68,54% com contratos inteiros e 67,80% com fracionados. Nessa precisão a data de corte importa: com dados até 23 de dezembro de 2026, o valor com contratos inteiros é de 68,48%, que arredonda para 68%, então leia 68% e 69% como o mesmo resultado. Arredondar o café para cima, 36 contratos, daria 66%; na soja dá o mesmo com 440 ou 441. Tabelas completas: `outputs/<commodity>_hedge_periods.csv`, `_hedge_rounding.csv`, `_hedge_v1_vs_v2.csv`.

![Resultado de 90 dias, café](outputs/coffee_pnl_timeseries_pt.png)
![Resultado de 90 dias, soja](outputs/soy_pnl_timeseries_pt.png)
![Correção da rolagem: v1 vs v2](outputs/rolls_v1_vs_v2_pt.png)
![Volume e posicionamento, café](outputs/volume_coffee_pt.png)

## Painel interativo

[gabriel-chineli.github.io/commodity-hedge-brazil](https://gabriel-chineli.github.io/commodity-hedge-brazil/?lang=pt), reconstruído todo dia útil com dados de D-1, em inglês e português (botão EN/PT, ou `?lang=pt`), claro e escuro.

- **Resumo:** a pergunta, os números principais, tabela lado a lado, efetividade ano a ano, VaR / ES, carrego e chamadas de margem, método, limitações e glossário.
- **Café / Soja:** resultado do hedge ao longo do tempo, hedge ratio, chamadas de margem, diferencial e sazonalidade, liquidez.
- **Apêndice:** cenários simulados de 90 dias a partir dos preços de hoje (marcados como modelo, não histórico) e posicionamento na CFTC.
- Abaixo da introdução, três datas de referência (geração do relatório, última observação de mercado, fim da última janela de 90 dias) e uma linha de status que mostra se cada fonte está em dia, qual falhou, se alguma (a página mantém o último dado bom e avisa), e a última atualização completa.

## Fontes de dados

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

## Metodologia

**Série de futuros, correção da rolagem v2** (`src/rolls.py`)

Fontes gratuitas não guardam contratos vencidos (o Yahoo responde "delisted" para `KCH25.NYB` e parecidos), então não dá para reconstruir a série contrato a contrato. Em vez disso:

- Detecta cada troca de vencimento na série contínua do Yahoo pelo volume, dentro do calendário de meses de entrega (café H K N U Z, soja F H K N Q U X). O volume salta no último dia de negociação do contrato que vence; o preço troca no dia seguinte. Isso acha todas as trocas (62 no café, 88 na soja desde meados de 2014) e ignora choques reais como a geada de julho de 2021.
- Back-adjustment: tira a variação de preço do dia de cada troca. Ajuste aditivo para o resultado do hedge (as variações de preço são o que um número fixo de contratos ganha ao rolar), ajuste por razão para retornos. O erro por rolagem é o movimento real de um dia, sem viés de sinal, no lugar do spread entre vencimentos, que tem viés.
- Validação com contratos ainda listados: depois da troca de setembro de 2026, a série do Yahoo bateu com `KCZ26.NYB` em 98% dos dias; o salto estimado foi −6,2% contra −4,8% real (café) e −1,1% contra −0,9% (soja, `ZSF27.CBT`). Ver `outputs/roll_validation.csv`.
- Onde cada série entra: preço bruto para o nível em R$ (parte 1) e para o diferencial (parte 2), porque o preço do primeiro vencimento em um dia é um preço real; série ajustada para a volatilidade dos retornos (parte 1) e para o resultado do hedge (parte 3).

**Parte 1. Preço em reais por saca** (`src/pricing.py`)

- Café: centavos de dólar/lb × 1,32277 × PTAX = R$/saca (60 kg = 132,28 lb)
- Soja: centavos de dólar/bushel × 0,0220462 × PTAX = R$/saca (60 kg = 2,2046 bu)

Como preço em reais = preço em dólar × câmbio, a variação em log se divide exatamente entre uma parte da commodity e uma parte do câmbio (`outputs/02_decomposition_annual_pt.png`). Em **nível**, entre janeiro de 2015 (dólar a R$ 2,69) e dezembro de 2026 (R$ 5,68), o câmbio explica 58% da alta do preço do café em reais e 76% da soja; a parcela depende do ponto de partida. Em **variância**, que é o que o hedge ataca, a commodity lidera: na soja, a CBOT explica 86% da variância semanal do preço em reais, o dólar 50%, e a covariância tira 36%. A correlação semanal entre commodity e câmbio é de cerca de −0,25 nas duas: quando o real se desvaloriza, o preço em dólar das exportações brasileiras tende a cair, o que funciona como um hedge natural parcial.

**Parte 2. Diferencial (basis)** (`src/basis.py`)

Diferencial = preço CEPEA − futuro convertido para R$/saca, diário, só nas datas comuns, sem preencher feriados. A sazonalidade mensal é calculada depois de tirar a média de cada ano, para um ano extremo não dominar o padrão. Janelas de choque: café jul–dez/2021, soja jan–jun/2022, comparadas com os mesmos meses dos outros anos.

**Parte 3. Simulação de hedge** (`src/hedge.py`)

Para cada data de início *t*, compra Q sacas pelo preço CEPEA (Q = 10 mil no café, 1 milhão na soja, definido em `src/config.py`) e vende em *T* = último dia útil até *t* + 90.

- Sem hedge: Q × (S_T − S_t)
- Só futuros: vende N contratos inteiros em *t* e recompra em *T*; o resultado em dólar é convertido pela PTAX de *T* (câmbio aberto)
- Futuros + dólar: os mesmos N contratos mais a venda do nocional em dólar desses contratos, o que deixa a variação do diferencial. A versão teórica, com contratos fracionados, aparece ao lado
- **Métrica de risco:** cada resultado é dividido pelo valor da posição no início, Q × S_t, então uma janela de 2016 pesa o mesmo que uma de 2025. Reduções de variância, h* e o teste fora da amostra são todos calculados sobre esses resultados em %, para a amostra toda e para janelas que começam em 2015–2020 e em 2021–2026
- h* = inclinação da regressão (MQO) de ΔS/S_t contra ΔF/S_t, o hedge ratio de mínima variância
- Fora da amostra: h* estimado com janelas que terminam antes de 01/01/2021 e testado nas que começam depois
- O resultado dos futuros usa a série com ajuste aditivo da rolagem; a perna de dólar usa o preço real do futuro como nocional
- Checagem de liquidez: tira as janelas que começam ou terminam num dia em que a série está num contrato vencendo sem liquidez

**Volume e posicionamento** (`src/volume.py`)

- Commitments of Traders da CFTC, desagregado, só futuros (semanal, posições de terça): contrato em aberto e posição líquida de produtores/tradings, swap dealers e fundos (managed money), em % do contrato em aberto.
- Tamanho do hedge contra o volume diário do primeiro vencimento (Yahoo, um contrato só, então subestima o volume total da bolsa) e contra o contrato em aberto, nos últimos 12 meses.
- O posicionamento dos fundos prevê o preço? Posição líquida dos fundos em % do contrato em aberto contra o retorno do futuro nas 13 semanas seguintes, a partir da sexta em que o relatório sai. Tabela por quintil em `outputs/volume_<commodity>_signal.csv`.

**Métricas de risco, carrego e caixa** (`src/hedge.py`, `src/carry.py`)

- Efetividade = 1 − var(resultado com hedge) / var(resultado sem hedge), resultados em % do valor da posição; calculada também separadamente para as janelas que começam em cada ano.
- VaR 95% = menos o 5º percentil dos resultados de 90 dias; ES 95% = menos a média dos resultados nesse percentil ou abaixo. Históricos, sem distribuição assumida, números positivos são perdas, mesmas janelas antes e depois do hedge.
- Carrego: financiamento = (1 + CDI)^(dias úteis) − 1 sobre o valor da posição; pontos a termo = nocional em dólar × PTAX × ((1 + i_BRL) / (1 + i_USD) − 1), com CDI (SGS 12) e T-bill de 3 meses (`^IRX`) fixados na data de início.
- Chamadas de margem: ajuste diário do futuro na PTAX de cada dia mais a perna de dólar como um futuro de dólar da B3; a maior saída acumulada antes da venda.
- Antes de tudo isso, as checagens de dados: `src/integrity.py` (ver Arquitetura do projeto).

## Arquitetura do projeto

```mermaid
flowchart LR
  subgraph Sources
    Y[Yahoo chart API<br/>KC=F, ZS=F, listed contracts, ^IRX]
    B[Banco Central SGS<br/>PTAX 1, CDI 12]
    C[CEPEA widget<br/>+ seeded history]
    F[CFTC COT]
  end
  subgraph Store["data/raw/ (Actions cache + private backup repo)"]
    R[(futures, PTAX, CDI,<br/>CEPEA store, listed archive, run log)]
  end
  subgraph Analysis["src/"]
    P[pricing / rolls<br/>BRL per saca, roll fix]
    BA[basis]
    H[hedge<br/>90-day windows, h*, by year, VaR/ES]
    CA[carry<br/>CDI, forward points, margin]
    V[volume]
    FW[forward<br/>scenarios]
    I[integrity checks]
  end
  Y & B & C & F --> R --> P --> BA --> H --> CA
  R --> V & FW & I
  H & CA & V & FW & I --> L[docs/data/latest.json] --> W[GitHub Pages]
```


```
commodity-hedge-brazil/
├── data/
│   ├── raw/          séries baixadas (fora do repositório, ver Fontes de dados)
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
│   ├── listed_store.py  arquivo diário de todos os contratos futuros listados
│   ├── cepea_live.py CEPEA D-1 pelo widget oficial + histórico local
│   ├── carry.py      financiamento ao CDI, pontos a termo, caixa das chamadas de margem
│   ├── onepager.py   nota de 1 página em PDF (EN, PT) a partir do latest.json
│   ├── integrity.py  checagens dos dados (buracos, duplicidades, escala, saltos, rolagens)
│   ├── calendars.py  feriados de mercado dos EUA e do Brasil (a fonte está atrasada?)
│   └── persist.py    backup de data/raw/ em um repositório privado
├── assets/fonts/     Liberation Serif e Sans, usadas na nota em PDF
├── tests/            testes unitários (pytest): unidades, contratos, nocional, resultado por perna, dados
├── notebooks/
│   └── analysis.ipynb
├── outputs/          gráficos, tabelas e notas dos achados
├── docs/             página de resumo visual (GitHub Pages)
├── .github/workflows/daily.yml
├── update.py
└── run_part1.py
```

O motor fica em `src/`. Uma commodity nova é só mais uma entrada em `config.py`.

### Cenários (apêndice da página) e atualização diária

A [página](https://gabriel-chineli.github.io/commodity-hedge-brazil/#appendix) se reconstrói sozinha todo dia útil às 8h de Brasília com dados de D-1 (`.github/workflows/daily.yml` → `update.py`). O apêndice ("Cenários") não é previsão de preço. Ela mostra:

- **Curva de futuros:** todos os vencimentos listados de ICE KC / CBOT ZS (tickers por contrato do Yahoo, como `KCH27.NYB`), convertidos para R$/saca no PTAX de hoje. É o preço que um comprador consegue travar hoje para cada mês de entrega.
- **Distribuição do resultado em 90 dias** para a mesma posição comprada hoje (10 mil sacas de café, 1 milhão de soja), sem hedge, só futuros e futuros + dólar: cada janela histórica de 90 dias desde 2015 aplicada aos preços de hoje, sem tendência e escalada pela volatilidade de hoje (EWMA, λ = 0,94, voltando à média com meia-vida de 3 meses). Um único fator de escala preserva o comportamento conjunto de físico, futuro e câmbio.
- **Faixa de preço de 24 meses:** 10 mil caminhos por bootstrap em blocos de choques diários padronizados pela volatilidade.

**Fontes do robô.** Futuros pelo chart API do Yahoo, PTAX pelo SGS do Banco Central (oficial), CEPEA D-1 pelo widget público do próprio CEPEA, que funciona mesmo com o site bloqueando o download automático do histórico. O histórico do CEPEA nunca entra no repositório: vai uma vez como secret do repositório e depois fica no cache privado do Actions, crescendo um valor por dia. O mesmo cache guarda o arquivo de todos os contratos listados da ICE KC / CBOT ZS (`src/listed_store.py`): cada execução junta o histórico diário completo que o Yahoo ainda serve para cada vencimento listado, então os preços de um contrato ficam salvos depois que ele vence e some do Yahoo. Nada é commitado diariamente; a página é publicada como artefato do Pages.

**Testes antes de publicar.** Os testes unitários rodam primeiro; se falham, nada é gerado. Depois da atualização, a página e os PDFs recém-gerados também são testados (todos os valores preenchidos, mesmos números nas duas línguas, resultado principal e datas); se isso falha, nada é publicado e a última página boa continua no ar. Uma execução com falha, ou uma fonte que para de trazer dado novo, termina em vermelho no Actions. A página também confere a própria idade no navegador de quem lê e avisa "dados desatualizados" quando o robô não roda há mais de 4 dias ou quando o dado de mercado tem mais de 4 dias úteis de atraso.

**Persistência, integridade e status dos dados.** O cache do Actions pode ser apagado (7 dias sem uso, limite de 10 GB), e o arquivo de contratos listados não pode ser baixado de novo depois que um contrato vence. Por isso cada execução também copia `data/raw/` para um repositório **privado** de backup (`src/persist.py`): restaurado e combinado linha a linha antes da atualização, salvo depois, com um commit por dia e uma tag `snapshot-AAAA-MM` por mês. Os arquivos são combinados por união, então um cache perdido nunca encolhe o backup. Depois da atualização, `src/integrity.py` confere cada série: valores ausentes, datas duplicadas ou em fim de semana, buracos no calendário, preços não positivos, variações de um dia grandes demais para serem reais, mudanças de escala e saltos grandes na rolagem; um erro marca a execução como falha. A página mostra, por fonte, a data mais recente e se ela está em dia, atrasada ou com falha (nesse caso mantém o último dado bom e avisa), além da última atualização completa, a partir de um log de execuções guardado junto com os dados. A barra intradiária ao vivo do Yahoo e as barras de domingo à noite são descartadas no download, então todo preço é de fechamento.

**Configuração única (dono do repositório):**
1. Settings → Pages → Source: **GitHub Actions**.
2. Com os dois `.xls` do CEPEA em `data/raw/`, rode `python -m src.cepea_live --seed-out` e salve a saída como secret `CEPEA_SEED` (Settings → Secrets and variables → Actions). Sem ele, a página continua atualizando futuros, PTAX e a curva, mas pula as partes que dependem do CEPEA.
3. Backup privado: crie um repositório **privado** (por exemplo `commodity-hedge-data`) com um primeiro commit, um token fine-grained com Contents read/write só nesse repositório, e adicione a variável `DATA_REPO` = `dono/nome` e o secret `DATA_REPO_TOKEN` (Settings → Secrets and variables → Actions). Sem eles a execução avisa e o arquivo fica só no cache.
4. Actions → daily-update → Run workflow, uma vez.

Localmente: `python update.py` roda o pipeline inteiro.

## Instalação e execução

```bash
pip install -r requirements.txt

python run_part1.py               # parte 1: baixa futuros + PTAX, preços em R$, decomposição
python -m src.rolls               # tabela de rolagens, validação, gráfico v1 vs v2
# coloque os dois arquivos do CEPEA em data/raw/ antes (ver Fontes de dados)
python -m src.basis               # parte 2: diferencial contra o CEPEA
python -m src.hedge --commodity coffee
python -m src.hedge --commodity soy
python -m src.volume              # COT da CFTC + liquidez (baixa o COT)
pip install notebook && jupyter notebook notebooks/analysis.ipynb
```

Rode os comandos a partir da raiz do repositório. Testes: `pip install pytest && python -m pytest` (o workflow também roda a cada push e pull request).

## Limitações

1. **Dados de futuros (ver o quadro no topo).** Sem dados de contratos vencidos, o hedge é simulado no contrato que o Yahoo carrega, rolado no último dia de negociação; um hedger de verdade rolaria antes, antes do first notice, e na soja não usaria o contrato de safra velha de julho a setembro. Cada salto estimado carrega o movimento real de um dia (erro de 1,4 p.p. na única rolagem do café que dá para conferir). Tirar as janelas que começam ou terminam num contrato vencendo sem liquidez muda a resposta em 1 a 2 p.p. O robô agora arquiva todo dia cada contrato listado (`data/raw/listed_<commodity>.csv`, no cache privado do Actions); uma fonte paga (arquivos de fechamento da bolsa, Barchart, Databento) resolveria hoje.
2. **Carrego e custos.** Carrego (financiamento ao CDI, pontos a termo com taxas fixadas na data de início; juro americano = T-bill de 3 meses, porque a SOFR só começa em 2018) e chamadas de margem (ajuste diário, perna de dólar como um futuro de dólar da B3) são estimados em `src/carry.py` e aparecem ao lado dos números de risco, que mantêm a perna de dólar na PTAX à vista. Margem inicial, corretagem, emolumentos, armazenagem e bid-ask não entram: não há histórico gratuito.
3. **Janelas sobrepostas.** São ~2.850 datas de início, mas cada janela de 90 dias se sobrepõe às ~62 seguintes, então há cerca de 45 observações independentes por commodity. Os percentuais são estimativas pontuais; a faixa ano a ano (achado 9) mostra o tamanho real da incerteza.
4. **Descasamento de horário.** O CEPEA é um indicador de fechamento do físico, ICE/CBOT fecham mais tarde e a PTAX sai por volta das 13h de Brasília. Isso adiciona ruído e reduz o R².

## Próximos passos

- **Hedge no contrato que um hedger usaria de fato** (item 2.7 do plano), quando o arquivo de contratos listados tiver cerca de um ano: no café, rolar antes do first notice day para o segundo vencimento; na soja, usar o contrato de novembro (safra nova) durante a colheita brasileira. Comparar com a série do Yahoo para medir quanto o ajuste de rolagem v2 errava.
- Incluir uma nova commodity (por exemplo, milho na B3 ou na CBOT) adicionando uma entrada em `src/config.py`.

## Referências

- Johnson, L. (1960). The theory of hedging and speculation in commodity futures. *Review of Economic Studies*, 27(3).
- Ederington, L. (1979). The hedging performance of the new futures markets. *Journal of Finance*, 34(1). (Hedge ratio de mínima variância e redução de variância como medida de efetividade.)
- Hull, J. *Opções, Futuros e Outros Derivativos*. Capítulos sobre estratégias de hedge, risco de base e paridade de juros.
- Artzner, P., Delbaen, F., Eber, J.-M., Heath, D. (1999). Coherent measures of risk. *Mathematical Finance*, 9(3). (Expected shortfall.)
- Especificações dos contratos: ICE Coffee "C" (37.500 lb), CBOT Soybeans (5.000 bu). Documentação dos dados: indicadores CEPEA/ESALQ-USP, SGS do Banco Central (séries 1 e 12), Commitments of Traders da CFTC.

## Aviso

Esta é uma simulação histórica feita para estudo. Não é recomendação de investimento nem uma estratégia de hedge pronta para executar: carrego e chamadas de margem são estimados, mas custos de transação, margem inicial e execução ficam de fora, e a série de futuros é uma aproximação (ver Limitações).
