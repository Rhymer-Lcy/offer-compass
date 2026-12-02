# Methodology

This document describes exactly what offer-compass computes, why, and what it leaves out. The
code is the reference; section names below match the modules in `src/offer_compass/`.

## 1. Design goals

1. **Separate what is known from what is assumed.** Every input can be a range with a provenance
   tag; every output is a band, and the report shows how much of each offer rests on estimates.
2. **No arbitrary precision.** Scores are shown to one decimal with their band; probabilities
   are never invented. The Monte Carlo reports stability under *your stated ranges*, not the
   probability that an offer is best.
3. **No double counting.** Money appears in exactly one criterion. Rubrics for the rated
   criteria tell you not to rate pay, and company health excludes equity upside (already in money).
4. **Explainable and reproducible.** The aggregation is additive, so every contribution is exact;
   reports are byte-deterministic for the same inputs (seeded sampling, no timestamps) and record
   short hashes of the input files.
5. **Personal parameters are elicited, not defaulted.** Weights, risk attitude and valuation
   factors come from a questionnaire; templates carry placeholders that parse but are labelled as such.

## 2. Inputs and provenance (`quantity.py`, `models.py`)

A quantity `Q` holds `low <= base <= high` and a source: `verified` (written in a contract or
offer letter), `stated` (said but not written), `estimate` (your own estimate), `assumption`
(placeholder), `unknown` (missing, filled by policy), `unspecified` (a bare number). Shorthands:
`30000`, `[28000, 32000]`, `[1, 2, 4]`, `{value: 30000, source: verified}`.

A *picker* chooses one value per scenario. Each input knows whether more is better (income) or
worse (hours, rent): the **pessimistic** scenario takes the bad end of every range at once, the
**optimistic** the good end. This perfectly correlated choice yields the widest band the ranges
allow; the Monte Carlo (section 8) samples inputs independently instead.

What the scenarios guarantee. Most outcomes move in one direction with each input (more salary
is better, more rent is worse), so taking every input at its unfavourable end gives the lowest
value the stated ranges allow. Separate annual-bonus taxation breaks that monotonicity: at each
threshold of its monthly table one more yuan of bonus can cost thousands in tax, so a bonus just
above a threshold *inside* the range can leave less than the low end. For a variable bonus with a
range, the pessimistic (optimistic) scenario therefore also evaluates the bonus at every
threshold inside the range and one fen (0.01, the smallest unit of money) above it, for each year
of the horizon, and keeps the lowest (highest) present value of net economic value; the report
notes when an interior point replaced the end.

What this does and does not prove: with every other input held at its scenario end, the
scenario's present value of net economic value bounds that metric over the variable-bonus range
(amounts are in fen). It is not a proven global bound. A guaranteed extra month or a fixed bonus
can itself cross a threshold as the salary varies inside its range, and a raise moves later
years' thresholds; those joint interior points are not searched. The scenarios are therefore
coherent, representative extremes, exact for the bonus dimension; the Monte Carlo samples
interior points of all inputs.

## 3. Cash-flow projection (`finance.py`)

For each job year `t = 1..H` of the horizon, starting in `start_month` of `start_year`:

- Base salary grows by the raise: `b_t = b_1 (1 + g)^(t-1)`.
- Regular wages: `b_t x (12 - p_t) + b_t x r x p_t + allowances x 12`, where `p_t` are the
  probation months falling in year `t` and `r` the probation pay ratio.
- Annual bonus: `(months_per_year - 12) x b_t + guaranteed + variable` (variable in months of
  base or as an amount). Sign-on in year 1.

**China contributions.** The social-insurance base is the contractual monthly wage (or the city
minimum, or a declared amount), clamped to the city's `[min, max]`; the medical base may have its
own bounds (Shenzhen, Guangzhou). Employee contributions: pension, medical (plus any fixed monthly
amount), unemployment; housing fund at the offer's rate on the housing-fund base, clamped to the
city's rate range; optional enterprise annuity. Employer contributions are computed only for the
informational *employer's total cost*.

