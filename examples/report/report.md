# Offer evaluation report

> Synthetic example profile - not a real person's preferences.

offer-compass 0.9.0. Profile `example-engineer`: start 2027-01, horizon 3 years, discount rate 3.0%, pessimism coefficient 0.30 (by risk domain: employment 0.40, technical 0.00), currency CNY.

Inputs: `bank-shenzhen.yaml` 6c5f17352bc5, `bigtech-shanghai.yaml` 4089b13fd7d9, `profile.yaml` 196760492c36, `remote-overseas.yaml` 9686e3d8b3c2, `startup-hangzhou.yaml` 0952f3fe52ea (SHA-256 prefixes).

## 1. Ranking

The score is 0-100 (100 = best on every criterion at the anchors). The band runs from the pessimistic to the optimistic scenario; the point score sits inside it according to the pessimism coefficient.

| Rank | Offer | Score | Band | First in samples (inputs / weights / both) | Constraints |
|---|---|---|---|---|---|
| 1 | Example Overseas SaaS Co. - Remote Engineer (contractor) (`remote-overseas`) | 55.4 | 47.8 to 66.1 | 100% / 97% / 90% | ok |
| 2 | Example Foreign Bank Tech Centre - Engineer (`bank-shenzhen`) | 47.6 | 42.7 to 54.7 | 0% / 1% / 3% | ok |
| 3 | Example Listed Internet Co. - Senior Engineer (`bigtech-shanghai`) | 44.5 | 38.8 to 59.2 | 0% / 3% / 7% | review |
| 4 | Example Robotics Startup - Lead Engineer (`startup-hangzhou`) | 39.3 | 30.4 to 67.5 | 0% / 0% / 0% | to verify |

Constraints: ok = every applicable hard constraint holds even in the pessimistic case; to verify = at least one depends on missing or uncertain information (see section 2); review = a provisional limit (on_fail: review) is violated and needs your decision; excluded = at least one is violated even in the optimistic case.

Decision readiness: an offer is decision-ready only when no material information is missing and no material input is still a placeholder; otherwise its result is a preliminary comparison. Advisories do not block on their own.

| Offer | Readiness | Missing or unresolved | Provisional inputs | Advisories |
|---|---|---|---|---|
| `remote-overseas` | preliminary | 1% of the total weight rests on unrated sub-criteria | - | 1 numeric input(s) carry no source tag |
| `bank-shenzhen` | decision-ready | - | - | 5 numeric input(s) carry no source tag; city contribution rules not fully verified (see notes) |
| `bigtech-shanghai` | preliminary | variable bonus payment conditions not stated; to verify: Weekly time <= 72 h; review: Non-compete <= 6 months (provisional: weigh compensation and scope) | - | 5 numeric input(s) carry no source tag; city contribution rules not fully verified (see notes) |
| `startup-hangzhou` | preliminary | 4% of the total weight rests on unrated sub-criteria; variable bonus payment conditions not stated; to verify: Weekly time <= 72 h | - | 4 numeric input(s) carry no source tag; city contribution rules not fully verified (see notes) |

## 2. Hard constraints

pass = holds even in the pessimistic case; fail = violated even in the optimistic case; to verify (range) = depends on where the truth falls in the stated range; to verify (missing) = the information is not available yet; n/a = the constraint does not apply to this offer; review = a provisional limit is violated, flagged for your decision rather than excluding the offer. Insufficient information is never treated as a pass or a fail.

| Constraint | `remote-overseas` | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|
| First-year take-home >= 250k | pass (478,740 to 516,180) | pass (342,599 to 401,999) | pass (500,704 to 585,904) | pass (411,083 to 486,893) |
| Weekly time <= 72 h | pass (44.00 to 56.00) | pass (45.50 to 53.50) | to verify (range) (62.50 to 73.50) | to verify (range) (53.33 to 73.33) |
| Non-compete <= 6 months (provisional: weigh compensation and scope) | pass (0.00) | pass (0.00) | review (violated, not excluding) (12.00) | pass (0.00) |
| Acceptable city (none = remote) | pass (offer.city = none) | pass (offer.city = shenzhen) | pass (offer.city = shanghai) | pass (offer.city = hangzhou) |
| Lawful remote work | pass (1.00) | n/a (fact.overseas_full_remote not set: assumed not applicable) | n/a (fact.overseas_full_remote not set: assumed not applicable) | n/a (fact.overseas_full_remote not set: assumed not applicable) |

