"""Gera o grafico do README a partir das tabelas de backtest no DuckDB."""
from __future__ import annotations

import logging

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import DUCKDB_PATH, ROOT

log = logging.getLogger(__name__)
OUT = ROOT / "docs" / "backtest.png"

CORES = {"real": "#1a202c", "sazonal_deriva": "#2b6cb0", "lightgbm": "#c05621"}


def run():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DUCKDB_PATH), read_only=True) as con:
        prev = con.execute(
            "select * from backtest_previsao where horizonte = 1 order by data"
        ).fetchdf()
        met = con.execute(
            "select modelo, horizonte, \"MAE\" from backtest_metrica order by horizonte, \"MAE\""
        ).fetchdf()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7),
                                   gridspec_kw={"height_ratios": [2, 1]})

    ax1.plot(prev.data, prev.real, color=CORES["real"], lw=1.8, label="observado")
    ax1.plot(prev.data, prev.sazonal_deriva, color=CORES["sazonal_deriva"], lw=1.2,
             label="sazonal + deriva (baseline)")
    ax1.plot(prev.data, prev.lightgbm, color=CORES["lightgbm"], lw=1.2, ls="--",
             label="LightGBM")
    ax1.set_title("Volume de vendas no varejo farmacêutico — previsão 1 mês à frente\n"
                  "126 origens deslizantes, 2016–2026 (índice PMC/IBGE, 2022=100)",
                  fontsize=12, loc="left")
    ax1.set_ylabel("índice")
    ax1.legend(frameon=False, fontsize=9)
    ax1.spines[["top", "right"]].set_visible(False)

    largura = 0.35
    modelos = ["naive_sazonal", "naive", "lightgbm", "sazonal_deriva"]
    for i, h in enumerate(sorted(met.horizonte.unique())):
        valores = [met[(met.horizonte == h) & (met.modelo == m)]["MAE"].iloc[0] for m in modelos]
        ax2.bar([x + i * largura for x in range(len(modelos))], valores, largura,
                label=f"horizonte {h} mês(es)",
                color="#2b6cb0" if h == 1 else "#90cdf4")

    ax2.set_xticks([x + largura / 2 for x in range(len(modelos))])
    ax2.set_xticklabels(["ingênuo\nsazonal", "ingênuo", "LightGBM", "sazonal\n+ deriva"], fontsize=9)
    ax2.set_ylabel("MAE (menor é melhor)")
    ax2.set_title("O baseline vence em 1 mês. O modelo só compensa em 3.",
                  fontsize=11, loc="left")
    ax2.legend(frameon=False, fontsize=9)
    ax2.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(OUT, dpi=140)
    log.info("gravado %s", OUT)
    return OUT


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
