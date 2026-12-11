-- One row per company-year. Ratios use the formulas of finreport/metrics.py; a zero denominator gives NULL
-- (the engine gives inf for some of them, which load_bronze exports as NULL for the reconciliation test).
with joined as (
    select
        i.company_id, i.fiscal_year, i.source, i.data_origin,
        i.* exclude (company_id, fiscal_year, source, data_origin, _source_dataset, _source_file, _file_sha256, _loaded_at),
        b.* exclude (company_id, fiscal_year, source, data_origin, _source_dataset, _source_file, _file_sha256, _loaded_at),
        c.* exclude (company_id, fiscal_year, source, data_origin, net_income_vnd_mn, depreciation_amortization_vnd_mn,
                     _source_dataset, _source_file, _file_sha256, _loaded_at)
    from {{ ref('int_income_statement') }} i
    join {{ ref('int_balance_sheet') }} b using (company_id, fiscal_year)
    join {{ ref('int_cashflow') }} c using (company_id, fiscal_year)
)
select
    j.*,
    j.total_current_assets_vnd_mn / nullif(j.total_current_liabilities_vnd_mn, 0) as current_ratio_x,
    (j.short_term_debt_vnd_mn + j.long_term_debt_vnd_mn) / nullif(j.total_equity_vnd_mn, 0) as debt_to_equity_x,
    j.net_income_vnd_mn / nullif(j.revenue_vnd_mn, 0) * 100 as net_margin_pct,
    j.net_cash_from_operating_activities_vnd_mn / nullif(j.net_income_vnd_mn, 0) as cfo_to_net_income_x,
    j.operating_profit_vnd_mn / nullif(j.interest_expense_vnd_mn, 0) as interest_coverage_x,
    l.risk_label_12m
from joined j
left join {{ ref('int_risk_labels') }} l using (company_id, fiscal_year)
