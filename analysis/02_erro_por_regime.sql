-- O ganho do modelo nao e uniforme no tempo. Esta query separa o erro por
-- regime: periodo normal, choque da pandemia e recuperacao.

select
    case
        when data <  date '2020-03-01' then '1. pre-pandemia'
        when data <= date '2021-12-01' then '2. pandemia'
        else                                '3. pos-pandemia'
    end                                          as regime,
    horizonte,
    count(*)                                     as previsoes,
    round(avg(abs(sazonal_deriva - real)), 2)    as mae_baseline,
    round(avg(abs(lightgbm - real)), 2)          as mae_lightgbm
from backtest_previsao
group by 1, 2
order by 1, 2;
