# Changelog

All notable changes are recorded here. The project follows semantic versioning.

## 0.9.0 - 2026-12-01

Remediation of a third independent review (F17-F21) and decision-oriented reporting.

- Publication policy in the privacy check: tracked files must be regular UTF-8 text; symbolic
  links, submodules, Git LFS pointers, binaries, UTF-16/32 and other encodings, archives and
  compressed documents are refused; offer-shaped JSON is found in any text file (F17).
- Readiness flags every placeholder input and every placeholder rating carrying at least 1% of
  the weight; untagged inputs are an advisory (F18).
- Conditional constraints distinguish an activation fact set to false ("not applicable") from
  an absent one ("assumed not applicable", or "to verify" with `when_missing: verify`) (F19).
- Exchange-rate direction measured per scenario (F20).
- Low-value and night hours are capped at the weekly hours of the same draw (F21).
- Monte Carlo reports first shares on the financial criterion alone beside the weighted ones.
- Decision frontier: rating shifts, extra weekly hours and the no-bonus case that would make the
  leader and the runner-up tie.
- Prioritised maintenance backlog (`docs/backlog.md`).

## 0.8.0 - 2026-12-01

Remediation of a second independent review (findings F11-F16), each reproduced first.

- Monte Carlo pickers keep every sampled quantity alive, so a temporary quantity (an unrated
  sub-criterion) can no longer inherit another's draw through a reused object id (F11).
- Privacy check: denylisted terms in file and directory names (index and history), paths
  withheld from diagnostics when they contain a term, YAML and JSON parsed for offer- or
  profile-shaped data anywhere in the document, archives and compressed documents refused (F12).
- Bonus-threshold search probes one fen above each threshold; the documentation states what
  the scenario ends do and do not bound (F13).
- Readiness lists missing information, provisional (placeholder) inputs and advisories
  separately; each living-cost field, bonus conditions and the contract term count (F14).
- Exchange-rate direction measured from the after-tax present value of net value (F15).
- `bonus_if_leaving` (forfeit, pro rata, full; guaranteed bonuses accrue pro rata by default),
  `extra_months_source`, and the floor's basis (contractual in writing or provisional) (F16).
- Negative money and impossible weekly hours are rejected.
- Missing-information check: each offer's unrated sub-criteria at worst and at best; reports
  whether the leader's position depends on what is not known.

## 0.7.0 - 2026-12-01

Remediation of an independent review (findings F01-F10), each reproduced before fixing.

- Privacy check reads what git would publish: staged blobs as well as the working copy, every
  path and blob in every reachable commit (deleted private paths and non-synthetic offers
  included), committer names, annotated tag messages and ref names (F01, F02).
- China tax is built from monthly cash flows, so probation months and bonuses fall in the
  calendar year in which they are paid (F03).
- Option strike prices are converted with the equity currency (F05).
- Exchange-rate direction follows the net currency exposure (F07).
- Monte Carlo shares draws of common uncertainties across offers and splits exact ties (F08).
- A probation longer than any statutory maximum is a violation even without a contract term (F09).
- Bonus certainty (guaranteed, target, discretionary, unknown), payment conditions, payment
  month and guaranteed-floor metrics; written is no longer treated as guaranteed (F06).
- Scenario ends search separate-taxation thresholds inside a bonus range, so the pessimistic
  and optimistic scenarios bound the outcome over that range (F04).
- Decision readiness per offer; unset living costs are "not entered", not zero (F10).

## 0.6.1 - 2026-12-01

- Nanjing contribution rules (2026-07 to 2027-06); Shenzhen rules re-checked against official
  pages, with the remaining unconfirmed values listed in the version note.
- An unstated non-compete is unknown ("to verify"), no longer silently "none".
- Warning when a probation period is given without a contract term.
- `robustness.weight_sets`: compare alternative swing points, e.g. an earlier calibration.
- Lifestyle rubrics exclude remote work, commute and living costs that other criteria count.

## 0.6.0 - 2026-12-01

- China income tax settled per calendar year: `start_month`, `tax.other_income`, full-year
  personal deductions, bonus taxed in the year it is paid, tax attributed back to job years.
- Exchange rates carry `as_of` and `source` and may be ranges (scenario parameters);
  `validate` warns about undated, unsourced or stale rates.
- `on_fail: review` constraints flag provisional limits instead of excluding offers.
- Linear criteria may `extrapolate` beyond their anchors; offers clamped by fixed anchors are
  reported.
- Anchor calibration against the stated hours trade-off; fixed present-value anchors keep their
  per-year meaning in the horizon table; money equivalent of each swing.
- Leave-one-out rank-reversal check when any scale is local.
- Year-1 gross cash by evidence source (`evidence.year1_written_share`).
- Rubric evidence signals (compensation transparency, resource commitment, non-compete terms),
  2023 special-deduction amounts in the questionnaire, documentation of cross-border taxation,
  Monte Carlo assumptions, double counting and career dynamics.

## 0.5.0 - 2026-12-01

- Housing-fund value may be a range and may be overridden per offer
  (`social_insurance.housing_fund_value`); guidance against double counting fund-paid housing.
- Commit-message convention enforced by a `commit-msg` hook.

## 0.4.0 - 2026-12-01

- Cities without a rule pack are estimated with national standard rates and flagged "to verify"
  instead of stopping the evaluation.
- Conditional constraints (`when`), reported as n/a where they do not apply; uncertain and
  unknown constraint results are shown as "to verify".
- Night hours from time-zone overlap (`night_hours_per_week`, `night_hour_weight`).

## 0.3.0 - 2026-12-01

- Project sprints separated from chronic overload: sprint weeks count linearly by default, so a
  crunch is not penalised twice; average and sprint weekly-time metrics.
- `contract.statutory_violations` metric (probation pay and length, non-compete length, local
  employee without social insurance) and red-line fact conventions for hard constraints.
- Missing information is never rewarded: under a negative (upside-seeking) coefficient, unrated
  sub-criteria are scored at a coefficient of 0.
- New career sub-criterion `frontier_exploration` (exploration value).

## 0.2.0 - 2026-12-01

- Risk attitude by domain (financial, technical, employment, general); each criterion's point
  score uses its domain's pessimism coefficient.
- Workload burden metric (default time criterion): low-value hours weighted, convex overload
  penalty above a threshold; effective-hours metric.
- Horizon sensitivity table (ranks and scores for extra horizons).
- China offers in foreign currency, `social_insurance.base: none`, service-fee income counted at
  80%, living costs in their own currency; criterion defaults for offers lacking a metric and
  custom criterion labels.
- JSON report floats rounded to 6 decimals so output is identical across Python versions.

## 0.1.0 - 2026-12-01

First public release.

- Cash-flow projection with China income tax (annual table, separate or combined annual-bonus
  taxation with notch warnings), social insurance and housing fund by city, enterprise annuity,
  equity with vesting and tax treatments, in-kind benefits, living costs, and a flat-rate mode.
- Provenance-tagged ranges for every input; pessimistic, base and optimistic scenarios.
- Swing-weighted additive scoring with numeric and rubric-rated criteria, hard constraints,
  pessimism coefficient from a certainty equivalent.
- Robustness: weight and cash break-evens, stress test with statutory severance, seeded Monte
  Carlo rank stability, implied trade-off consistency check.
- Rule packs: China IIT and labour parameters (sourced); Beijing, Shanghai, Shenzhen, Guangzhou
  and Hangzhou social insurance (status `partial`).
- CLI (`init`, `questionnaire`, `validate`, `profile`, `evaluate`, `rules`), bilingual
  questionnaire, Markdown and JSON reports, privacy guard with git hooks.
