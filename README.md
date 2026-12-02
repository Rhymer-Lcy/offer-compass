# offer-compass

Privacy-first, explainable, risk-adjusted job offer evaluation. China first (individual income tax,
social insurance, housing fund, labour-law checks), with a simple flat-rate mode for other
jurisdictions.

Comparing offers by headline salary misses most of what matters: how much actually reaches you
after tax and contributions, what the housing fund and equity are worth *to you*, what happens if
the job ends after a year, how many hours you trade for it, and how the career, company and
working conditions fit your priorities. offer-compass makes each of those explicit, scores them
with your own weights, and tells you how fragile the resulting ranking is.

Everything runs locally. Real offers, preferences and reports stay in a git-ignored workspace;
the repository holds only code, rule data, templates and synthetic examples.

## What it does

- **Cash-flow model per offer and year**: salary with probation pay, guaranteed extra months,
  variable and fixed bonuses, sign-on with clawback, raises, allowances; China IIT on the annual
  table with the better of separate or combined annual-bonus taxation (and a warning when a bonus
  sits just above a separate-taxation notch); social insurance and housing fund with city bases,
  caps and rates, settled per calendar year (mid-year start, other income in the start year,
  full-year deductions); enterprise annuity; equity (RSU, options, restricted stock) with vesting, cliff,
  currency, tax treatment and a realization factor; in-kind benefits; living and relocation costs.
- **Separate buckets, no blind sums**: gross cash, disposable cash, restricted assets (housing
  fund, annuity, personal accounts), in-kind value, equity, costs. Restricted and in-kind amounts
  and equity enter the economic value only through your personal valuation factors, so paper
  equity is never treated as cash.
- **Uncertainty with provenance**: any number may be a range and carries a source tag (verified,
  stated, estimate, assumption, unknown). Every metric is computed in pessimistic, base and
  optimistic scenarios. Missing ratings are an explicit 1-5 range, never a silent default.
  Evidence (written or not) and certainty (guaranteed, target, discretionary) are separate, and
  every offer has a guaranteed floor next to its target package.
- **Multi-criteria scoring**: a numeric financial criterion (present value of net economic value
  by default), a numeric time-burden criterion, and rated criteria for career, company health,
  organisation, employment security and lifestyle, each with anchored 1/3/5 rubrics. Weights come
  from swing points, so they are tied to explicit ranges. Contributions are exact (additive model).
- **Hard constraints first**: non-compensatory screens (minimum take-home, maximum hours,
  acceptable cities, non-compete length, any fact you record) that pass, fail or are "uncertain"
  against the whole range; a provisional or negotiable limit can flag an offer for review
  instead of excluding it.
- **Personal risk and time models**: separate pessimism for financial, technical-exploration and
  employment risk, with a guard that never rewards missing information; a workload burden that
  weighs low-value overtime more than productive hours, penalises chronic overload more than
  proportionally, and counts time-limited project sprints only once.
- **Red lines**: statutory contract violations are detected automatically, and wage arrears,
  illegal practices or a missing written contract exclude an offer however good it scores.
- **Remote and contractor offers**: foreign-currency pay taxed as a China resident (service fees
  counted at 80%), no employer contributions, night hours from time-zone overlap, an optional
  explicit preference criterion, and conditional red lines (`when`) such as a lawful basis for
  long-term remote work from mainland China.
- **Nothing excluded for lack of data**: a city without a rule pack is estimated with national
  rates and flagged; missing or uncertain information makes a constraint "to verify", never a
  pass or a fail. Each offer is marked decision-ready or preliminary, with what is missing.
- **Robustness**: horizon sensitivity (rank by evaluation horizon), weight break-evens (the weight at which the leader changes), cash break-evens
  (extra pay per year a challenger needs to tie), a stress test (job ends at month N, statutory
  severance, job-search gap), seeded Monte Carlo rank stability under input ranges and weight
  perturbation, a leave-one-out rank-reversal check for local scales, a consistency check between
  your weights and a directly stated trade-off (with the anchor span that would match it), and
  the money equivalent per year of each criterion's weight.
- **Evidence and exchange rates**: the share of year-1 cash backed by written terms; dated,
  sourced exchange rates whose ranges are scenario parameters.
- **Rules as data**: tax tables, policy expiry dates, city parameters and labour-law limits are
  versioned YAML with sources. Reports say which version was used for each year, warn when a
  policy expires inside the horizon, and print what is unconfirmed about each city.

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/Rhymer-Lcy/offer-compass.git
cd offer-compass
pip install -e .            # inside the environment of your choice (conda, etc.)
```

## Use

```bash
offer-compass init                      # creates private/ (git-ignored) from templates
offer-compass questionnaire --lang zh   # or --lang en: the preference questionnaire
# edit private/profile.yaml and add one YAML file per offer under private/offers/
offer-compass validate private/profile.yaml private/offers/*.yaml
offer-compass profile                   # derived weights, risk coefficient, implied trade-offs
offer-compass evaluate                  # writes private/reports/report.md and report.json
offer-compass rules                     # rule versions in use and their sources
```

`OFFER_COMPASS_HOME` moves the workspace elsewhere. Change preferences or offers and rerun;
no code changes are ever needed. To try it without personal data:

```bash
offer-compass evaluate --profile examples/profile.yaml --offers examples/offers --out /tmp/oc
```

The committed [example report](examples/report/report.md) is regenerated and compared byte for
byte in the test suite.

## Method in one paragraph

Each offer is projected year by year in three coherent scenarios. Hard constraints screen first.
Each criterion maps to 0-100 (value functions between worst and best anchors for numeric
criteria; rubric ratings for the rest), weights are normalised swing points, and the total is
additive. The point score moves from the base case toward the pessimistic end by a coefficient
derived from a certainty-equivalent question. Sensitivity and Monte Carlo analyses then show
what would have to change for the ranking to change. Details, formulas and limitations:
[docs/methodology.md](docs/methodology.md).

## Documentation

- [docs/methodology.md](docs/methodology.md): model, formulas, design choices and limitations
- [docs/inputs.md](docs/inputs.md): profile and offer fields, metrics usable in criteria and constraints
- [docs/rules.md](docs/rules.md): rule packs, their sources and status, adding a city
- [docs/privacy.md](docs/privacy.md): what stays private and how that is enforced
- [docs/backlog.md](docs/backlog.md): deferred improvements, by priority
- Questionnaire: [Chinese](src/offer_compass/data/questionnaire.zh.md), [English](src/offer_compass/data/questionnaire.en.md)

## Status and limitations

Version 0.9.0 (alpha). City social-insurance parameters for Beijing, Shanghai, Shenzhen, Guangzhou
and Hangzhou are marked `partial`: several values (notably 2026 unemployment-insurance rates) could
not be confirmed from official pages, and each report says which. Check a payslip before relying
on contribution figures, and override per offer (`social_insurance.city_overrides`) or add your
own rules file (`--rules DIR`) when you know better. See the limitations section of the
methodology for the model's simplifications.

This is decision support, not financial, tax or legal advice.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
python scripts/privacy_check.py --history    # also runs as a pre-push hook:
git config core.hooksPath .githooks
```

Commits follow Conventional Commits. Contributions of rule data must cite official sources.

## Licence

MIT. See [LICENSE](LICENSE).
