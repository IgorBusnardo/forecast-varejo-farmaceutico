"""Orquestrador: ingestao incremental -> backtest -> grafico.

    python run.py                 # tudo
    python run.py --sem-ingestao  # reusa o que ja esta no DuckDB
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import backtest  # noqa: E402
import ingest  # noqa: E402
import report  # noqa: E402

log = logging.getLogger("pipeline")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sem-ingestao", action="store_true")
    parser.add_argument("--sem-grafico", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(name)s | %(message)s")

    if not args.sem_ingestao:
        log.info("1/3 ingestao incremental (API SIDRA -> DuckDB)")
        ingest.run()

    log.info("2/3 backtest com origem deslizante")
    resumo = backtest.persistir()
    for h, bloco in resumo.groupby("horizonte"):
        log.info("horizonte %s: melhor = %s (MAE %.3f)", h,
                 bloco.sort_values("MAE").iloc[0]["modelo"],
                 bloco["MAE"].min())

    if not args.sem_grafico:
        log.info("3/3 grafico")
        report.run()

    log.info("pipeline concluido")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
