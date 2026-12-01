# Rule packs

Jurisdiction rules live in `src/offer_compass/data/rules/<jurisdiction>/` as YAML:

| File | Kind | Content |
|---|---|---|
| `cn/iit.yaml` | `iit` | annual comprehensive-income table, basic deduction, deduction caps, time-limited policies (separate annual-bonus taxation, listed equity separate taxation, non-listed equity deferral) |
| `cn/labour.yaml` | `labour` | annual working days, probation limits and pay floor, non-compete limit and default compensation, severance cap |
| `cn/cities.yaml` | `cities` | per city and version: social-insurance base bounds (and medical bounds where different), employee and employer rates, housing-fund bounds and rate range |

Run `offer-compass rules` to list versions, periods, status and origin.

## Versions and status

Each version has `effective_from` and `effective_to` (null = open-ended). For each projection year
the engine uses the version in force on 1 July; if none is, it reuses the latest earlier version
and the report says so. Policies with an expiry date apply only while in force unless the profile
sets `tax.assume_expiring_policies_extended: true`.

`status` is `verified` only when every value was read from an official page. All five shipped
cities are currently `partial`; their `note` lists the unconfirmed values and is printed in every
report that uses them. As of retrieval (2026-12-01):

| City | Period | Main gaps |
|---|---|---|
| Beijing | 2026-07 to 2027-06 | unemployment split; employer medical from a news report; housing fund from a search summary |
| Shanghai | 2026-07 to 2027-06 | 2026 unemployment rate; employee-rate page seen as a search summary |
| Shenzhen | 2026-07 to 2027-06 (medical base: calendar 2026) | unemployment; local employer pension supplement; housing fund bounds non-official |
| Guangzhou | 2026-07 to 2027-06 | medical base and unemployment from news; housing fund from search summaries |
| Hangzhou | calendar 2026 | unemployment; medical base inferred; housing fund from the provincial-agency centre |

The most important open item is national: the 1% phased unemployment-insurance rate was confirmed
only to 2025-12-31, and no 2026 extension was found. The employee share is 0.2%-0.5% of the base,
so the effect on take-home pay is small.

## Cities without a rule pack

An offer in any other city is not excluded. It is evaluated with the `_national_fallback`
version (national standard rates on the full contractual wage, no floors, ceilings or severance
cap) and its report carries a "to verify" note. Add the city (below) to remove the estimate.

## Adding or correcting a city

Either override fields for one offer:

```yaml
social_insurance:
  city_overrides: {si_base_max: 36000, hf_rate_max: 0.12}
```

or write a rules file and pass its directory with `--rules DIR` (files there extend or replace
built-in cities by key):

```yaml
jurisdiction: cn
kind: cities
cities:
  mycity:
    - effective_from: 2026-07-01
      effective_to: 2027-06-30
      si_base_min: ...
      si_base_max: ...
      employee_rates: {pension: 0.08, medical: 0.02, unemployment: 0.003}
      employer_rates: {pension: 0.16, medical: 0.08, unemployment: 0.007, injury: 0.002}
      hf_base_min: ...
      hf_base_max: ...
      hf_rate_min: 0.05
      hf_rate_max: 0.12
      hf_rate_default: 0.05
      status: unverified
      note: "Values from my payslip, not from an official notice."
      sources: ["payslip 2026-08"]
```

Contributions to the built-in packs must cite official sources (government, tax bureau, social
security, medical security or housing-fund centre pages) and say which values were read from an
opened page.