## 3. Money (base scenario, CNY)

### Year 1

| Item | `remote-overseas` | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|
| Gross cash | 553,800 | 495,000 | 690,000 | 525,600 |
| Income tax | 56,340 | 36,787 | 88,861 | 68,458 |
| Employee social insurance + housing fund + annuity | 0 | 85,914 | 79,235 | 8,050 |
| Disposable cash | 497,460 | 372,299 | 521,904 | 449,093 |
| Restricted assets, nominal | 0 | 149,333 | 108,665 | 9,338 |
| Restricted assets, valued | 0 | 109,370 | 72,444 | 4,963 |
| In-kind benefits, valued | 0 | 14,080 | 8,160 | 0 |
| Equity vesting, paper value | 0 | 0 | 71,000 | 75,000 |
| Equity, valued | 0 | 0 | 59,778 | 12,000 |
| Living costs | 114,000 | 120,000 | 138,000 | 96,000 |
| One-off costs (relocation) | 0 | 0 | 5,000 | 20,000 |
| Cash savings | 383,460 | 266,379 | 387,064 | 333,093 |
| Net economic value | 383,460 | 375,749 | 519,285 | 350,055 |
| Employer's total cost | 553,800 | 641,132 | 838,056 | 543,300 |
| Annual bonus taxed | service fee | separate | separate | separate |
| Floor: disposable cash without non-guaranteed bonuses | 497,460 | 314,999 | 500,704 | 411,083 |
| Floor basis | contractual (in writing) | contractual (in writing) | contractual (in writing) | provisional: 6% not in writing |

### Whole horizon (3 years)

| Metric: base (pessimistic to optimistic) | `remote-overseas` | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|
| Present value of net economic value | 1,138,583 (1,047,069 to 1,233,651) | 1,093,648 (980,573 to 1,197,446) | 1,429,648 (1,217,144 to 1,788,478) | 1,144,877 (927,903 to 1,585,594) |
| Present value of cash savings | 1,138,583 (1,047,069 to 1,233,651) | 772,240 (666,601 to 871,096) | 1,078,447 (953,671 to 1,311,967) | 1,096,182 (913,656 to 1,281,979) |
| Total disposable cash (undiscounted) | 1,532,652 (1,436,220 to 1,632,877) | 1,125,048 (1,014,177 to 1,228,695) | 1,521,291 (1,389,615 to 1,766,471) | 1,456,237 (1,263,848 to 1,652,165) |
| Floor: present value of net economic value | 1,138,583 (1,047,069 to 1,233,651) | 936,831 (903,604 to 959,402) | 1,352,774 (1,217,144 to 1,535,990) | 1,045,200 (927,903 to 1,374,895) |
| Equity share of net value | 0% | 0% | 10% (5% to 15%) | 3% (0% to 18%) |
| Stress: net value if the job ends at month 12 + 3 months gap | 354,960 (336,240 to 373,680) | 316,052 | 501,316 (465,082 to 556,450) | 313,656 (301,656 to 402,456) |
| Weekly time incl. commute (h) | 48.0 (44.0 to 56.0) | 48.5 (45.5 to 53.5) | 67.5 (62.5 to 73.5) | 60.3 (53.3 to 73.3) |
| Year-1 disposable cash per hour of job time | 222.4 (183.5 to 251.7) | 164.7 (137.4 to 189.6) | 162.4 (143.1 to 196.9) | 154.4 (116.3 to 189.4) |

## 4. Criterion scores and contributions

Each cell: value 0-100 at the point estimate, band, and contribution to the total (weight x value). Each criterion's point estimate uses the pessimism coefficient of its risk domain.

