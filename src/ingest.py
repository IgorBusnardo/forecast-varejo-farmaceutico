"""Ingestao incremental da PMC/IBGE via API SIDRA.

Duas propriedades que a carga precisa ter, e que sao o ponto deste modulo:

1. Idempotente -- rodar duas vezes nao duplica nem altera nada. A tabela tem
   chave primaria (atividade, periodo) e a escrita e um upsert.
2. Sensivel a revisao -- o IBGE republica meses ja divulgados. Buscar apenas o
   que e novo congelaria numeros desatualizados, entao toda execucao rebusca
   LOOKBACK_MESES para tras e sobrescreve.
"""
from __future__ import annotations

import json
import logging
import urllib.request
from datetime import date

import duckdb

from config import (AGREGADO, API_BASE, ATIVIDADES, DUCKDB_PATH, LOOKBACK_MESES,
                    PRIMEIRO_PERIODO, TIMEOUT_S, TIPO_INDICE, VARIAVEL)

log = logging.getLogger(__name__)
UA = {"User-Agent": "pmc-previsao-varejo", "Accept-Encoding": "identity"}

SEM_VALOR = {"-", "...", "..", "X", ""}

DDL = """
create table if not exists indice_pmc (
    atividade_codigo integer not null,
    atividade_nome   varchar not null,
    periodo          integer not null,   -- AAAAMM
    data_referencia  date    not null,
    indice           double,
    coletado_em      timestamp not null,
    primary key (atividade_codigo, periodo)
);
"""


def periodo_para_data(periodo: int) -> date:
    return date(periodo // 100, periodo % 100, 1)


def meses_antes(periodo: int, n: int) -> int:
    """Recua `n` meses de um periodo AAAAMM."""
    total = (periodo // 100) * 12 + (periodo % 100) - 1 - n
    return (total // 12) * 100 + (total % 12) + 1


def watermark(con: duckdb.DuckDBPyConnection, atividade: int) -> int | None:
    linha = con.execute(
        "select max(periodo) from indice_pmc where atividade_codigo = ? and indice is not null",
        [atividade],
    ).fetchone()
    return linha[0] if linha and linha[0] is not None else None


def janela_de_busca(ultimo: int | None) -> str:
    """Periodo a pedir a API: tudo na primeira carga, janela de revisao depois."""
    if ultimo is None:
        return f"{PRIMEIRO_PERIODO}-999912"
    return f"{meses_antes(ultimo, LOOKBACK_MESES)}-999912"


def buscar(atividade: int, periodo: str) -> list[dict]:
    url = (f"{API_BASE}/t/{AGREGADO}/n1/all/v/{VARIAVEL}/p/{periodo}"
           f"/c11046/{TIPO_INDICE}/c85/{atividade}")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        bruto = json.loads(resp.read().decode("utf-8"))
    return bruto[1:]  # a primeira linha e o cabecalho descritivo, nao dado


def normalizar(registros: list[dict], atividade: int) -> list[tuple]:
    """Resposta da API -> tuplas prontas para o upsert.

    Separada da chamada HTTP de proposito: e a parte com regra de negocio
    (periodo, valor ausente) e e o que os testes exercitam sem rede.
    """
    linhas = []
    for r in registros:
        periodo = int(r["D3C"])
        valor = r["V"]
        linhas.append((
            atividade,
            ATIVIDADES[atividade],
            periodo,
            periodo_para_data(periodo),
            None if valor in SEM_VALOR else float(valor),
        ))
    return linhas


def run() -> int:
    DUCKDB_PATH.parent.mkdir(parents=True, exist_ok=True)
    gravadas = 0

    with duckdb.connect(str(DUCKDB_PATH)) as con:
        con.execute(DDL)

        for atividade in ATIVIDADES:
            ultimo = watermark(con, atividade)
            periodo = janela_de_busca(ultimo)
            linhas = normalizar(buscar(atividade, periodo), atividade)

            con.executemany(
                """
                insert into indice_pmc values (?, ?, ?, ?, ?, now())
                on conflict (atividade_codigo, periodo) do update set
                    indice = excluded.indice,
                    coletado_em = excluded.coletado_em
                """,
                linhas,
            )
            gravadas += len(linhas)
            log.info("%-32s watermark=%s janela=%s -> %s linhas",
                     ATIVIDADES[atividade], ultimo, periodo, len(linhas))

        total, ativs, ini, fim = con.execute(
            "select count(*), count(distinct atividade_codigo), min(periodo), max(periodo)"
            " from indice_pmc where indice is not null"
        ).fetchone()

    log.info("indice_pmc: %s observacoes, %s atividades, %s a %s", total, ativs, ini, fim)
    return gravadas


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
