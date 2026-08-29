"""Testes da carga incremental.

O que importa testar aqui nao e a API do IBGE -- e a aritmetica de janela e a
idempotencia. Nenhum teste faz rede.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import LOOKBACK_MESES, PRIMEIRO_PERIODO  # noqa: E402
from ingest import DDL, janela_de_busca, meses_antes, normalizar, periodo_para_data  # noqa: E402


@pytest.mark.parametrize("periodo,n,esperado", [
    (202606, 1, 202605),
    (202601, 1, 202512),      # vira o ano
    (202601, 12, 202501),
    (202303, 15, 202112),     # mais de um ano para tras
    (202012, 0, 202012),
])
def test_meses_antes(periodo, n, esperado):
    assert meses_antes(periodo, n) == esperado


def test_periodo_para_data():
    assert periodo_para_data(202603) == date(2026, 3, 1)


def test_primeira_carga_pede_serie_inteira():
    assert janela_de_busca(None).startswith(str(PRIMEIRO_PERIODO))


def test_carga_incremental_reprocessa_janela_de_revisao():
    """O IBGE revisa meses ja publicados: a janela precisa voltar no tempo,
    nao comecar no mes seguinte ao watermark."""
    janela = janela_de_busca(202606)
    inicio = int(janela.split("-")[0])
    assert inicio == meses_antes(202606, LOOKBACK_MESES)
    assert inicio < 202606


def test_normalizar_trata_ausente_e_numero():
    registros = [
        {"D3C": "200301", "V": "-"},
        {"D3C": "200302", "V": "24.87825"},
    ]
    linhas = normalizar(registros, 103155)
    assert linhas[0][4] is None
    assert linhas[1][4] == pytest.approx(24.87825)
    assert linhas[1][3] == date(2003, 2, 1)


def test_upsert_e_idempotente():
    """Reexecutar a carga com os mesmos dados nao pode duplicar linha nem
    multiplicar valor. Rodamos o mesmo lote duas vezes e uma revisao depois."""
    con = duckdb.connect(":memory:")
    con.execute(DDL)
    lote = normalizar([{"D3C": "202601", "V": "100.0"}], 103155)

    sql = """
        insert into indice_pmc values (?, ?, ?, ?, ?, now())
        on conflict (atividade_codigo, periodo) do update set
            indice = excluded.indice, coletado_em = excluded.coletado_em
    """
    con.executemany(sql, lote)
    con.executemany(sql, lote)
    assert con.execute("select count(*) from indice_pmc").fetchone()[0] == 1

    revisado = normalizar([{"D3C": "202601", "V": "101.5"}], 103155)
    con.executemany(sql, revisado)
    assert con.execute("select count(*) from indice_pmc").fetchone()[0] == 1
    assert con.execute("select indice from indice_pmc").fetchone()[0] == pytest.approx(101.5)