| Criterion | Weight | Risk domain | `remote-overseas` | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|---|---|
| Risk-adjusted economic value (`financial`) | 26% | financial 0.30 | 21.3 [13.8 to 35.5] -> 5.6 | 15.3 [6.1 to 31.3] -> 4.0 | 50.9 [33.6 to 100.0] -> 13.4 | 17.6 [0.0 to 76.4] -> 4.6 |
| Time burden (`workload`) | 16% | general 0.30 | 50.2 [23.3 to 80.0] -> 7.9 | 66.7 [55.0 to 81.7] -> 10.5 | 0.0 [0.0] -> 0.0 | 10.1 [0.0 to 55.6] -> 1.6 |
| Career development (`career`) | 18% | technical 0.00 | 71.9 [68.8 to 75.0] -> 13.2 | 46.9 [43.8 to 50.0] -> 8.6 | 67.7 [64.6 to 70.8] -> 12.5 | 87.5 [83.3 to 91.7] -> 16.1 |
| Company health (`company`) | 9% | employment 0.40 | 50.2 [45.0 to 62.5] -> 4.6 | 72.5 [72.5] -> 6.7 | 69.0 [67.5 to 72.5] -> 6.4 | 36.5 [27.5 to 65.0] -> 3.4 |
| Organisation and management (`organization`) | 8% | general 0.30 | 56.7 [52.8 to 63.9] -> 4.5 | 58.3 [58.3] -> 4.6 | 39.2 [33.3 to 50.0] -> 3.1 | 61.7 [50.0 to 83.3] -> 4.9 |
| Employment security and terms (`security`) | 7% | employment 0.40 | 65.0 [65.0] -> 4.3 | 95.0 [95.0] -> 6.2 | 60.0 [60.0] -> 3.9 | 53.0 [50.0 to 60.0] -> 3.5 |
| Location and lifestyle (`lifestyle`) | 11% | general 0.30 | 95.0 [95.0] -> 10.0 | 65.0 [65.0] -> 6.8 | 50.0 [50.0] -> 5.3 | 50.0 [50.0] -> 5.3 |
| Overseas fully remote (`remote`) | 5% | general 0.30 | 100.0 [100.0] -> 5.3 | 0.0 [0.0] -> 0.0 | 0.0 [0.0] -> 0.0 | 0.0 [0.0] -> 0.0 |

- `financial` value function: 0 at 927,903, 100 at 1,788,478 (local scale from these offers; shape 0), metric `pv.net_value`.
- `workload` value function: 0 at 70, 100 at 40 (anchors from the profile; shape 0), metric `workload.burden`.
- `remote` value function: 0 at 0, 100 at 1 (anchors from the profile; shape 0), metric `fact.overseas_full_remote`.

Ratings (1-5) and their provenance:

