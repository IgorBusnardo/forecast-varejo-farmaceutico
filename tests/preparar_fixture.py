"""Reconstroi o banco a partir da fixture versionada, sem chamar a API.

O CI roda isto antes dos testes. Motivo: um push nao pode falhar porque a API
do IBGE esta fora do ar ou porque o IBGE revisou um numero. A disponibilidade
real da fonte e checada pelo workflow `fonte`, semanal e separado.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import DUCKDB_PATH  # noqa: E402
from ingest import DDL  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "indice_pmc.csv"


def run() -> int:
    DUCKDB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DUCKDB_PATH)) as con:
        con.execute("drop table if exists indice_pmc")
        con.execute(DDL)
        con.execute(
            "insert into indice_pmc select *, now() from read_csv(?, header = true)",
            [str(FIXTURE)],
        )
        total = con.execute("select count(*) from indice_pmc").fetchone()[0]
    print(f"fixture carregada: {total} linhas em {DUCKDB_PATH}")
    return total


if __name__ == "__main__":
    run()
