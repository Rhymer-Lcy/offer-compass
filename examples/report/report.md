# Offer evaluation report

> Synthetic example profile - not a real person's preferences.

offer-compass 0.1.0. Profile `example-engineer`: start year 2027, horizon 3 years, discount rate 3.0%, pessimism coefficient 0.30, currency CNY.

Inputs: `bank-shenzhen.yaml` e829caf9ecfa, `bigtech-shanghai.yaml` 293b4c65a23b, `profile.yaml` 32e4e5251c1f, `startup-hangzhou.yaml` c76a235a9fad (SHA-256 prefixes).

## 1. Ranking

The score is 0-100 (100 = best on every criterion at the anchors). The band runs from the pessimistic to the optimistic scenario; the point score sits inside it according to the pessimism coefficient.

| Rank | Offer | Score | Band | First in samples (inputs / weights / both) | Constraints |
|---|---|---|---|---|---|
| 1 | Example Foreign Bank Tech Centre - Engineer (`bank-shenzhen`) | 50.1 | 45.1 to 57.9 | 43% / 52% / 42% | ok |
| 2 | Example Listed Internet Co. - Senior Engineer (`bigtech-shanghai`) | 48.0 | 41.2 to 66.7 | 49% / 41% / 46% | check |
| 3 | Example Robotics Startup - Lead Engineer (`startup-hangzhou`) | 43.6 | 32.1 to 71.6 | 8% / 6% / 11% | check |

Constraints: ok = every hard constraint holds even in the pessimistic case; check = at least one depends on unresolved uncertainty (see section 2); excluded = at least one is violated even in the optimistic case.

## 2. Hard constraints

pass = holds even in the pessimistic case; fail = violated even in the optimistic case; uncertain = depends on where the truth falls in the range.

| Constraint | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|
| First-year take-home >= 250k | pass (342,599 to 401,999) | pass (500,704 to 585,904) | pass (411,083 to 486,893) |
| Weekly time <= 72 h | pass (45.50 to 53.50) | uncertain (62.50 to 73.50) | uncertain (53.33 to 73.33) |
| Non-compete <= 12 months | pass (0.00) | pass (12.00) | pass (0.00) |
| Acceptable city | pass (offer.city = shenzhen) | pass (offer.city = shanghai) | pass (offer.city = hangzhou) |

## 3. Money (base scenario, CNY)

### Year 1

| Item | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|
| Gross cash | 495,000 | 690,000 | 525,600 |
| Income tax | 36,787 | 88,861 | 68,458 |
| Employee social insurance + housing fund + annuity | 85,914 | 79,235 | 8,050 |
| Disposable cash | 372,299 | 521,904 | 449,093 |
| Restricted assets, nominal | 149,333 | 108,665 | 9,338 |
| Restricted assets, valued | 109,370 | 72,444 | 4,963 |
| In-kind benefits, valued | 14,080 | 8,160 | 0 |
| Equity vesting, paper value | 0 | 71,000 | 75,000 |
| Equity, valued | 0 | 59,778 | 12,000 |
| Living costs | 120,000 | 138,000 | 96,000 |
| One-off costs (relocation) | 0 | 5,000 | 20,000 |
| Cash savings | 266,379 | 387,064 | 333,093 |
| Net economic value | 375,749 | 519,285 | 350,055 |
| Employer's total cost | 641,132 | 838,056 | 543,300 |
| Annual bonus taxed | separate | separate | separate |

### Whole horizon (3 years)

| Metric: base (pessimistic to optimistic) | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|
| Present value of net economic value | 1,093,648 (980,573 to 1,197,446) | 1,429,648 (1,219,527 to 1,777,832) | 1,144,877 (927,903 to 1,585,594) |
| Present value of cash savings | 772,240 (666,601 to 871,096) | 1,078,447 (953,671 to 1,311,967) | 1,096,182 (913,656 to 1,281,979) |
| Total disposable cash (undiscounted) | 1,125,048 (1,014,177 to 1,228,695) | 1,521,291 (1,389,615 to 1,766,471) | 1,456,237 (1,263,848 to 1,652,165) |
| Equity share of net value | 0% | 10% (5% to 15%) | 3% (0% to 18%) |
| Stress: net value if the job ends at month 12 + 3 months gap | 316,052 | 501,316 (466,054 to 551,914) | 313,656 (301,656 to 402,456) |
| Weekly time incl. commute (h) | 48.5 (45.5 to 53.5) | 67.5 (62.5 to 73.5) | 60.3 (53.3 to 73.3) |
| Year-1 disposable cash per hour of job time | 164.7 (137.4 to 189.6) | 162.4 (143.1 to 196.9) | 154.4 (116.3 to 189.4) |

## 4. Criterion scores and contributions

