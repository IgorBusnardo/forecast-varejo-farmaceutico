"""Teste de vazamento temporal.

E o teste que mais importa num projeto de previsao. Uma feature construida com
informacao do proprio mes que se quer prever produz backtest otimista e modelo
inutil em producao. Aqui a propriedade e verificada, nao assumida.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from features import construir  # noqa: E402


@pytest.fixture(scope="module")
def matriz():
    return construir(horizonte=1)


def test_lag_1_e_o_valor_do_mes_anterior(matriz):
    assert matriz["lag_1"].iloc[5] == pytest.approx(matriz["y"].iloc[4])


def test_lag_12_e_o_mesmo_mes_do_ano_anterior(matriz):
    assert matriz["lag_12"].iloc[20] == pytest.approx(matriz["y"].iloc[8])


def test_nenhuma_feature_replica_o_alvo(matriz):
    """Se alguma coluna correlaciona ~1.0 com y no mesmo instante, ela carrega
    o proprio alvo -- vazamento."""
    correlacoes = matriz.drop(columns=["y"]).corrwith(matriz["y"]).abs()
    assert correlacoes.max() < 0.999, correlacoes.sort_values().tail(3)


@pytest.mark.parametrize("horizonte", [1, 3, 6])
def test_defasagem_minima_respeita_o_horizonte(horizonte):
    """Prevendo t com h meses de antecedencia, nada mais recente que t-h pode
    entrar. A menor defasagem disponivel tem que ser exatamente h."""
    X = construir(horizonte=horizonte)
    lags = [int(c.split("_")[1]) for c in X.columns if c.startswith("lag_")]
    assert min(lags) == horizonte