| Sub-criterion | `remote-overseas` | `bank-shenzhen` | `bigtech-shanghai` | `startup-hangzhou` |
|---|---|---|---|---|
| Career development / Technical relevance | 4 (unspecified) | 3 (unspecified) | 4 (unspecified) | 5 (unspecified) |
| Career development / Learning | 3 to 4 (unspecified) | 2 to 3 (unspecified) | 3 to 4 (unspecified) | 5 (unspecified) |
| Career development / Scope and autonomy | 4 (unspecified) | 3 (unspecified) | 2 (unspecified) | 5 (unspecified) |
| Career development / Team quality | 4 (unspecified) | 3 (unspecified) | 4 (unspecified) | 3 to 4 (unspecified) |
| Career development / Future employability | 4 (unspecified) | 3 (unspecified) | 5 (unspecified) | 3 to 4 (unspecified) |
| Company health / Financial health / runway | 3 to 4 (unspecified) | 5 (unspecified) | 5 (verified) | 2 to 3 (estimate) |
| Company health / Existing business quality | 3 (unspecified) | 4 (unspecified) | 4 (unspecified) | 2 (unspecified) |
| Company health / Incremental growth prospects | 3 (unspecified) | 2 (unspecified) | 3 (unspecified) | 3 to 5 (unspecified) |
| Company health / Competitive position | 3 (unspecified) | 4 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Company health / Organisational stability | 2 to 4 (unspecified) | 4 (unspecified) | 2 to 3 (unspecified) | 1 to 5 (unknown) |
| Organisation and management / Direct manager / leadership | 3 (unspecified) | 3 (unspecified) | 2 to 4 (unspecified) | 4 (unspecified) |
| Organisation and management / Culture and ways of working | 4 (unspecified) | 4 (unspecified) | 2 (unspecified) | 4 (unspecified) |
| Organisation and management / Execution efficiency | 4 (unspecified) | 2 (unspecified) | 3 (unspecified) | 4 (unspecified) |
| Organisation and management / Performance evaluation fairness | 3 (unspecified) | 4 (unspecified) | 2 (unspecified) | 1 to 5 (unknown) |
| Organisation and management / Resource adequacy | 1 to 5 (unknown) | 3 (unspecified) | 4 (unspecified) | 1 to 5 (unknown) |
| Employment security and terms / Contract protection | 2 (unspecified) | 5 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Employment security and terms / Compensation reliability | 4 (unspecified) | 5 (unspecified) | 4 (unspecified) | 2 to 3 (unspecified) |
| Employment security and terms / Freedom to leave | 5 (unspecified) | 5 (unspecified) | 2 (unspecified) | 5 (unspecified) |
| Employment security and terms / Probation risk | 3 (unspecified) | 4 (unspecified) | 3 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Location fit | 5 (unspecified) | 3 (unspecified) | 4 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Flexibility / remote | 5 (unspecified) | 4 (unspecified) | 2 (unspecified) | 3 (unspecified) |
| Location and lifestyle / Fit with personal constraints | 4 (unspecified) | 4 (unspecified) | 3 (unspecified) | 3 (unspecified) |

## 5. Robustness

Monte Carlo: 1000 samples per mode, seed 20261201. Shares are stability under the stated ranges and weight perturbation, not probabilities that an offer is truly best. Samples are ranked on sampled values without the pessimism adjustment, so an offer with more upside can win more samples than the leader by point score; a split like that means the choice turns on your risk attitude. The three shares in section 1 rank the full weighted score (unrated sub-criteria are sampled across 1-5 too).

First on the financial criterion alone, inputs sampled: `remote-overseas` 0%, `bank-shenzhen` 0%, `bigtech-shanghai` 100%, `startup-hangzhou` 0%.

Weight break-even for the leader `remote-overseas` (other weights rescaled proportionally):

- `financial` (weight 26%): `bigtech-shanghai` leads if this weight rises above 46%.
- `workload` (weight 16%): `bank-shenzhen` leads if this weight rises above 43%.
- `career` (weight 18%): `startup-hangzhou` leads if this weight rises above 60%.
- `company` (weight 9%): `bank-shenzhen` leads if this weight rises above 33%.
- `organization` (weight 8%): `startup-hangzhou` leads if this weight rises above 78%.
- `security` (weight 7%): `bank-shenzhen` leads if this weight rises above 26%.
- `lifestyle` (weight 11%): no weight in 0-100% changes the leader.
- `remote` (weight 5%): no weight in 0-100% changes the leader.

Cash break-even (extra disposable cash per year, every year of the horizon, that would tie the leader):

- `bank-shenzhen`: 89,290 per year
- `bigtech-shanghai`: 123,957 per year
- `startup-hangzhou`: 183,015 per year

Horizon sensitivity (base 3 years; local scales re-derived for each horizon, so compare ranks rather than scores across columns):

| Offer | 1 y | 2 y | 3 y | 4 y | 5 y |
|---|---|---|---|---|---|
| `remote-overseas` | #1 (55.9) | #1 (55.5) | #1 (55.4) | #1 (55.4) | #1 (55.6) |
| `bank-shenzhen` | #2 (48.7) | #2 (47.8) | #2 (47.6) | #2 (47.5) | #2 (47.7) |
| `bigtech-shanghai` | #3 (46.8) | #3 (45.3) | #3 (44.5) | #3 (44.0) | #3 (43.5) |
| `startup-hangzhou` | #4 (37.4) | #4 (38.5) | #4 (39.3) | #4 (40.1) | #4 (41.0) |

The leader is the same at every horizon.

