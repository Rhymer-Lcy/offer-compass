# Input reference

Both files are YAML and validated strictly: an unknown key is an error, so typos surface
immediately (`offer-compass validate FILE`). Annotated templates: `offer-compass init` writes them
to your workspace; the originals are `src/offer_compass/data/{profile,offer}.template.yaml`.

## Quantities

Any field typed `Q` accepts `30000`, `[low, high]`, `[low, base, high]` or a mapping with
`value`/`base`, `low`, `high`, `source` (`verified | stated | estimate | assumption | unknown`)
and `note`. Ratings are `Q` values within 1-5.

## Offer

| Section | Field | Meaning |
|---|---|---|
| top | `id`, `name` | lowercase id (file-independent), display name |
| | `currency`, `jurisdiction`, `city` | `cn` offers need a city rule key and CNY; `flat` offers need `flat_tax` |
| `compensation` | `monthly_base` (Q) | contractual monthly base |
| | `months_per_year` | 12 plus extra months the contract guarantees (13th month etc.); extra months paid as performance or project bonuses, or "per company rules", go into the variable bonus |
| | `performance_bonus_months` or `performance_bonus_amount` (Q) | variable annual bonus; its source tag is the evidence (written or not) |
| | `performance_bonus_certainty` | `guaranteed`, `target`, `discretionary` or `unknown`; only `guaranteed` counts in the guaranteed floor (`floor.*` metrics) |
| | `performance_bonus_conditions` | eligibility and payment conditions as stated, or what is unknown |
| | `bonus_if_leaving` | `auto` (pro rata if guaranteed, else forfeit), `forfeit`, `pro_rata` or `full`: the variable bonus of the year in which you leave (stress test) |
| | `extra_months_source` | evidence for the guaranteed extra months when it differs from the base salary's |
| | `bonus_payment_delay_months` | months after the job year in which the annual bonus and extra months are paid (decides their tax year) |
| | `guaranteed_bonus`, `signing_bonus` (Q), `signing_bonus_clawback_months` | |
| | `probation_months`, `probation_pay_ratio` | |
| | `annual_raise` (Q, fraction), `cash_allowances_monthly` (Q, taxable) | |
| | `income_type` | `wages` or `service_fee` (China: counted at 80%, no separate bonus taxation) |
| `social_insurance` | `base` | `full` (contract wage), `minimum`, `none` (no employer contributions; city optional), or an amount |
| | `housing_fund_base` | `same` (follows `base`), `full`, `minimum`, or an amount |
| | `housing_fund_rate`, `housing_fund_employer_rate` | fractions, clamped to the city range |
| | `enterprise_annuity_employer_rate`, `enterprise_annuity_employee_rate` | |
| | `housing_fund_value` (Q) | offer-specific cash value of the housing fund (overrides the profile) |
| | `city_overrides` | replace any city rule field for this offer |
| `flat_tax` | `income_tax_rate`, `employee_contribution_rate`, `restricted_contribution_rate`, `equity_tax_rate` | effective rates for non-CN offers |
| `benefits` | `in_kind_monthly`, `in_kind_annual` (Q) | untaxed benefit value |
| `equity` | `kind` (`rsu`, `option`, `restricted_stock`), `units`, `strike_price`, `price_per_unit` (Q), `currency` | |
| | `retained_on_exit` | `{voluntary, involuntary}`: share of the vested equity kept on leaving (leaver terms; default 1). Used by the stress test; the part not kept counts as lost |
| | `vesting_schedule` (fractions per year), `cliff_months`, `listed` | |
| | `realization_factor` (Q) | overrides the profile default |
| | `tax_treatment` | `auto`, `listed_separate`, `private_deferral`, `flat` (+ `flat_tax_rate`) |
| `workload` | `weekly_hours` (Q, a normal week), `night_hours_per_week` (Q), `sprint_weeks_per_year`, `sprint_weekly_hours` (Q), `low_value_hours_per_week` (Q, part of weekly hours), `commute_minutes_one_way` (Q), `office_days_per_week`, `extra_hours_per_week` (Q), `paid_leave_days`, `annual_workdays` | |
| `living_costs` | `currency`, `rent_monthly`, `other_monthly`, `relocation_one_off`, `relocation_reimbursed` (Q) | currency defaults to the offer's; unset = not yet known (the offer is reported as preliminary), `0` = known to be zero |
| `contract` | `term_years`, `noncompete_months`, `noncompete_compensation_ratio` | `noncompete_months: 0` means none; leave it unset when unknown, so a constraint on it reports "to verify" |
| `ratings` | `<group>: {<sub>: Q}` | 1-5 against the rubrics in `data/criteria.yaml` |
| `facts` | `<key>: number, text or boolean` | referenced by constraints as `fact.<key>`; red-line conventions: `written_contract`, `wage_arrears`, `illegal_practices`; for overseas remote work `overseas_full_remote`, `remote_legal_basis`, `cross_border_tax_compliant` |
| `variant_of` | offer id | this offer is an alternative package from the same employer as that offer: identical inputs and unrated sub-criteria share each Monte Carlo draw |

