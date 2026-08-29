"""Registro da fonte SIDRA/IBGE e caminhos do projeto."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("PMC_DATA_DIR", ROOT / "data"))
DUCKDB_PATH = DATA_DIR / "pmc.duckdb"

# Pesquisa Mensal de Comercio (PMC/IBGE), agregado 8883.
# Variavel 7169 = numero-indice (2022 = 100), sem ajuste sazonal: o ajuste e
# justamente o que o modelo precisa aprender, entao a serie entra crua.
API_BASE = "https://apisidra.ibge.gov.br/values"
AGREGADO = 8883
VARIAVEL = 7169
TIPO_INDICE = 56736  # volume de vendas no comercio varejista ampliado

# As 14 atividades da pesquisa. O alvo e a farmaceutica; as demais entram como
# painel de comparacao e como fonte de features (o varejo se move junto).
ATIVIDADE_ALVO = 103155
ATIVIDADES = {
    103155: "Farmaceuticos e perfumaria",
    90671: "Combustiveis e lubrificantes",
    90672: "Alimentos, bebidas e fumo",
    103154: "Hipermercados e supermercados",
    90673: "Tecidos, vestuario e calcados",
    2759: "Moveis e eletrodomesticos",
    31555: "Moveis",
    31556: "Eletrodomesticos",
    103156: "Livros, jornais e papelaria",
    103157: "Informatica e comunicacao",
    103158: "Outros artigos de uso pessoal",
    103159: "Veiculos, motos, partes e pecas",
    2762: "Material de construcao",
    56741: "Atacado alimenticio",
}

# O IBGE REVISA meses ja publicados. Uma carga incremental que so busca o que e
# novo congela numeros errados, entao toda execucao rebusca esta janela para
# tras e faz upsert. E o detalhe que separa carga incremental de carga ingenua.
LOOKBACK_MESES = 12

PRIMEIRO_PERIODO = 200301  # antes disso a serie ampliada nao tem valor
TIMEOUT_S = 120
