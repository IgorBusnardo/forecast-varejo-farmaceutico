"""Constroi a matriz de features da serie alvo.

Regra unica que governa este modulo: para prever o mes t so pode entrar
informacao disponivel ate t-1. Toda feature e derivada de defasagem. Nao ha
media movel centrada, nao ha estatistica calculada sobre a serie inteira.
"""
from __future__ import annotations

import duckdb
import pandas as pd

from config import ATIVIDADE_ALVO, DUCKDB_PATH

# Atividades usadas como sinal externo. O varejo se move junto: supermercado e
# combustivel sao proxy de trafego e de renda disponivel.
ACOMPANHANTES = {90671: "combustiveis", 103154: "supermercados"}


def carregar_painel() -> pd.DataFrame:
    with duckdb.connect(str(DUCKDB_PATH), read_only=True) as con:
        df = con.execute(
            """
            select atividade_codigo, data_referencia, indice
            from indice_pmc
            where indice is not null
            order by atividade_codigo, periodo
            """
        ).fetchdf()
    return df


def construir(horizonte: int = 1) -> pd.DataFrame:
    painel = carregar_painel()

    alvo = (painel[painel.atividade_codigo == ATIVIDADE_ALVO]
            .set_index("data_referencia")["indice"]
            .rename("y")
            .sort_index())

    X = pd.DataFrame(index=alvo.index)
    X["y"] = alvo

    # Defasagens. O menor lag disponivel no momento da previsao e `horizonte`:
    # prevendo t com h=3, o dado mais recente que existe e t-3.
    for lag in (0, 1, 2, 11, 12):
        X[f"lag_{horizonte + lag}"] = alvo.shift(horizonte + lag)

    base = alvo.shift(horizonte)
    X["media_3"] = base.rolling(3).mean()
    X["media_12"] = base.rolling(12).mean()
    X["desvio_12"] = base.rolling(12).std()

    # Crescimento ano contra ano, na ultima observacao conhecida.
    X["yoy"] = base / alvo.shift(horizonte + 12) - 1
    # Posicao relativa dentro do proprio ano movel: capta se a serie esta
    # acima ou abaixo do seu nivel recente.
    X["razao_nivel"] = base / X["media_12"]

    X["mes"] = X.index.month
    X["tendencia"] = range(len(X))

    for codigo, nome in ACOMPANHANTES.items():
        serie = (painel[painel.atividade_codigo == codigo]
                 .set_index("data_referencia")["indice"].sort_index())
        X[f"{nome}_lag"] = serie.reindex(X.index).shift(horizonte)
        X[f"{nome}_yoy"] = (serie.reindex(X.index).shift(horizonte)
                            / serie.reindex(X.index).shift(horizonte + 12) - 1)

    return X.dropna(subset=["y"])


if __name__ == "__main__":
    X = construir()
    print(X.tail(3).to_string())
    print("\nlinhas:", len(X), "| features:", len(X.columns) - 1)
    print("periodo:", X.index.min().date(), "a", X.index.max().date())
