# Previsão de vendas no varejo farmacêutico

[![testes](https://github.com/IgorBusnardo/forecast-varejo-farmaceutico/actions/workflows/testes.yml/badge.svg)](https://github.com/IgorBusnardo/forecast-varejo-farmaceutico/actions/workflows/testes.yml)
[![fonte](https://github.com/IgorBusnardo/forecast-varejo-farmaceutico/actions/workflows/fonte.yml/badge.svg)](https://github.com/IgorBusnardo/forecast-varejo-farmaceutico/actions/workflows/fonte.yml)

Previsão do índice de volume de vendas do varejo farmacêutico brasileiro, a partir da **Pesquisa Mensal de Comércio do IBGE**. Carga incremental via API SIDRA, backtest com origem deslizante e comparação honesta contra baselines.

![Backtest com origem deslizante, 2016–2026](docs/backtest.png)

---

## O achado

**Um baseline de duas linhas vence o LightGBM na previsão de 1 mês.**

126 origens deslizantes entre 2016 e 2026, previsão do mês seguinte:

| Modelo | MAE | MAPE | Ganho vs. ingênuo sazonal |
|---|---:|---:|---:|
| **sazonal + deriva** | **2,79** | **3,07%** | **+49,8%** |
| LightGBM | 3,60 | 3,94% | +35,2% |
| ingênuo sazonal | 5,56 | 5,99% | — |
| ingênuo | 5,65 | 6,20% | −1,7% |

O baseline é literalmente: *pegue o mesmo mês do ano passado e corrija pelo crescimento ano-contra-ano mais recente*.

Em 3 meses à frente a conclusão se inverte:

| Modelo | MAE | MAPE | Ganho vs. ingênuo sazonal |
|---|---:|---:|---:|
| **LightGBM** | **4,69** | **5,11%** | **+42,8%** |
| ingênuo | 5,49 | 5,86% | +33,1% |
| sazonal + deriva | 6,27 | 6,86% | +23,6% |
| ingênuo sazonal | 8,20 | 8,73% | — |

E o padrão se mantém em todos os regimes — não é artefato da pandemia:

| Regime | h=1: baseline / LGBM | h=3: baseline / LGBM |
|---|---:|---:|
| Pré-pandemia (50 meses) | **1,61** / 2,63 | 4,37 / **3,62** |
| Pandemia (22 meses) | **5,02** / 5,69 | 8,05 / **6,66** |
| Pós-pandemia (54 meses) | **2,97** / 3,65 | 7,30 / **4,87** |

### Por que o modelo perde no curto prazo

O viés do LightGBM é negativo e cresce com o horizonte (−1,43 em h=1, −2,80 em h=3): ele **subestima sistematicamente**. É visível no gráfico, na fase de crescimento pós-2022.

A causa é estrutural, não de ajuste: modelos de árvore não extrapolam. A previsão é sempre uma média de folhas construídas com valores já vistos, então uma série em tendência de alta é puxada para baixo. O baseline não tem esse problema porque a deriva é multiplicativa e acompanha o nível.

Em 1 mês, sazonalidade e nível recente explicam quase tudo — e o baseline captura os dois de graça. Em 3 meses a inércia se dissipa, sobra estrutura para o modelo aprender, e aí ele compensa.

**A conclusão prática:** para reposição de estoque com lead time curto, o baseline serve e custa nada manter. O modelo só se paga em decisão com horizonte maior.

## A sazonalidade que a série mostra

`analysis/01_sazonalidade.sql` — índice de cada mês contra a média do próprio ano:

| Mês | Índice sazonal |
|---|---:|
| Dezembro | **114,5** |
| Agosto / Outubro / Novembro | ~103 |
| Fevereiro | **88,3** |

Dezembro roda 14,5% acima da média anual e fevereiro 11,7% abaixo — uma amplitude de 26 pontos que qualquer previsão precisa capturar antes de tentar qualquer coisa mais sofisticada.

---

## Arquitetura

```mermaid
flowchart LR
    A["API SIDRA / IBGE<br/>agregado 8883"] -->|src/ingest.py<br/>upsert incremental| B[("DuckDB<br/>indice_pmc")]
    B -->|src/features.py| C["matriz de features<br/>só defasagens"]
    C -->|src/backtest.py| D["origem deslizante<br/>4 modelos × 126 origens"]
    D --> E[("backtest_previsao<br/>backtest_metrica")]
    E -->|src/report.py| F["gráfico"]
    E -->|analysis/*.sql| G["análise em SQL"]
```

## A carga incremental

Três propriedades, e nenhuma é enfeite:

**Watermark.** A primeira execução busca a série inteira (2003-01 em diante). As seguintes partem do último período com valor.

**Janela de revisão.** O IBGE **republica meses já divulgados**. Uma carga que só busca o que é novo congela números desatualizados, então toda execução rebusca 12 meses para trás.

**Upsert.** A tabela tem chave primária `(atividade, período)` e a escrita é `ON CONFLICT DO UPDATE`. Rodar duas vezes não duplica linha nem altera valor; uma revisão sobrescreve o número antigo.

```
1ª execução:  watermark=None    janela=200301-999912  ->  282 linhas
2ª execução:  watermark=202606  janela=202506-999912  ->   13 linhas
```

14 atividades da pesquisa entram na carga, não só a farmacêutica: combustíveis e supermercados viram feature externa, e o painel permite comparação setorial.

## O rigor do backtest

O erro mais comum em previsão de série temporal é validar com split aleatório — o modelo passa a ver o futuro e o resultado fica bonito e mentiroso.

Aqui a origem anda mês a mês. A cada passo o modelo é reajustado com janela expansiva e só enxerga o que existia naquela data.

Toda feature é derivada de defasagem — não há média móvel centrada nem estatística calculada sobre a série inteira. Prevendo o mês *t* com horizonte *h*, a menor defasagem disponível é exatamente *h*. Isso não é assumido: é [testado](tests/test_features.py).

Os baselines não são formalidade. Sem eles, "MAPE de 3,9%" parece bom — até alguém perguntar quanto dá repetir o ano passado.

## Testes e CI

16 testes com pytest, em dois grupos:

- **Carga** — aritmética de janela na virada de ano, watermark, e idempotência do upsert (mesmo lote duas vezes → uma linha; revisão → valor atualizado). Nenhum teste faz rede.
- **Vazamento temporal** — `lag_1` é mesmo o mês anterior, nenhuma feature correlaciona ~1,0 com o alvo no mesmo instante, e a defasagem mínima respeita o horizonte em h=1, 3 e 6.

Dois workflows, com responsabilidades separadas:

- **`testes`** — roda a cada push, sobre a fixture versionada em `tests/fixtures/`. Determinístico: valida a lógica, não a disponibilidade de um serviço externo.
- **`fonte`** — semanal. Chama a API SIDRA de verdade e confirma que continua respondendo no formato esperado. Falha aqui significa que o IBGE mudou algo, não que o código quebrou.

## Como rodar

```bash
pip install -r requirements.txt
```

```bash
python run.py
```

Ingestão incremental, backtest e gráfico. Para reusar o que já está no DuckDB:

```bash
python run.py --sem-ingestao
```

Sem acesso à API, a fixture reconstrói o banco:

```bash
python tests/preparar_fixture.py
```

## Limitações

- **É índice agregado nacional, não venda de loja.** Serve para direção de mercado; não substitui previsão por SKU ou por ponto de venda, que exige dado transacional.
- A atividade da PMC agrega **farmacêuticos, médicos, ortopédicos, perfumaria e cosméticos**. Não é possível isolar medicamento dentro dela.
- Base 2022 = 100. Comparações de nível entre séries de bases diferentes não são válidas.
- O backtest reajusta o modelo a cada origem, o que é correto mas custa 126 ajustes por horizonte. Em produção com horizonte curto, o baseline dispensa isso inteiro.
- Não há intervalo de previsão, só previsão pontual. Para decisão de estoque, o intervalo importa tanto quanto o ponto.

## Próximos passos

- Intervalo de previsão por quantile regression, e avaliação por pinball loss
- Horizonte 6 e 12 meses, para achar onde o ganho do modelo satura
- Testar modelo linear com dummies sazonais e tendência — provavelmente vence o LightGBM em h=1 e é mais barato de manter
- Previsão hierárquica: prever as 14 atividades e reconciliar contra o total do varejo

## Estrutura

```
src/       ingest (carga incremental), features, backtest, report
analysis/  queries SQL sobre o resultado do backtest
tests/     pytest e a fixture que torna o CI determinístico
run.py     orquestrador
```

## Licença

MIT — ver [LICENSE](LICENSE). Dados públicos do IBGE, via [API SIDRA](https://apisidra.ibge.gov.br).