Each cell: value 0-100 at the point estimate, band, and contribution to the total (weight x value). Each criterion's point estimate uses the pessimism coefficient of its risk domain.

| Criterion | Weight | Risk domain | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|---|
| Risk-adjusted economic value (`financial`) | 28% | financial 0.30 | 15.5 [6.2 to 31.7] -> 4.3 | 51.6 [34.3 to 100.0] -> 14.3 | 17.9 [0.0 to 77.4] -> 5.0 |
| Time burden (`workload`) | 17% | general 0.30 | 66.7 [55.0 to 81.7] -> 11.1 | 5.8 [0.0 to 25.0] -> 1.0 | 22.6 [0.0 to 55.6] -> 3.8 |
| Career development (`career`) | 19% | technical 0.30 | 45.9 [43.8 to 50.0] -> 8.9 | 66.8 [64.6 to 70.8] -> 13.0 | 86.2 [83.3 to 91.7] -> 16.8 |
| Company health (`company`) | 10% | employment 0.30 | 72.5 [72.5] -> 7.0 | 69.2 [67.5 to 72.5] -> 6.7 | 38.0 [27.5 to 65.0] -> 3.7 |
| Organisation and management (`organization`) | 8% | general 0.30 | 58.3 [58.3] -> 4.9 | 39.2 [33.3 to 50.0] -> 3.3 | 61.7 [50.0 to 83.3] -> 5.1 |
| Employment security and terms (`security`) | 7% | employment 0.30 | 95.0 [95.0] -> 6.6 | 60.0 [60.0] -> 4.2 | 53.5 [50.0 to 60.0] -> 3.7 |
| Location and lifestyle (`lifestyle`) | 11% | general 0.30 | 65.0 [65.0] -> 7.2 | 50.0 [50.0] -> 5.6 | 50.0 [50.0] -> 5.6 |

- `financial` value function: 0 at 927,903, 100 at 1,777,832 (local scale from these offers; shape 0), metric `pv.net_value`.
- `workload` value function: 0 at 70, 100 at 40 (anchors from the profile; shape 0), metric `workload.weekly_time`.

Ratings (1-5) and their provenance:

| Sub-criterion | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|
| Career development / Technical relevance | 3 (unspecified) | 4 (unspecified) | 5 (unspecified) |
| Career development / Learning | 2 to 3 (unspecified) | 3 to 4 (unspecified) | 5 (unspecified) |
| Career development / Scope and autonomy | 3 (unspecified) | 2 (unspecified) | 5 (unspecified) |
| Career development / Team quality | 3 (unspecified) | 4 (unspecified) | 3 to 4 (unspecified) |
| Career development / Future employability | 3 (unspecified) | 5 (unspecified) | 3 to 4 (unspecified) |
| Company health / Financial health / runway | 5 (unspecified) | 5 (verified) | 2 to 3 (estimate) |
| Company health / Existing business quality | 4 (unspecified) | 4 (unspecified) | 2 (unspecified) |
| Company health / Incremental growth prospects | 2 (unspecified) | 3 (unspecified) | 3 to 5 (unspecified) |
| Company health / Competitive position | 4 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Company health / Organisational stability | 4 (unspecified) | 2 to 3 (unspecified) | 1 to 5 (unknown) |
| Organisation and management / Direct manager / leadership | 3 (unspecified) | 2 to 4 (unspecified) | 4 (unspecified) |
| Organisation and management / Culture and ways of working | 4 (unspecified) | 2 (unspecified) | 4 (unspecified) |
| Organisation and management / Execution efficiency | 2 (unspecified) | 3 (unspecified) | 4 (unspecified) |
| Organisation and management / Performance evaluation fairness | 4 (unspecified) | 2 (unspecified) | 1 to 5 (unknown) |
| Organisation and management / Resource adequacy | 3 (unspecified) | 4 (unspecified) | 1 to 5 (unknown) |
| Employment security and terms / Contract protection | 5 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Employment security and terms / Compensation reliability | 5 (unspecified) | 4 (unspecified) | 2 to 3 (unspecified) |
| Employment security and terms / Freedom to leave | 5 (unspecified) | 2 (unspecified) | 5 (unspecified) |
| Employment security and terms / Probation risk | 4 (unspecified) | 3 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Location fit | 3 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Flexibility / remote | 4 (unspecified) | 2 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Fit with personal constraints | 4 (unspecified) | 3 (unspecified) | 3 (unspecified) |

## 5. Robustness

Monte Carlo: 1000 samples per mode, seed 20261201. Shares are stability under the stated ranges and weight perturbation, not probabilities that an offer is truly best. Samples are ranked on sampled values without the pessimism adjustment, so an offer with more upside can win more samples than the leader by point score; a split like that means the choice turns on your risk attitude.

