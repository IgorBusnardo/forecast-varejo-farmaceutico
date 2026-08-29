-- Perfil sazonal do varejo farmaceutico: qual mes concentra volume.
-- Roda em: duckdb data/pmc.duckdb < analysis/01_sazonalidade.sql

with base as (
    -- `//` e divisao inteira: com `/` o DuckDB devolveria 2026.01 e cada mes
    -- viraria seu proprio ano, zerando a particao.
    select periodo // 100 as ano, periodo % 100 as mes, indice
    from indice_pmc
    where atividade_codigo = 103155 and indice is not null
),
normalizado as (
    -- Indice do mes dividido pela media do proprio ano: isola sazonalidade
    -- do crescimento de nivel ao longo de duas decadas.
    select mes, indice / avg(indice) over (partition by ano) as razao
    from base
)
select
    mes,
    round(avg(razao) * 100, 1)      as indice_sazonal,
    round(stddev(razao) * 100, 1)   as dispersao
from normalizado
group by 1
order by 1;
