# Preference calibration questionnaire

Purpose: turn your priorities, trade-offs and risk attitude into the parameters of `profile.yaml`.
Each question names the field it fills (after the arrow). Answers stay in your private workspace
(default `private/`) and never enter the Git repository. Edit them at any time and rerun
`offer-compass evaluate`; no code changes are needed.

Ground rules:

- Answer what you actually believe; do not work backwards from the offer you hope wins.
- A range is a fine answer when you are unsure ("200k-300k").
- Rounds 2 and 3 cross-check each other. When the tool finds a contradiction it tells you; you
  decide which answer to change. Nothing is silently "corrected".

## Round 1: context and deal-breakers

1. How many years do you expect to stay in the next job (1-10)? -> `horizon_years`
2. In which year and month do you expect to start, and how much other wage income (net of
   employee contributions) will you have in that calendar year, for example from your current
   employer? -> `start_year`, `start_month`, `tax.other_income`
3. Which cities are acceptable? Offers elsewhere are excluded. -> `constraints: offer.city in [...]`
4. Minimum first-year take-home cash (excluding housing fund and equity)? -> `constraints: year1.disposable_cash min`
5. Maximum total weekly time (actual hours + commute + on-call/travel equivalent)? -> `constraints: workload.weekly_time max`
6. Longest acceptable non-compete, in months? -> `constraints: contract.noncompete_months max`
7. Any other deal-breakers (agency/outsourced employment, long postings abroad, probation pay
   below 80%)? List each with the fact it refers to. -> `facts` + `constraints`
   A constraint that only concerns some offers takes `when` (for example, only overseas fully
   remote offers need lawful long-term remote work from mainland China, `fact.remote_legal_basis`,
   and lawfully declared cross-border income, `fact.cross_border_tax_compliant`); for the other
   offers it shows "n/a". Hard constraints are parameters for the current search and can be
   changed; insufficient information is reported as "to verify", never as a pass or a fail. A
   city without a built-in rule pack is estimated with national rates and flagged, not excluded.
   Red lines are separate from the employment-risk score: wage or bonus arrears
   (`fact.wage_arrears`), illegal employment practices (`fact.illegal_practices`), no written
   contract (`fact.written_contract`) and statutory violations in the stated terms
   (`contract.statutory_violations`, detected automatically: probation pay below 80%, probation
   over the legal maximum, non-compete over 2 years, a local employee without social insurance)
   are constraints; no tolerance for employment risk offsets them. Unverified facts are flagged.

## Round 2: swing weights (the most important question)

8. Imagine an offer at the worst end of every item below. You may raise exactly **one** item from
   worst to best. Which do you raise first? Give it 100 points. Then score every other item 0-100:
   how much is raising that item from worst to best worth, relative to the 100-point item?

   | Item | Worst end -> best end (rewrite with your real range) |
   |---|---|
   | Economic value | PV of net economic value over the horizon, e.g. 600k -> 1.2M |
   | Time burden | Total weekly time, e.g. 70 h -> 40 h |
   | Career development | every sub-item rated 1 -> every sub-item rated 5 |
   | Company health | same (equity upside excluded: it is in economic value) |
   | Organisation and management | same |
   | Employment security and terms | same |
   | Location and lifestyle | same |

   -> `criteria.<item>.swing`, and the worst/best ends into `worst`/`best`

   Weights only mean something relative to a range: a 10k difference in pay and a 500k difference
   do not deserve the same weight. Write the range first, then score.

   8b. (Optional) Should an overseas fully remote job get an extra preference? If so, score 0-100
   (relative to the 100-point item) what moving from "not overseas remote" to "overseas remote"
   is worth in itself. Pay, hours and location are already counted elsewhere; do not count them
   again here. -> `criteria.remote.swing`

9. (Optional) Inside each rated category, split 10 points among its sub-items. Skipped = equal.
   -> `criteria.<category>.sub`

## Round 3: risk and trade-offs