Weight break-even for the leader `bank-shenzhen` (other weights rescaled proportionally):

- `financial` (weight 28%): `bigtech-shanghai` leads if this weight rises above 32%.
- `workload` (weight 17%): `bigtech-shanghai` leads if this weight falls below 14%.
- `career` (weight 19%): `bigtech-shanghai` leads if this weight rises above 27%.
- `company` (weight 10%): no weight in 0-100% changes the leader.
- `organization` (weight 8%): `startup-hangzhou` leads if this weight rises above 69%.
- `security` (weight 7%): `bigtech-shanghai` leads if this weight falls below 1%.
- `lifestyle` (weight 11%): no weight in 0-100% changes the leader.

Cash break-even (extra disposable cash per year, every year of the horizon, that would tie the leader):

- `bigtech-shanghai`: 22,048 per year
- `startup-hangzhou`: 69,096 per year

Implied trade-off: under these weights and scales, one fewer hour per week is worth about 5,921 per year.
You stated 6,000; the implied value is 0.99 times that, consistent (within a factor of two).

## 6. Data quality

How much of each offer rests on documents versus estimates and placeholders. Weight shares count rating criteria only; the money inputs are listed by tag.

| Offer | Rating weight by source | Money/time inputs by source |
|---|---|---|
| `bank-shenzhen` | unspecified 56% | estimate 1, stated 2, unspecified 5, verified 3 |
| `bigtech-shanghai` | unspecified 53%, verified 3% | estimate 3, stated 3, unspecified 5, verified 2 |
| `startup-hangzhou` | estimate 3%, unknown 5%, unspecified 48% | estimate 4, stated 2, unspecified 4, verified 1 |

## 7. Notes, assumptions and rules

- criterion 'financial' uses a local scale (927,903 to 1,777,832 across these offers); its weight then means 'importance of this range'. Set worst/best anchors in the profile to make scores comparable across runs.
- shenzhen social insurance rules (2026-07-01 to 2027-06-30) are marked 'partial': Medical tier 1 (mandatory for local hukou; employer 6% + 0.5% maternity), medical base for calendar 2026. Unemployment 0.8%/0.2% confirmed only to 2024-12-31. Employer pension 16% is the national rate (a local 1% for local hukou not confirmed). Housing fund bounds from a non-official site. No common housing fund rate: set it in the offer.
- social insurance (shenzhen): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-07-01 to 2027-06-30
- 2028-2029: separate annual-bonus taxation expired on 2027-12-31; bonus taxed with comprehensive income
- shanghai social insurance rules (2026-07-01 to 2027-06-30) are marked 'partial': Unemployment 0.5%/0.5% confirmed only to 2025-12-31. Employee rates from a search summary of the official Q&A. The voluntary supplementary housing fund (1%-5% each side) is not modelled. Employer medical 9% valid to 2027-02-28.
- bigtech-shanghai year 1: bonus 160,000 is just above the 144,000 separate-taxation threshold; it nets 400 less than a bonus at the threshold
- social insurance (shanghai): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-07-01 to 2027-06-30
- 2028-2029: listed equity separate taxation expired on 2027-12-31; vested equity taxed at the margin of comprehensive income
- hangzhou social insurance rules (2026-01-01 to 2026-12-31) are marked 'partial': Unemployment rates not confirmed (0.5%/0.5% assumed). Medical base inferred from the 60%/300% rule. Housing fund from the provincial-agency centre's notice (search summary only), not the city centre's. No common housing fund rate: set it in the offer.
- social insurance (hangzhou): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-01-01 to 2026-12-31
- Rules used: hangzhou social insurance 2026-01-01..2026-12-31; individual income tax table from 2019-01-01; shanghai social insurance 2026-07-01..2027-06-30; shenzhen social insurance 2026-07-01..2027-06-30.
- Each job year is treated as one tax year (annual reconciliation result); a mid-year start changes bracket progression in the first calendar year.
- Social insurance and housing fund bases follow the contractual monthly wage; real employers may use the previous year's average wage or a lower declared base (set social_insurance.base).
- Employer pension and medical contributions go to pooled funds and are not counted as your assets; only personal-account parts are, at your valuation factors.
- Equity: vested value per year x (1 - tax rate) x realization factor; no refresh grants, no price growth beyond the stated range.
- Stress test: the job ends after the stated tenure, the variable bonus of the final year is forfeited, sign-on inside the clawback window is repaid, statutory severance is paid (wage cap approximated by the city's contribution ceiling), then a job-search gap with living costs.
- Pessimistic/optimistic scenarios move every input to the same end of its range at once (the widest band the stated ranges allow); the Monte Carlo samples inputs independently.

This report is decision support, not financial, tax or legal advice. Verify tax and social-insurance figures against your payslip or the local authority before relying on them.
