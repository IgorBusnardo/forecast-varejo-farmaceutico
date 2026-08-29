"""Backtest com origem deslizante (rolling origin).

O erro mais comum em previsao de serie temporal e validar com split aleatorio:
o modelo passa a ver o futuro e o resultado fica bonito e mentiroso. Aqui a
origem anda mes a mes; a cada passo o modelo so ve o que existia naquela data e
preve o mes seguinte.

Os baselines nao sao formalidade. Em serie mensal com sazonalidade forte, o
ingenuo sazonal (repetir o mesmo mes do ano passado) e dificil de bater, e um
modelo que nao o supere nao deve ser publicado como se superasse.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from features import construir

log = logging.getLogger(__name__)

INICIO_TESTE = "2016-01-01"  # ~10 anos de origens, inclui pandemia
MIN_TREINO = 60              # 5 anos antes da primeira previsao


def _lgbm(treino: pd.DataFrame, alvo_linha: pd.DataFrame) -> float:
    from lightgbm import LGBMRegressor

    features = [c for c in treino.columns if c != "y"]
    modelo = LGBMRegressor(
        n_estimators=300, learning_rate=0.05, num_leaves=15,
        min_child_samples=10, subsample=0.9, colsample_bytree=0.9,
        verbose=-1, random_state=42,
    )
    modelo.fit(treino[features], treino["y"], categorical_feature=["mes"])
    return float(modelo.predict(alvo_linha[features])[0])


def rodar(horizonte: int = 1) -> pd.DataFrame:
    X = construir(horizonte=horizonte).dropna()
    origens = X.index[X.index >= INICIO_TESTE]
    log.info("horizonte %s mes(es) | %s origens de %s a %s",
             horizonte, len(origens), origens.min().date(), origens.max().date())

    linhas = []
    for data in origens:
        treino = X[X.index < data]
        if len(treino) < MIN_TREINO:
            continue
        atual = X.loc[[data]]

        linhas.append({
            "data": data,
            "real": atual["y"].iloc[0],
            # Ingenuo: ultimo valor conhecido.
            "naive": atual[f"lag_{horizonte}"].iloc[0],
            # Ingenuo sazonal: mesmo mes do ano anterior.
            "naive_sazonal": atual[f"lag_{horizonte + 11}"].iloc[0],
            # Sazonal com deriva: corrige o ano passado pelo crescimento recente.
            "sazonal_deriva": atual[f"lag_{horizonte + 11}"].iloc[0] * (1 + atual["yoy"].iloc[0]),
            "lightgbm": _lgbm(treino, atual),
        })

    return pd.DataFrame(linhas).set_index("data")


def metricas(resultado: pd.DataFrame) -> pd.DataFrame:
    modelos = [c for c in resultado.columns if c != "real"]
    real = resultado["real"]

    linhas = []
    for m in modelos:
        erro = resultado[m] - real
        linhas.append({
            "modelo": m,
            "MAE": np.abs(erro).mean(),
            "RMSE": np.sqrt((erro ** 2).mean()),
            "MAPE_%": (np.abs(erro / real)).mean() * 100,
            "vies": erro.mean(),
        })

    tabela = pd.DataFrame(linhas).set_index("modelo")
    # Skill score: quanto o modelo reduz de MAE contra o ingenuo sazonal.
    # Negativo significa que o modelo e pior que repetir o ano passado.
    referencia = tabela.loc["naive_sazonal", "MAE"]
    tabela["ganho_vs_sazonal_%"] = (1 - tabela["MAE"] / referencia) * 100
    return tabela.sort_values("MAE").round(3)


def persistir(horizontes=(1, 3)) -> pd.DataFrame:
    """Roda o backtest e grava previsoes e metricas no DuckDB.

    Persistir em vez de so imprimir permite consultar o resultado em SQL
    (ver analysis/) e reusar no relatorio sem reajustar 126 modelos.
    """
    import duckdb

    from config import DUCKDB_PATH

    previsoes, resumos = [], []
    for h in horizontes:
        resultado = rodar(horizonte=h)
        previsoes.append(resultado.assign(horizonte=h).reset_index())
        resumos.append(metricas(resultado).reset_index().assign(horizonte=h))

    df_prev = pd.concat(previsoes, ignore_index=True)
    df_met = pd.concat(resumos, ignore_index=True)

    with duckdb.connect(str(DUCKDB_PATH)) as con:
        con.execute("create or replace table backtest_previsao as select * from df_prev")
        con.execute("create or replace table backtest_metrica as select * from df_met")

    log.info("gravado backtest_previsao (%s linhas) e backtest_metrica (%s linhas)",
             len(df_prev), len(df_met))
    return df_met


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    resumo = persistir()
    for h, bloco in resumo.groupby("horizonte"):
        print(f"\n===== horizonte {h} mes(es) =====")
        print(bloco.drop(columns="horizonte").set_index("modelo").to_string())