Decision frontier: `remote-overseas` leads `bank-shenzhen`, the best offer from another employer, by 7.8 points. It would tie if:

- Career development: `bank-shenzhen` were rated 1.70 points higher on average than `remote-overseas` on every sub-criterion
- Location and lifestyle: `bank-shenzhen` were rated 2.98 points higher on average than `remote-overseas` on every sub-criterion
- Company health: `bank-shenzhen` were rated 3.40 points higher on average than `remote-overseas` on every sub-criterion (out of reach: the 1-5 scale allows at most 3.25 from the current ratings)
- Organisation and management: `bank-shenzhen` were rated 3.97 points higher on average than `remote-overseas` on every sub-criterion
- Employment security and terms: `bank-shenzhen` were rated 4.77 points higher on average than `remote-overseas` on every sub-criterion (out of reach: the 1-5 scale allows at most 2.80 from the current ratings)
- workload: the job at `remote-overseas` took 12.6 more hours a normal week
- with no variable bonus at either, `remote-overseas` still leads by 13.9 points

Missing information: each offer's unrated sub-criteria set to 1 (worst) and to 5 (best), everything else unchanged:

| Offer | Unrated sub-criteria | Score | Unknowns at worst | Unknowns at best |
|---|---|---|---|---|
| `remote-overseas` | 1 | 55.4 | 55.1 | 56.0 |
| `bank-shenzhen` | 0 | 47.6 | 47.6 | 47.6 |
| `bigtech-shanghai` | 0 | 44.5 | 44.5 | 44.5 |
| `startup-hangzhou` | 3 | 39.3 | 37.9 | 42.3 |

`remote-overseas` stays first even with its unknowns at worst and those of every other employer's offers at best.

Rank reversal check (local scales: financial): removing any single offer leaves the order of the others unchanged.

Implied trade-off: under these weights and scales, one fewer hour per week is worth about 5,996 per year.
You stated 6,000; the implied value is 1.00 times that, consistent (within a factor of two).

Money equivalent of each criterion's full swing (worst to best anchor, or rating 1 to 5 on every sub-criterion), per year, implied by the weights and the financial scale (a local scale: it changes with the offers):

| Criterion | Per year |
|---|---|
| Risk-adjusted economic value | 299,776 |
| Career development | 209,843 |
| Time burden | 179,866 |
| Location and lifestyle | 119,910 |
| Company health | 104,922 |
| Organisation and management | 89,933 |
| Employment security and terms | 74,944 |
| Overseas fully remote | 59,955 |

## 6. Data quality

How much of each offer rests on documents versus estimates and placeholders. Year-1 gross cash is split by the tag of the input each amount comes from (verified = in writing) and by certainty (guaranteed, target, discretionary, unknown): written is not the same as guaranteed. `evidence.year1_written_share` and `evidence.year1_guaranteed_share` can be used in a constraint. Weight shares count rating criteria only; the money inputs are listed by tag.

| Offer | Year-1 gross cash by source | Year-1 gross cash by certainty | Rating weight by source | Money/time inputs by source |
|---|---|---|---|---|
| `remote-overseas` | verified 100% | guaranteed 100% | unknown 1%, unspecified 52% | estimate 5, unspecified 1, verified 1 |
| `bank-shenzhen` | stated 13%, verified 87% | guaranteed 87%, target 13% | unspecified 53% | estimate 1, stated 2, unspecified 5, verified 3 |
| `bigtech-shanghai` | stated 6%, verified 94% | guaranteed 94%, target 6% | unspecified 50%, verified 3% | estimate 3, stated 3, unspecified 5, verified 2 |
| `startup-hangzhou` | stated 14%, verified 86% | guaranteed 92%, target 8% | estimate 3%, unknown 4%, unspecified 45% | estimate 4, stated 2, unspecified 4, verified 1 |

## 7. Notes, assumptions and rules