10. Choose: A is a 50% chance of 400k a year and a 50% chance of 200k; B is X for sure. At what X
    are A and B equally good? (Scale the amounts to your level.) -> `risk_attitude.certainty_equivalent`

    10b. Risk attitude can differ by domain (0 = score at the base case, 1 = at the worst end,
    negative = favour upside): financial risk (pay, bonus, equity realization) -> `by_domain.financial`;
    technical exploration risk (frontier R&D direction, learning payoff) -> `by_domain.technical`;
    employment risk (company stability, contract protection, layoffs) -> `by_domain.employment`.
    Domains left out use the coefficient from question 10. The coefficients handle uncertainty
    in estimated ranges only. Express a preference for frontier work through the "exploration
    value" rating and its weight: a negative coefficient makes wider ranges score higher, so the
    tool never scores an unrated (unknown) sub-criterion at its optimistic end. Management
    uncertainty can be moved to the employment domain with `risk_domain: employment`.
11. To work 5 fewer hours per week, how much annual take-home pay would you give up at most?
    (Used to check the weights from question 8.) -> `checks.hours_tradeoff_annual` (the amount / 5)

    11b. Not all hours weigh the same. How many productive R&D hours is one hour of low-value
    overtime (pointless meetings, face-time) as bad as? (e.g. 1.5) -> `workload_model.low_value_weight`.
    Above how many weekly hours does each extra hour hurt clearly more, and by what factor?
    (e.g. 55 h, 2x) -> `workload_model.overload_threshold` / `overload_multiplier`.
    Night work from time-zone overlap (22:00-07:00 local time): how many daytime hours is one
    night hour as bad as? -> `workload_model.night_hour_weight` (offers: `night_hours_per_week`).
    Keep sprints apart from chronic overload: `weekly_hours` is a normal week; sprint weeks and
    their hours are separate offer fields and count linearly by default
    (`sprint_overload_multiplier: 1`), so a crunch is not penalised twice.
12. What share of the paper value of **private-company** options/shares do you expect to turn into
    cash? Give pessimistic / neutral / optimistic (e.g. 0 / 20% / 60%). And listed-company RSUs?
    -> `valuation.equity_realization_private` / `equity_realization_listed` (scenario
    parameters, not forecasts or caps; adjust per company with the offer's `equity.realization_factor`)
13. Do you plan to buy a home or pay rent from the housing fund in the next 3-5 years? What is one
    unit of housing fund worth to you in cash (0-1)? Pension and medical personal accounts?
    -> `valuation.housing_fund` / `pension_account` / `medical_account`. The housing fund value
    may be a range (e.g. 0.9, or 1.0 once full mortgage-repayment use is confirmed); because its
    usability depends on the contributing city, the property location, the loan type and the
    extraction rules and limits, an offer can set its own `social_insurance.housing_fund_value`.
    Keep rent or the full mortgage payment in living costs: the fund is counted once, through its
    value, so do not also subtract what it pays from living costs.
14. What is one unit of in-kind benefit (free meals, supplementary insurance) worth in cash (0-1)?
    -> `valuation.in_kind`
15. How much money in one year is as good as 10,000 now? (10,300 -> discount rate 3%) -> `discount_rate`

## Round 4: personal tax information (affects tax only)

16. Total monthly special additional deductions you are confirmed to be eligible for? China
    amounts since 2023 (Guofa [2023] No. 13): children's education and infant care 2,000 per
    child; elderly support 3,000 (shared by siblings, at most 1,500 each); first-home mortgage
    interest 1,000 (at most 240 months), or rent 800-1,500 by city, not both; degree continuing
    education 400. -> `tax.special_deductions_monthly` (serious-illness costs and a one-off
    certificate deduction of 3,600 go into question 17)
17. Other annual deductions, such as private pension contributions (capped at 12,000 a year)?
    -> `tax.other_deductions_annual`

## Afterwards

Run `offer-compass profile` to see the normalised weights, the risk coefficient, and the hourly
value your weights imply next to your answer to question 11. If they differ by more than a factor
of two they are flagged as inconsistent: revisit question 8 or question 11 and change whichever
you agree with less.