**China income tax.** Tax is the annual reconciliation result for each *calendar* year. A job
year's income is split over the calendar years it touches (regular wages evenly by month, a
sign-on in the first month, the annual bonus in the last month). For calendar year `c`:
comprehensive income = this job's wages + sign-on - employee social insurance - housing fund -
deductible annuity (<= 4% of base), plus `tax.other_income[c]` (for example wages from a current
employer before the start date); personal deductions `D` = 60,000 + 12 x special additional
deductions + other annual deductions, claimed once per person and per year, so a part-year of
work gets the whole basic deduction. The tax charged to the job is the increase it causes,
`T(other + job - D) - T(other - D)`, which keeps offers comparable when other income is the
same for all of them. When the start month is not January, the last calendar year of the
horizon is completed with one more job year (used only for that year's tax), so the horizon's
end does not create an artificial part-year. The calendar-year tax is attributed back to job
years in proportion to their income in that year. Tax uses the annual progressive table. At
most one annual bonus per calendar year is taxed separately (bonus / 12 selects the monthly
rate; tax = bonus x rate - quick deduction) while that policy is in force (to 2027-12-31); the
engine takes the lower total, as the taxpayer may at annual reconciliation, and charges the
separate bonus tax to the job year that paid the bonus. Separate taxation has notches;
a bonus just above one triggers a warning with the amount lost. After the policy's expiry date the
bonus is combined unless the profile sets `assume_expiring_policies_extended: true`.

**Equity.** Vested fraction per year from the schedule with monthly vesting inside a year and a
cliff. Vest value = units x vested fraction x max(price - strike, 0), converted to the offer
currency. Tax: listed companies, separate annual-table taxation while in force (to 2027-12-31),
afterwards at the margin of comprehensive income; non-listed companies, 20% (the deferral regime,
taxed at transfer); or a flat rate. Valued equity = (vest value - tax) x realization factor, where
the realization factor (liquidity, dilution, failure, price drift) is a personal assumption with a range.

**Buckets.**

| Bucket | Content | Enters net value as |
|---|---|---|
| disposable cash | gross cash - income tax - employee contributions | 1:1 |
| restricted | housing fund (both sides), annuity (both sides), pension and medical personal accounts | x your valuation factor per kind |
| in-kind | meals, insurance, other untaxed benefits | x your in-kind factor |
| equity | as above | already risk-valued |
| costs | rent and living costs, net relocation | subtracted |

The housing-fund factor may be a range and may be set per offer
(`social_insurance.housing_fund_value`), because whether the fund can repay a given mortgage or
pay rent depends on the contributing city, the property location, the loan type and the
extraction rules. To avoid double counting, living costs keep the full rent or mortgage payment:
the fund enters once, as a valued restricted asset, and is never also deducted from costs.

`cash_savings = disposable + in-kind valued - living - one-off` and
`net_value = cash_savings + restricted valued + equity valued`. Present values discount year `t`
at `(1 + d)^-(t - 0.5)` (mid-year convention). Employer pension and medical contributions go to
pooled funds and are not counted as personal assets.

**Foreign-currency and contractor offers taxed in China.** A `cn` offer may be stated in any
currency; amounts are converted to CNY with the profile's exchange rates before China rules apply
(living costs may carry their own currency). Each rate is dated and sourced and may be a range.
Within one scenario every conversion uses the same rate. The direction is measured for each
offer and each scenario: the scenario (every other input at that scenario's end) is projected
with the rate at the low and at the high end of its range, and the end with the lower (for the
pessimistic scenario) or higher (optimistic) present value of net economic value is taken. This
is a one-input-at-a-time choice, not a joint optimisation over all ranged inputs. This uses the
after-tax exposure, including vesting, equity realization and the horizon: pay that is long a
currency before tax can be short after tax when costs in that currency are large. The Monte Carlo samples each rate once per draw and uses that draw for
every offer, because the exchange rate is the same for all of them. The report
lists the rates used with their dates and sources. `social_insurance.base: none` models an employer that
pays no contributions (a foreign company without a local entity, a contractor arrangement): no
social insurance or housing fund, no personal-account accrual, no statutory severance in the stress
test, and no city is required. With `income_type: service_fee` the pay is labour-service income,
which enters annual comprehensive income at 80% and has no separate annual-bonus taxation. Self-paid
flexible-employment social insurance belongs in living costs. Foreign tax credits are not modelled.

**Cities without a rule pack.** A China offer in a city with no built-in or user rule pack
is still evaluated: contributions are estimated with national standard rates on the full
contractual wage, with no city floor or ceiling and no severance cap, and the report flags the
estimate as "to verify". Correct it with `social_insurance.city_overrides` or a rules file.

**Working remotely from mainland China for a foreign employer.** Income from services
performed in China is China-source income regardless of where it is paid (Individual Income
Tax Law Implementation Regulations, article 3), so a mainland resident who works remotely for a
foreign company is taxed in China on that pay: model it as a `cn` offer, usually with
`social_insurance.base: none` and, for a contractor agreement, `income_type: service_fee`. The
person must declare and pay the tax (there is no local withholding agent), which is what the
`cross_border_tax_compliant` fact records. Self-paid flexible-employment pension and medical
insurance belong in living costs. Exchange-rate risk enters through the dated rate range
(section 3, foreign-currency offers). Foreign tax withheld abroad is not credited by the model:
if a foreign employer withholds tax, record the net amount and check the credit rules.

**Flat jurisdiction.** For other countries the offer supplies an effective income-tax rate, an
employee contribution rate and an employer retirement contribution rate; amounts are converted to
the base currency with the profile's exchange rates.

**Stress test.** The job ends after `tenure_months`: the variable bonus of the final year
follows `bonus_if_leaving` (default: a guaranteed bonus accrues pro rata, any other bonus is
forfeited; set forfeit, pro_rata or full from the bonus rules when known), guaranteed extra
months accrue pro rata, a sign-on inside its clawback window is
repaid, statutory severance is paid in China (N months: one per full year, a remainder of six
months or more counts as one, less as half; monthly wage = average of the final months, capped at
3x the local average wage with N capped at 12; the cap is approximated by the contribution
ceiling, which is set at 300% of an average wage - the city's, or in Guangdong the province's,
so the proxy is cruder there), then `gap_months` of living costs without income. The exemption
from income tax covers severance up to 3x the local *annual* average wage (36 average monthly
wages); within the tool's maximum stress tenure of 10 years N is at most 10, so statutory
severance (at most 10 x 3 average monthly wages) stays inside it and is treated as untaxed.

`stress.exit` says who ends the job. `involuntary` (the default) is the case above. `voluntary`
is a resignation: no severance. Equity vested by the exit is kept only in the share that the
offer's `equity.retained_on_exit` gives for that kind of exit, and it is taxed on that share.
The rest counts as lost, because repurchase terms for it are rarely known; value any repurchase
separately. The horizon projection assumes continued employment, so its vested equity is kept
in full: the end of the horizon is not treated as an exit.

## 4. Workload burden

Hours are not all equally costly. `workload.weekly_time` is actual hours + commute (two ways x
office days) + extra burden (on-call, travel). The default time criterion scores
`workload.burden`, which applies the profile's workload model:

    burden = weekly_time + (low_value_weight - 1) x low_value_hours
                         + (overload_multiplier - 1) x max(0, weekly_time - overload_threshold)

Low-value hours (inefficient overtime, face-time, avoidable meetings) are the part of the weekly
hours the offer file marks as such; productive R&D hours count once. The overload term is a
convex penalty: beyond the threshold, each hour of sustained overwork costs more. With neutral
parameters (1, none, 1) burden equals weekly time. `workload.effective_hours` reports the
productive part separately. Low-value and night hours are part of the weekly hours: in each scenario
and sample they are capped at the hours drawn for that scenario or sample.

Hours worked at night local time (22:00-07:00), typically meetings that overlap with a
distant time zone, are declared as `night_hours_per_week` (part of the weekly hours) and add
`(night_hour_weight - 1) x night_hours` to the burden.

Time-limited project sprints are kept apart from chronic overload, so a crunch is not penalised
twice. `weekly_hours` describes a normal week; an offer may add `sprint_weeks_per_year` at
`sprint_weekly_hours`. The burden is the week-weighted average of a normal-week burden (with
the chronic overload multiplier) and a sprint-week burden (with `sprint_overload_multiplier`,
1 by default, i.e. sprint hours count once and linearly). `workload.average_weekly_time` and
`workload.sprint_weekly_time` report the time side; annual hours use the average.

## 5. Metrics

Every projection produces `year<t>.<item>`, `total.<item>` and `pv.<item>` for each bucket, plus
`stress.<item>`, `workload.weekly_time` (hours + commute x office days + extra burden),
`workload.annual_hours`, `workload.effective_hourly` (year-1 disposable cash per job hour),
`equity.paper_value`, `equity.share_of_net_value`, `rating.<group>.<sub>`, `fact.<key>`,
`contract.noncompete_months` and `offer.city`. Each metric is a triple (pessimistic, base,
optimistic). Criteria and constraints can reference any of them ([inputs.md](inputs.md)).

**Certainty and the guaranteed floor.** Evidence (is it written?) and certainty (is it owed?)
are separate: a written target bonus "according to company rules" is verified evidence of a
target, not a guarantee. `months_per_year` holds only guaranteed months; a variable bonus
carries `performance_bonus_certainty` (guaranteed, target, discretionary, unknown) and its
conditions. Every scenario is also projected without non-guaranteed bonuses, giving the
`floor.*` metrics (year-1 disposable cash, present values); a constraint on a take-home
minimum can use the floor when only guaranteed pay should count. The floor is not
automatically a contractual floor: the report states its basis, "contractual (in writing)" when
every guaranteed component is verified, otherwise "provisional" with the share not in writing
(an oral quotation's floor is provisional however it is classified). Guaranteed extra months
can carry their own evidence tag (`extra_months_source`). `bonus_payment_delay_months`
places the annual bonus and extra months in the calendar year in which they are paid: a bonus
for 2027 paid in February 2028 is taxed in 2028, after separate annual-bonus taxation has
expired.

**Evidence quality.** Year-1 gross cash is split by the provenance tag of the input each amount
comes from (base salary and guaranteed months, allowances, guaranteed bonus, variable bonus,
sign-on). `evidence.year1_written_share` is the part backed by written terms (`verified`); a
discretionary bonus that is only "target" or verbal should be tagged `stated` with a range whose
low end is what the contract guarantees (often 0), so its uncertainty enters the band and its
weakness shows here.

**Decision readiness.** Missing information is never filled in silently, and an unset value
is not a zero (write `0` for a cost known to be zero). Each offer gets three lists:

- *missing*: rent or other living costs not entered (each separately), commute not entered for
  an office job, weight resting on unrated sub-criteria, a variable bonus of unknown certainty
  or, when it is not guaranteed, without stated payment conditions, a probation without a
  contract term, and every constraint that is "to verify" or "review";
- *provisional*: any entered quantity that is still a placeholder (source `assumption` or
  `unknown`) - pay, bonus, benefits, equity, hours of any kind, commute, living costs - and any
  placeholder rating whose sub-criterion carries at least 1% of the total weight (below that it
  is an advisory);
- *advisories*: caveats that do not block on their own, such as city contribution rules not
  fully verified, a bonus classed as guaranteed that is not in writing, or numeric inputs
  without a source tag (tagging is recommended, not required).

An offer is *decision-ready* only when nothing is missing or provisional; otherwise its result
is a preliminary comparison of what is known, not a recommendation.

## 6. Hard constraints

Constraints are conjunctive screens applied before compensatory scoring, because no amount of
pay should buy back a deal-breaker. For a range `[lo, hi]`: **pass** if the whole range satisfies
the bound, **fail** if none of it does, **uncertain** otherwise, **unknown** if the metric is
missing. Failing offers are excluded from the ranking (still shown); uncertain ones are flagged,
or excluded when the constraint is `strict`. A provisional or negotiable limit can be declared
with `on_fail: review`: a violation is then reported as "review" and the offer stays ranked,
because whether it is acceptable depends on terms the screen cannot see (a non-compete's length
matters together with its compensation, scope and enforceability).

A constraint with `when: <metric>` applies only to offers where that metric is set and
positive, and is reported as n/a elsewhere ("= 0: not applicable" when the metric is set to 0
or false, "not set: assumed not applicable" when it is absent; with `when_missing: verify` an
absent metric makes the constraint "to verify" instead, for conditions whose applicability must
be confirmed); this is how conditions that matter only for some
offers (for example the lawful basis and cross-border tax treatment of an overseas remote
contract) avoid flagging every other offer. The report shows uncertain and unknown results as
"to verify": insufficient information is never turned into a pass or a fail.

Red lines are constraints, never criteria, so a tolerant employment-risk coefficient cannot
offset them. `contract.statutory_violations` counts terms that breach Chinese labour law as
stated (probation pay below 80% of the agreed wage, probation longer than the statutory maximum
for the contract term, a non-compete over 24 months, a local wage employee without social
insurance); facts such as `wage_arrears`, `illegal_practices` and `written_contract` record what
the person has verified. An unverified red-line fact is reported as unknown, so it is flagged
for checking rather than silently passed.

## 7. Scoring

**Value functions.** A numeric criterion maps its metric to 0-100 between a *worst* and a *best*
anchor (linear, or concave with `shape > 0` for diminishing returns), clamped. Anchors come from
the profile (comparable across runs) or, if absent, from the range spanned by the offers (a local
scale; the report says so). If every offer has the same value, the criterion scores a neutral 50
and cannot change the ranking.

Fixed anchors make scores comparable across runs and immune to rank reversal (section 8), but a
clamped scale ignores differences beyond an anchor; the report lists every offer that reaches
beyond fixed anchors in any scenario. A linear criterion may set `extrapolate: true`: the scale
then continues past the anchors (scores below 0 or above 100), so the anchors fix the exchange
rate between criteria (for example money per weekly hour) without capping it. This is the
natural choice for money and hours once their anchors have been calibrated against a stated
trade-off.

**Ratings.** Rated criteria average their sub-criteria with sub-weights; a rating `r` in 1-5 maps
to `(r - 1) / 4 x 100`. Anchored rubrics (1 / 3 / 5) are in `data/criteria.yaml`. An unrated
sub-criterion is the range [1, 5] with base `missing.rating_base` (default 3), so missing
information widens the band instead of disappearing.

**Weights.** Swing weighting (von Winterfeldt and Edwards 1986; Edwards and Barron 1994): imagine
every criterion at its worst anchor, rank which swings to best matter most, give the top one 100
points and the others proportionally fewer. Weights are points / sum. Because weights are tied to
anchors, the questionnaire asks for the ranges first.

**Aggregation.** Additive value model (Keeney and Raiffa 1976): `V = sum_i w_i v_i`, computed for
each scenario, giving `[lo, mid, hi]`. Additivity assumes preferential independence; the criteria
are designed to be as separate as practical, and the rubrics forbid rating the same thing twice.

**Risk attitude.** Each criterion's point score is `mid - lambda (mid - lo)` (for negative
`lambda`, `mid + |lambda| (hi - mid)`), and the total point score is the weighted sum of the
criterion points. The default coefficient comes from a certainty equivalent: for a 50/50 gamble
between `L` and `H`, if you are indifferent to `CE` for sure,
`lambda = ((L + H)/2 - CE) / ((H - L)/2)`. `lambda = 0` is risk neutral, `1` scores at the
pessimistic end, negative values (risk seeking) lean toward the optimistic end.

People accept different risks in different domains: one may welcome the uncertainty of frontier
R&D yet refuse financial risk without adequate return. Each criterion therefore belongs to a risk
domain, and `risk_attitude.by_domain` sets a coefficient per domain:

| Domain | Default criteria | Uncertainty it governs |
|---|---|---|
| financial | financial | pay, bonus, raise and equity-realization ranges |
| technical | career | uncertain learning payoff, direction and scope of the work |
| employment | company, security | company stability, contract protection, layoffs |
| general | everything else | |

A criterion may name another domain with `risk_domain` (for example, organisation and
management uncertainty can be placed under employment). Exploration value is not a risk
attitude: a preference for frontier work is expressed through the rated sub-criterion
`career.frontier_exploration` and its weight. A negative coefficient makes wider ranges score
higher, which would reward opacity, so missing information is never rewarded: in a rated
criterion with a negative coefficient each sub-criterion is scored separately, and an unrated
one (source unknown) uses a coefficient of 0. Financial risk acceptance remains a
trade-off between upside and downside inside each band: a wide financial band is penalised in
proportion to its downside, so risk "without adequate return" (a band whose upside does not lift
the midpoint enough) loses points. This is a deliberately simple, explainable rule rather than a
fitted utility function.

## 8. Robustness (`robustness.py`)

- **Weight break-even.** For criterion `k` with weight `w0`, rescaling the other weights
  proportionally makes the leader-minus-challenger gap linear in `w`:
  `S(w) = w d_k + (1 - w) R`, with `d_k` the gap on criterion `k` and
  `R = (S(w0) - w0 d_k) / (1 - w0)`. The challenger strictly leads beyond `w* = R / (R - d_k)`
  when `S` changes sign in [0, 1]. The report gives the nearest such `w*` per criterion. The test
  suite verifies each reported value by re-running the evaluation at `w*` (tie) and just beyond
  it (challenger leads).
- **Cash break-even.** Bisection on extra disposable cash per year added to a challenger in every
  scenario until its point score ties the leader's (anchors held fixed). Unreachable when other
  criteria dominate or the financial value is capped.
- **Implied trade-off.** With linear value functions, the weights imply that one weekly hour is
  worth `(w_work / w_fin) x |fin_best - fin_worst| / |hours_worst - hours_best|` in units of the
  financial metric (converted to per year for present-value metrics). The profile's stated
  trade-off is compared with it; a ratio outside [0.5, 2] is flagged as inconsistent for you to
  resolve. Nothing is adjusted automatically; the report and `offer-compass profile` print the
  financial anchor span (or, alternatively, the workload span) that would reproduce the stated
  trade-off exactly, which is how fixed anchors are calibrated.
- **Money equivalent of each swing.** With a linear financial scale, `w_k / w_fin x
  |fin_best - fin_worst|` (per year for present-value or total metrics) is what the weights say
  a criterion's full swing is worth in money. It is printed by `offer-compass profile` and in the
  report as a plausibility check: if moving every career rating from 1 to 5 is "worth" more than
  you would ever pay for it, the swing points need another look.
- **Horizon sensitivity.** The whole evaluation is repeated for each horizon in
  `robustness.horizons` (local scales re-derived per horizon), giving each offer's rank and
  score by horizon and whether the leader is stable. Fixed anchors on present-value or total
  metrics are rescaled by the annuity factor (or the number of years), so the money-per-year
  exchange rate they encode does not drift with the horizon; without this, a longer horizon
  would silently give money more weight. Offers with steep raises or back-loaded
  vesting typically gain with longer horizons.
- **Decision frontier.** For the leader and the runner-up: the average rating shift on each
  rated criterion that would make them tie (gap divided by weight x 25, since one rating point
  is 25 value points). A shift is out of reach when it exceeds the largest one the 1-5 scale
  allows from the current base ratings: the runner-up raised to 5 and the leader lowered to 1
  on every sub-criterion, unrated counted as 3, sub-weighted. That bound depends on both
  offers, so it is not a fixed 4 points. Then come the extra normal weekly hours at the
  leader's job that would make them tie (bisection, every scenario shifted), and the gap when
  neither pays a variable bonus. Together with the cash break-even this says which unknowns can
  change the choice and by how much. The runner-up is the best offer from another employer:
  a package variant (`variant_of`) shares the leader's ratings and hours, so only money
  separates them, and the Monte Carlo line compares the two. The missing-information check
  likewise compares the leader only with other employers' offers.
- **Missing information.** An unrated sub-criterion is the range 1-5 around a neutral base,
  so an offer about which little is known can outscore one whose weaknesses are documented. For
  each eligible offer every unrated sub-criterion is set to 1 and then to 5, everything else
  unchanged, and the report says whether the leader would still be first with its own unknowns
  at worst and every other offer's at best. If not, the ranking depends on what is not known.
- **Alternative weight sets.** `robustness.weight_sets` names other sets of swing points (for
  example an earlier calibration kept as a comparison group); the evaluation is repeated with
  each, everything else unchanged, and the report shows every offer's rank and score per set.
- **Rank reversal.** A local scale is normalised by the range of the offers being compared, so
  the relative order of two offers can depend on a third one (the rank-reversal property of
  range normalisation discussed in the MCDA literature, e.g. Belton and Stewart 2002). When any
  scale is local, the evaluation is repeated with each offer removed in turn and every pair of
  remaining eligible offers whose order flips is reported. Fixed anchors make the score of each
  offer independent of the others, so no reversal can occur.
- **Monte Carlo.** Seeded. Three modes: inputs sampled independently from triangular
  distributions on their ranges; weights perturbed from a Dirichlet distribution with mean equal
  to your weights and concentration `kappa` (default 40); both. Reported: the share of samples in
  which each eligible offer ranks first. This is in the spirit of stochastic multicriteria
  acceptability analysis (Lahdelma, Hokkanen and Salminen 1998), simplified to first-rank shares.
  Samples use values without the pessimism adjustment, so an offer with more upside may win more
  samples than the point-score leader; that split means the decision turns on risk attitude.

  Assumptions and how to read the shares. Uncertainties that are common to all offers -
  exchange rates and your own valuation factors (housing fund, pension and medical accounts,
  equity realization) - are drawn once per sample and shared by every offer, and the main and
  stress projections of an offer use the same draw. Each offer's own inputs are sampled
  independently, each from a triangular distribution on its stated range. An exact tie in a
  sample is split equally between the tied offers, so the result does not depend on the order
  of the offers. Two packages from one employer are not independent: an offer marked
  `variant_of` another shares each draw of every input entered identically in both (hours,
  living costs, ratings) and of every sub-criterion neither has rated, and the report gives the
  share of samples in which the variant is ahead of its original. Within an offer, some inputs are correlated in reality (a company's
  bonus pool, equity value and raise move together). Independence lets errors partly cancel, so
  the "inputs" share understates how often a risky offer loses; the pessimistic and optimistic
  scenarios are the opposite, fully correlated case, and the truth lies between the two. The
  ranges are your stated ranges, not calibrated probability intervals, so a share of 90% means
  "the ranking holds under 90% of combinations of the ranges you gave", not a 90% probability.
  Weight perturbation measures how much the ranking depends on the exact weights; a leader that
  wins with inputs but not with weights is a preference question, not a data question. With
  2,000 samples, the sampling error of a share is at most about 1.1 percentage points (one
  standard error), so differences of a few points between offers are noise.

## 9. Correlated criteria, double counting and career dynamics

The additive model is valid only if each consequence is scored once. The design rules are:

- **Money is counted once, in the financial criterion.** Pay level must not be rated again under
  career or company; company health excludes equity upside (already valued); the housing fund
  is valued once and housing costs stay in living costs.
- **Hours are counted once, in workload.** Flexibility (lifestyle) rates *when and where* you
  work, not how much.
- **Contract terms that are red lines are constraints, not ratings.** A non-compete is screened
  by length (constraint, possibly `on_fail: review`) and rated for its practical restrictiveness
  under `security.exit_freedom`; its compensation is not added to money, because whether it is
  paid depends on a future exit.
- **Correlated evidence.** Several ratings often rest on the same evidence (one interview day
  informs management, culture and execution). Rate each sub-criterion against its own rubric and
  leave a sub-criterion unrated rather than copying a neighbour's score; the data-quality section
  shows how much weight rests on unrated items.

Career dynamics are represented without a speculative career model: future salary growth is the
offer's `annual_raise` range; the risk of an early exit is the stress test (tenure, statutory
severance, sign-on clawback, a job-search gap of `gap_months` without income); career
optionality and employability are rated (`career.employability`, `career.learning`); and the
horizon table shows whether the ranking depends on how long you stay. A model of next-job salary
or promotion probability would rest on inputs nobody can verify, so it is deliberately absent.

## 10. Rules (`rules.py`, `data/rules/`)

Rule versions carry `effective_from`, `effective_to`, `status` and sources. The engine uses the
version in force on 1 July of each projection year; if none is, it reuses the latest earlier
version and says so. Policies with an expiry date (separate bonus and listed-equity taxation) are
applied only while in force unless the profile assumes extension. See [rules.md](rules.md).

## 11. Limitations

- Tax is the annual reconciliation result per calendar year, built from monthly cash flows;
  cumulative monthly withholding (monthly take-home varies through the year) is not modelled.
  The annual bonus and extra months are paid `bonus_payment_delay_months` after the job year
  (default 0: the last month); the true payment date decides the tax year and should be
  entered when known. Equity tax is still computed per job year, not per calendar year.
- Disposable cash is attributed to the job year whose work earned it (accrual), even when a
  bonus is paid after the year ends; cash received in a given calendar year is not reported
  separately.
- Income from other sources must be entered per calendar year (`tax.other_income`); after a
  stress-test exit, no other income is assumed for the rest of that year unless entered.
- Contribution bases follow the contractual wage; real bases are often the previous year's
  average wage. Use `social_insurance.base` to state what the employer actually declares.
- One city rule version applies to a whole job year (the version in force on 1 July of the
  calendar year in which the job year starts). Contribution years usually run July to June and
  some bases (Shenzhen medical, Jiangsu) follow the calendar year, so a job year that straddles
  a change uses one set of bases for all its months.
- Scenario ends are representative extremes. They are exact over the variable-bonus range
  (separate-taxation thresholds searched at fen precision) but are not proven global bounds:
  joint interior points (a guaranteed extra month crossing a threshold as the salary varies)
  are not searched.
- Monte Carlo first-rank shares describe stability under the stated ranges with independent
  offer-specific inputs and shared common inputs (exchange rates, personal valuation factors);
  within-offer correlation (bonus pool, raise and equity moving together) is not modelled.
- The floor without non-guaranteed bonuses is labelled contractual only when every guaranteed
  component is verified in writing; it says nothing about enforceability beyond that.
- The basic pension benefit formula (which rewards years and base) is not modelled; only the
  personal-account part counts, at your factor.
- Shanghai's voluntary supplementary housing fund, local supplementary medical schemes, and
  Shenzhen's tier-2 medical option are not modelled (override rates per offer if needed).
- Equity: no refresh grants, no price path, no liquidation preferences; the realization factor
  carries all of that as a stated assumption. Option exercise cost is reflected only through the
  strike in the spread.
- Severance cap uses the contribution ceiling as a proxy for 3x the local average wage, and the
  severance wage is the average of the final job year rather than of the last 12 calendar months.
- City parameters are `partial` (see each version's note); national tax rules are sourced.
- The additive model assumes preferential independence between criteria.
- Foreign tax paid abroad (and its credit against China tax) is not modelled for `cn` offers.
- A criterion such as an overseas-remote preference should express only the preference itself;
  pay, hours and location are already scored elsewhere.

## References

- Keeney, R. L. and Raiffa, H. (1976). *Decisions with Multiple Objectives: Preferences and Value Tradeoffs*. Wiley.
- von Winterfeldt, D. and Edwards, W. (1986). *Decision Analysis and Behavioral Research*. Cambridge University Press.
- Edwards, W. and Barron, F. H. (1994). SMARTS and SMARTER: Improved simple methods for multiattribute utility measurement. *Organizational Behavior and Human Decision Processes*, 60(3), 306-325.
- Lahdelma, R., Hokkanen, J. and Salminen, P. (1998). SMAA - Stochastic multiobjective acceptability analysis. *European Journal of Operational Research*, 106(1), 137-143.
- Belton, V. and Stewart, T. J. (2002). *Multiple Criteria Decision Analysis: An Integrated Approach*. Kluwer.