- criterion 'financial' uses a local scale (927,903 to 1,788,478 across these offers); its weight then means 'importance of this range'. Set worst/best anchors in the profile to make scores comparable across runs.
- criterion 'workload': bigtech-shanghai, startup-hangzhou reach beyond the anchors (70.00 to 40.00) in at least one scenario; scores are clamped there, so differences beyond an anchor do not count. Widen the anchors, or set extrapolate: true for a linear criterion.
- remote-overseas: stress test assumes no statutory severance (no local labour contract with social insurance)
- shenzhen social insurance rules (2026-07-01 to 2027-06-30) are marked 'partial': Re-checked 2026-12-01. Pension bases (province-wide, no end date, so also Jan-Jun 2027), employer pension 16%, medical base and tier-1 rates (employer 6% + 0.5% maternity, employee 2%; tier 2 for non-hukou employees is 1.5%/0.5%) read on official pages. The medical base follows the calendar year: the 2026 values are used for 2027 until the 2027 base is published. Unemployment rates unconfirmed (secondary sources give 0.8%/0.2% or 0.7%/0.3%; the national 1% total rate was extended only to 2025-12-31). Housing fund: lower limit 2700 and the rule "3x the 2025 average wage" read officially, the 48471 upper limit only on a non-official site; rates 5-12% (search summary); the employee rate may exceed the employer's. No common housing fund rate: set it in the offer.
- social insurance (shenzhen): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-07-01 to 2027-06-30
- 2028-2029: separate annual-bonus taxation expired on 2027-12-31; bonus taxed with comprehensive income
- shanghai social insurance rules (2026-07-01 to 2027-06-30) are marked 'partial': Unemployment 0.5%/0.5% confirmed only to 2025-12-31. Employee rates from a search summary of the official Q&A. The voluntary supplementary housing fund (1%-5% each side) is not modelled. Employer medical 9% valid to 2027-02-28.
- bigtech-shanghai year 1: bonus 160,000 is just above the 144,000 separate-taxation threshold; it nets 400 less than a bonus at the threshold
- social insurance (shanghai): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-07-01 to 2027-06-30
- 2028-2029: listed equity separate taxation expired on 2027-12-31; vested equity taxed at the margin of comprehensive income
- hangzhou social insurance rules (2026-01-01 to 2026-12-31) are marked 'partial': Unemployment rates not confirmed (0.5%/0.5% assumed). Medical base inferred from the 60%/300% rule. Housing fund from the provincial-agency centre's notice (search summary only), not the city centre's. No common housing fund rate: set it in the offer.
- social insurance (hangzhou): no published version is in force on 1 July of 2027-2029; reused the version effective 2026-01-01 to 2026-12-31
- Workload burden: low-value hours count 1.5x; weekly time above 55 h counts 2x.
- Rules used: exchange rate USD = 7.1 (6.8-7.4) CNY as of 2026-11-30, illustrative rate and range for the synthetic example; hangzhou social insurance 2026-01-01..2026-12-31; individual income tax table from 2019-01-01; remote-overseas: no social insurance or housing fund contributions; remote-overseas: taxed as service fees (80% of income counted); shanghai social insurance 2026-07-01..2027-06-30; shenzhen social insurance 2026-07-01..2027-06-30.
- China income tax is the annual reconciliation result per calendar year, attributed to job years (a mid-year start splits a job year; tax.other_income shares the year's deductions); monthly withholding is not modelled. Bonuses are paid in the last month of a job year.
- Social insurance and housing fund bases follow the contractual monthly wage; real employers may use the previous year's average wage or a lower declared base (set social_insurance.base).
- Employer pension and medical contributions go to pooled funds and are not counted as your assets; only personal-account parts are, at your valuation factors.
- Equity: vested value per year x (1 - tax rate) x realization factor; no refresh grants, no price growth beyond the stated range.
- Stress test: the job ends after the stated tenure, the variable bonus of the final year is forfeited, sign-on inside the clawback window is repaid, statutory severance is paid (wage cap approximated by the city's contribution ceiling), then a job-search gap with living costs.
- Pessimistic/optimistic scenarios move every input to the same end of its range at once (the widest band the stated ranges allow); the Monte Carlo samples inputs independently.

This report is decision support, not financial, tax or legal advice. Verify tax and social-insurance figures against your payslip or the local authority before relying on them.