## Profile

| Field | Meaning |
|---|---|
| `start_year`, `start_month`, `horizon_years`, `discount_rate` | projection frame (job years start in `start_month`) |
| `base_currency`, `fx` | base-currency units per unit of each other currency: a number, a range, or `{rate, as_of, source}`; ranges are scenario parameters, and `validate` warns about undated, unsourced or stale (> 90 days) rates |
| `risk_attitude` | `certainty_equivalent: {low, high, ce}` or `pessimism` in [-1, 1]; `by_domain: {financial, technical, employment, general}` coefficients |
| `valuation` | cash value of one unit of housing fund (Q), medical/pension accounts, annuity, in-kind; equity realization (Q) for listed and private equity (scenario parameters) |
| `tax` | `special_deductions_monthly`, `other_deductions_annual`, `other_income: {year: amount}` (other comprehensive income in a calendar year, net of its employee contributions), `assume_expiring_policies_extended` |
| `criteria` | `<key>: {swing, label, risk_domain, ...}`; numeric criteria take `metric`, `default` (for offers lacking it), `higher_is_better`, `worst`, `best`, `shape`; rated criteria take `sub: {<sub>: points}` |
| `workload_model` | `low_value_weight`, `overload_threshold`, `overload_multiplier`, `sprint_overload_multiplier`, `night_hour_weight` (see methodology section 4) |
| `missing.rating_base` | base value of an unrated sub-criterion (range stays 1-5) |
| `constraints` | list of `{metric, min, max, in, when, when_missing, label, strict, on_fail}`; `when` restricts a constraint to offers where that metric is set and positive (`when_missing: verify` makes an unset metric "to verify" instead of assumed not applicable); `on_fail: review` flags a violation for your decision instead of excluding the offer |
| `stress` | `tenure_months`, `gap_months`, `severance` (`statutory` or `none`), `exit` (`involuntary`, default, or `voluntary`: no severance and the voluntary equity retention) |
| `robustness` | `horizons` (extra horizons for the sensitivity table), `samples`, `seed`, `weight_concentration`, `weight_sets: {name: {criterion: swing}}` (alternative swing points to compare with) |
| `checks.hours_tradeoff_annual` | stated annual pay you would give up per weekly hour |

`financial` (default metric `pv.net_value`) and `workload` (default `workload.burden`) are
built-in numeric criteria. Any other numeric criterion needs `metric` and either
`higher_is_better` or anchors.

## Metrics

| Name | Meaning |
|---|---|
| `floor.year1.disposable_cash`, `floor.year1.gross_cash`, `floor.total.disposable_cash`, `floor.pv.cash_savings`, `floor.pv.net_value` | the same scenario without any variable bonus that is not guaranteed |
| `evidence.year1_written_share`, `evidence.year1_guaranteed_share` | share of year-1 gross cash backed by written terms, and by contractual guarantees |
| `year<t>.<item>`, `total.<item>`, `pv.<item>` | per-year, undiscounted and discounted sums of: `regular_wages`, `annual_bonus`, `signing_bonus`, `gross_cash`, `income_tax`, `employee_si`, `employee_hf`, `employee_annuity`, `employee_contributions`, `severance`, `disposable_cash`, `housing_fund`, `enterprise_annuity`, `pension_account`, `medical_account`, `restricted_nominal`, `restricted_valued`, `in_kind_nominal`, `in_kind_valued`, `equity_vest_value`, `equity_tax`, `equity_valued`, `living_costs`, `one_off_costs`, `cash_savings`, `net_value`, `employer_cost` |
| `stress.net_value`, `stress.cash_savings`, `stress.disposable_cash`, `stress.severance`, `stress.equity_valued` | totals of the stress test |
| `workload.weekly_time` (normal week), `workload.night_hours`, `workload.sprint_weekly_time`, `workload.average_weekly_time`, `workload.burden`, `workload.effective_hours`, `workload.annual_hours`, `workload.effective_hourly` | time and burden |
| `contract.statutory_violations` | number of stated terms that breach Chinese labour law |
| `equity.paper_value`, `equity.share_of_net_value` | |
| `rating.<group>.<sub>` | a rating |
| `fact.<key>`, `contract.noncompete_months`, `contract.term_years` | recorded facts |
| `offer.city`, `offer.jurisdiction`, `offer.currency`, text facts | for `in` constraints |
