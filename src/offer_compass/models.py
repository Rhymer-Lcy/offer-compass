"""Input schemas: an offer and a personal preference profile.

All models forbid unknown keys, so a typo in a YAML file is an error rather than a silently
ignored field. Money is in the offer's currency unless a field says otherwise.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .quantity import Q, Source

SCHEMA_VERSION = 1
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

# Built-in numeric criteria: key -> (default metric, higher is better).
NUMERIC_DEFAULTS = {
    "financial": ("pv.net_value", True),
    "workload": ("workload.burden", False),
}
# Which risk attitude governs the uncertainty of each built-in criterion.
DEFAULT_DOMAINS = {
    "financial": "financial",
    "career": "technical",
    "company": "employment",
    "security": "employment",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NonNegative(Strict):
    """Every quantity in these sections is money, months, hours or minutes: never negative
    (except the fields named in `MAY_BE_NEGATIVE`, e.g. a pay cut)."""

    MAY_BE_NEGATIVE: ClassVar[frozenset[str]] = frozenset({"annual_raise"})

    @model_validator(mode="after")
    def _non_negative(self) -> NonNegative:
        for name in type(self).model_fields:
            q = getattr(self, name)
            if isinstance(q, Q) and q.low < 0 and name not in self.MAY_BE_NEGATIVE:
                raise ValueError(f"{name} cannot be negative (got {q.low:g})")
        return self


# --------------------------------------------------------------------------- offer


class Compensation(NonNegative):
    monthly_base: Q = Field(description="Contractual monthly base salary before tax.")
    months_per_year: float = Field(
        12, ge=12, le=24,
        description="12 + extra months the contract GUARANTEES. Extra months described as "
        "performance or project bonuses, or paid 'according to company rules', belong in "
        "performance_bonus_months instead, with their certainty.",
    )
    performance_bonus_months: Q | None = Field(
        None, description="Variable annual bonus expressed in months of base salary. Its source "
        "tag records the evidence (verified = in writing); its certainty is a separate field."
    )
    performance_bonus_amount: Q | None = Field(
        None, description="Variable annual bonus as an amount (alternative to months)."
    )
    performance_bonus_certainty: Literal["guaranteed", "target", "discretionary", "unknown"] = Field(
        "unknown",
        description="guaranteed = owed under the contract; target = a stated amount whose "
        "payment depends on performance, project results or company rules; discretionary = "
        "decided by the employer; unknown = not established. Written is not the same as "
        "guaranteed: a written target is 'target'. Only 'guaranteed' counts in the floor.",
    )
    performance_bonus_conditions: str = Field(
        "", description="Eligibility and payment conditions as stated (e.g. employed on the "
        "payment date, rated at least 'meets'), or what is still unknown."
    )
    bonus_if_leaving: Literal["auto", "forfeit", "pro_rata", "full"] = Field(
        "auto",
        description="What happens to the variable bonus of the year in which you leave (stress "
        "test): forfeit, pro_rata (the accrued share) or full. 'auto' = pro_rata for a "
        "guaranteed bonus, forfeit otherwise; set it from the bonus rules when they are known.",
    )
    extra_months_source: Source | None = Field(
        None, description="Evidence for the guaranteed extra months in months_per_year, when it "
        "differs from the base salary's (e.g. salary in writing, 13th month only stated)."
    )
    bonus_payment_delay_months: int = Field(
        0, ge=0, le=12,
        description="Months after the end of the performance (job) year in which the annual "
        "bonus and extra months are paid; it decides the calendar year in which they are taxed.",
    )
    guaranteed_bonus: Q | None = Field(None, description="Fixed annual bonus amount.")
    signing_bonus: Q | None = None
    signing_bonus_clawback_months: int = Field(0, ge=0, le=60)
    probation_months: int = Field(0, ge=0, le=12)
    probation_pay_ratio: float = Field(1.0, gt=0, le=1)
    annual_raise: Q | None = Field(None, description="Expected yearly raise as a fraction.")
    cash_allowances_monthly: Q | None = Field(
        None, description="Taxable cash allowances paid monthly (meal, transport, housing cash)."
    )
    income_type: Literal["wages", "service_fee"] = Field(
        "wages",
        description="China: 'service_fee' (contractor pay, e.g. a foreign employer without a "
        "local entity) enters comprehensive income at 80% and has no separate bonus taxation.",
    )

    @model_validator(mode="after")
    def _one_bonus_form(self) -> Compensation:
        if self.performance_bonus_months is not None and self.performance_bonus_amount is not None:
            raise ValueError("give performance_bonus_months or performance_bonus_amount, not both")
        return self


class SocialInsurance(Strict):
    base: Literal["full", "minimum", "none"] | float = Field(
        "full",
        description="Contribution base: full salary, the city minimum, an amount, or 'none' "
        "(no employer contributions, e.g. a contractor or a foreign employer).",
    )
    housing_fund_base: Literal["same", "full", "minimum", "none"] | float = "same"
    housing_fund_rate: float | None = Field(None, ge=0, le=0.12)
    housing_fund_employer_rate: float | None = Field(None, ge=0, le=0.12)
    enterprise_annuity_employer_rate: float = Field(0.0, ge=0, le=0.08)
    enterprise_annuity_employee_rate: float = Field(0.0, ge=0, le=0.08)
    housing_fund_value: Q | None = Field(
        None,
        description="Offer-specific cash value of one unit of housing fund, overriding the "
        "profile: usability depends on the contributing city, the property location, the loan "
        "type and the extraction rules and limits that apply to this job.",
    )
    city_overrides: dict[str, float] = Field(
        default_factory=dict, description="Replace individual city rule values for this offer."
    )


class FlatTax(Strict):
    """Simplified jurisdiction: effective rates supplied by the user."""

    income_tax_rate: float = Field(ge=0, lt=1)
    employee_contribution_rate: float = Field(0.0, ge=0, lt=1)
    restricted_contribution_rate: float = Field(
        0.0, ge=0, lt=1, description="Employer retirement/fund contributions as a share of salary."
    )
    equity_tax_rate: float | None = Field(None, ge=0, lt=1)


class Benefits(NonNegative):
    in_kind_monthly: Q | None = Field(None, description="Untaxed in-kind value per month.")
    in_kind_annual: Q | None = Field(None, description="Insurance, health checks, etc. per year.")


class ExitRetention(Strict):
    """Leaver terms: the share of the equity vested so far that you keep when you leave."""

    voluntary: float = Field(1.0, ge=0, le=1, description="Share kept if you resign.")
    involuntary: float = Field(
        1.0, ge=0, le=1, description="Share kept if the employer ends the employment."
    )


class Equity(NonNegative):
    kind: Literal["rsu", "option", "restricted_stock"]
    units: float = Field(gt=0)
    strike_price: float = Field(0.0, ge=0)
    price_per_unit: Q = Field(description="Current fair value per unit (listed price, last round).")
    currency: str | None = None
    vesting_schedule: list[float] = Field(description="Fraction of the grant vesting in each year.")
    cliff_months: int = Field(12, ge=0, le=48)
    listed: bool = False
    realization_factor: Q | None = Field(
        None,
        description="Share of paper value expected to become money (liquidity, dilution, "
        "failure). Defaults to the profile's assumption for listed/private equity.",
    )
    tax_treatment: Literal["auto", "listed_separate", "private_deferral", "flat"] = "auto"
    flat_tax_rate: float | None = Field(None, ge=0, lt=1)
    retained_on_exit: ExitRetention = Field(
        default_factory=ExitRetention,
        description="Share of the vested equity kept on leaving, by who ends the employment "
        "(good and bad leaver terms). Applied in the stress test; the part not kept is "
        "treated as lost, because repurchase terms for it are not modelled.",
    )

    @field_validator("vesting_schedule")
    @classmethod
    def _schedule(cls, v: list[float]) -> list[float]:
        if not v:
            raise ValueError("vesting_schedule needs at least one year")
        if any(x < 0 for x in v):
            raise ValueError("vesting fractions must be non-negative")
        if sum(v) > 1.0 + 1e-9:
            raise ValueError(f"vesting fractions sum to {sum(v):.4f}, more than the whole grant")
        return v


class Workload(NonNegative):
    weekly_hours: Q = Field(
        description="Actual working hours in a normal week, routine overtime included; "
        "temporary project sprints go in the sprint fields."
    )
    night_hours_per_week: Q | None = Field(
        None,
        description="Part of weekly_hours worked between 22:00 and 07:00 local time, e.g. "
        "meetings that overlap with a distant time zone.",
    )
    sprint_weeks_per_year: float = Field(
        0, ge=0, le=52, description="Weeks per year spent in time-limited project sprints."
    )
    sprint_weekly_hours: Q | None = Field(
        None, description="Working hours in a sprint week (defaults to weekly_hours)."
    )
    low_value_hours_per_week: Q | None = Field(
        None,
        description="Part of weekly_hours spent on low-value work: inefficient overtime, "
        "face-time, avoidable meetings. Weighted by the profile's workload model.",
    )
    commute_minutes_one_way: Q | None = None
    office_days_per_week: float = Field(5, ge=0, le=7)
    extra_hours_per_week: Q | None = Field(
        None, description="On-call, travel and other burden expressed as hours per week."
    )
    paid_leave_days: float = Field(5, ge=0, le=60)
    annual_workdays: float | None = Field(
        None, ge=100, le=366, description="Override the jurisdiction's working days per year."
    )

    @model_validator(mode="after")
    def _hours(self) -> Workload:
        week = 168.0
        for name in ("weekly_hours", "sprint_weekly_hours", "extra_hours_per_week"):
            q = getattr(self, name)
            if q is not None and q.high > week:
                raise ValueError(f"{name} exceeds the {week:g} hours of a week")
        for name in ("low_value_hours_per_week", "night_hours_per_week"):
            q = getattr(self, name)
            if q is not None and q.high > self.weekly_hours.high:
                raise ValueError(f"{name} cannot exceed weekly_hours (they are part of it)")
        return self


class LivingCosts(NonNegative):
    """Unset means not yet known (the offer is then reported as preliminary); write 0 for a
    cost that is known to be zero."""

    currency: str | None = Field(None, description="Defaults to the offer currency.")
    rent_monthly: Q | None = None
    other_monthly: Q | None = Field(None, description="Food, transport and other living costs.")
    relocation_one_off: Q | None = None
    relocation_reimbursed: Q | None = None


class Contract(Strict):
    term_years: float | None = Field(None, ge=0)
    noncompete_months: float | None = Field(
        None, ge=0, description="0 = no non-compete; leave unset when the terms are not known, so "
        "a constraint on it reports 'to verify' instead of passing."
    )
    noncompete_compensation_ratio: float | None = Field(None, ge=0, le=1)


class Offer(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    id: str
    name: str
    synthetic: bool = False
    currency: str = "CNY"
    jurisdiction: Literal["cn", "flat"] = "cn"
    city: str | None = None
    compensation: Compensation
    social_insurance: SocialInsurance = Field(default_factory=SocialInsurance)
    flat_tax: FlatTax | None = None
    benefits: Benefits = Field(default_factory=Benefits)
    equity: Equity | None = None
    workload: Workload
    living_costs: LivingCosts = Field(default_factory=LivingCosts)
    contract: Contract = Field(default_factory=Contract)
    ratings: dict[str, dict[str, Q | None]] = Field(default_factory=dict)
    facts: dict[str, float | str | bool] = Field(default_factory=dict)
    variant_of: str | None = Field(
        None,
        description="Id of another offer from the same employer of which this is an "
        "alternative package (for example less salary and more equity). Inputs entered "
        "identically in both, and their unrated sub-criteria, then share one draw in the "
        "Monte Carlo, so the packages are compared under the same employer-level uncertainty.",
    )
    notes: str = ""

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not _ID_RE.match(v):
            raise ValueError("id must be lowercase letters, digits, '-' or '_' (max 64)")
        return v

    @model_validator(mode="after")
    def _jurisdiction(self) -> Offer:
        if self.jurisdiction == "cn" and not self.city and self.social_insurance.base != "none":
            raise ValueError("a 'cn' offer needs a city (a rule-pack key such as 'shanghai') "
                             "unless social_insurance.base is 'none'")
        if self.jurisdiction == "flat" and self.flat_tax is None:
            raise ValueError("a 'flat' offer needs a flat_tax section")
        for group, subs in self.ratings.items():
            for sub, q in subs.items():
                if q is not None and (q.low < 1 or q.high > 5):
                    raise ValueError(f"rating {group}.{sub} must lie within 1..5")
        return self


# --------------------------------------------------------------------------- profile


class Criterion(Strict):
    swing: float = Field(ge=0, description="Swing points; weights are swing / sum(swing).")
    label: str | None = None
    metric: str | None = Field(None, description="Numeric criteria: the metric being scored.")
    default: float | None = Field(
        None, description="Value for offers that lack the metric (e.g. 0 for an absent fact)."
    )
    risk_domain: str | None = Field(
        None, description="Which risk attitude applies: financial, technical, employment, general."
    )
    higher_is_better: bool | None = None
    worst: float | None = None
    best: float | None = None
    shape: float = Field(
        0.0, ge=-10, le=10, description="0 = linear value function; > 0 = diminishing returns."
    )
    extrapolate: bool = Field(
        False,
        description="Linear criteria only: continue the scale beyond the anchors (scores below "
        "0 or above 100) instead of clamping, so the anchors fix the exchange rate between "
        "criteria without capping it.",
    )
    sub: dict[str, float] = Field(default_factory=dict, description="Rating groups: sub-weights.")

    @model_validator(mode="after")
    def _anchors(self) -> Criterion:
        if (self.worst is None) != (self.best is None):
            raise ValueError("give both worst and best anchors, or neither")
        if self.worst is not None and self.worst == self.best:
            raise ValueError("worst and best anchors must differ")
        if self.extrapolate and (self.worst is None or abs(self.shape) > 1e-9):
            raise ValueError("extrapolate needs fixed worst/best anchors and a linear shape")
        if any(w < 0 for w in self.sub.values()):
            raise ValueError("sub-criterion weights must be non-negative")
        return self


class CertaintyEquivalent(Strict):
    """Answer to: a 50/50 gamble between `low` and `high`, or `ce` for sure - indifferent."""

    low: float
    high: float
    ce: float

    @model_validator(mode="after")
    def _range(self) -> CertaintyEquivalent:
        if not (self.low < self.high and self.low <= self.ce <= self.high):
            raise ValueError("need low < high and low <= ce <= high")
        return self


class RiskAttitude(Strict):
    pessimism: float | None = Field(
        None, ge=-1, le=1, description="0 = score at the base case, 1 = at the pessimistic end."
    )
    certainty_equivalent: CertaintyEquivalent | None = None
    by_domain: dict[str, float] = Field(
        default_factory=dict,
        description="Pessimism per risk domain (financial, technical, employment, general); "
        "domains not listed use the coefficient above.",
    )

    @model_validator(mode="after")
    def _one(self) -> RiskAttitude:
        if (self.pessimism is None) == (self.certainty_equivalent is None):
            raise ValueError("give exactly one of pessimism or certainty_equivalent")
        bad = {k: v for k, v in self.by_domain.items() if not -1 <= v <= 1}
        if bad:
            raise ValueError(f"by_domain coefficients must lie in [-1, 1]: {bad}")
        return self

    def for_domain(self, domain: str) -> float:
        return self.by_domain.get(domain, self.coefficient())

    def coefficient(self) -> float:
        if self.pessimism is not None:
            return self.pessimism
        ce = self.certainty_equivalent
        assert ce is not None
        mid = (ce.low + ce.high) / 2.0
        return (mid - ce.ce) / ((ce.high - ce.low) / 2.0)


class Valuation(Strict):
    """How much one unit of a restricted or in-kind benefit is worth to you in cash."""

    housing_fund: Q = Field(
        description="Cash value of one unit of housing fund; a range when usability is uncertain "
        "(e.g. 0.9, or 1.0 once mortgage-repayment extraction is confirmed)."
    )
    medical_account: float = Field(ge=0, le=1.2)
    pension_account: float = Field(ge=0, le=1.2)
    enterprise_annuity: float = Field(ge=0, le=1.2)
    in_kind: float = Field(ge=0, le=1.2)
    equity_realization_listed: Q
    equity_realization_private: Q

    @model_validator(mode="after")
    def _hf_range(self) -> Valuation:
        if not (self.housing_fund.low >= 0 and self.housing_fund.high <= 1.2):
            raise ValueError("housing_fund value must lie within 0..1.2")
        return self


class TaxPersonal(Strict):
    special_deductions_monthly: float = Field(
        0.0, ge=0, description="Special additional deductions per month you are eligible for."
    )
    other_deductions_annual: float = Field(0.0, ge=0)
    other_income: dict[int, float] = Field(
        default_factory=dict,
        description="Comprehensive income from other sources per calendar year (for example "
        "wages from a current employer before the start date), net of that income's own "
        "employee contributions. It shares the year's deductions and brackets with this job.",
    )
    assume_expiring_policies_extended: bool = False


class Constraint(Strict):
    metric: str
    min: float | None = None
    max: float | None = None
    in_: list[str] | None = Field(None, alias="in")
    when: str | None = Field(
        None, description="Apply only to offers where this metric is set and positive "
        "(e.g. fact.overseas_full_remote); elsewhere the constraint is not applicable."
    )
    when_missing: Literal["not_applicable", "verify"] = Field(
        "not_applicable",
        description="When the `when` metric is not set at all: treat the constraint as not "
        "applicable (reported as an assumption), or as 'to verify' because its applicability is "
        "unresolved. A `when` metric set to 0 or false is confirmed not applicable either way.",
    )
    label: str | None = None
    strict: bool = Field(
        False, description="If true, an offer that only might violate it is excluded too."
    )
    on_fail: Literal["exclude", "review"] = Field(
        "exclude",
        description="'review' flags a violation for a decision instead of excluding the offer: "
        "for a provisional or negotiable limit (for example a non-compete length that depends "
        "on its compensation and scope).",
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _some(self) -> Constraint:
        if self.min is None and self.max is None and self.in_ is None:
            raise ValueError("a constraint needs min, max or in")
        return self


class Stress(Strict):
    tenure_months: int = Field(12, ge=1, le=120)
    gap_months: int = Field(3, ge=0, le=36)
    severance: Literal["statutory", "none"] = "statutory"
    exit: Literal["involuntary", "voluntary"] = Field(
        "involuntary",
        description="Who ends the job in the stress test: the employer (severance as set "
        "above, involuntary equity retention) or you (no severance, voluntary retention).",
    )


class WorkloadModel(Strict):
    """Turns hours into a burden: low-value hours weigh more, and time above an overload
    threshold counts extra (a convex, non-linear disutility of sustained overwork)."""

    low_value_weight: float = Field(1.0, ge=1.0, le=5.0)
    overload_threshold: float | None = Field(None, ge=20, le=100)
    overload_multiplier: float = Field(1.0, ge=1.0, le=5.0)
    night_hour_weight: float = Field(
        1.0, ge=1.0, le=5.0, description="Weight of an hour worked at night local time."
    )
    sprint_overload_multiplier: float = Field(
        1.0, ge=1.0, le=5.0,
        description="Overload factor for sprint weeks; 1 = sprint hours count linearly, "
        "because the overload penalty is meant for chronic overwork.",
    )


class Robustness(Strict):
    horizons: list[int] = Field(
        default_factory=list, description="Extra horizons (years) for a sensitivity table."
    )
    samples: int = Field(2000, ge=0, le=100000)
    seed: int = 20261201
    weight_concentration: float = Field(
        40.0, gt=0, description="Dirichlet concentration; larger = weights perturbed less."
    )
    weight_sets: dict[str, dict[str, float]] = Field(
        default_factory=dict,
        description="Alternative swing points to compare with, e.g. an earlier calibration: "
        "{name: {criterion: swing}}; criteria not listed keep their current swing.",
    )

    @field_validator("weight_sets")
    @classmethod
    def _sets(cls, v: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
        for name, swings in v.items():
            if any(s < 0 for s in swings.values()):
                raise ValueError(f"weight set '{name}': swing points must be non-negative")
        return v

    @field_validator("horizons")
    @classmethod
    def _horizons(cls, v: list[int]) -> list[int]:
        if any(not 1 <= h <= 10 for h in v):
            raise ValueError("horizons must lie within 1..10 years")
        return sorted(set(v))


class Checks(Strict):
    hours_tradeoff_annual: float | None = Field(
        None,
        ge=0,
        description="Annual pay you would give up for one fewer working hour per week.",
    )


class Missing(Strict):
    rating_base: float = Field(3.0, ge=1, le=5)


class FxRate(Strict):
    """Base-currency units per unit of a currency, with the date and source of the quote.

    Shorthands: `7.1`, `[6.8, 7.4]`, `[6.8, 7.1, 7.4]` or
    `{rate: [6.8, 7.1, 7.4], as_of: 2026-11-30, source: "..."}`. A range is a scenario
    parameter: the pessimistic scenario takes the end that is worse for the offer."""

    rate: Q
    as_of: date | None = None
    source: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce(cls, data: Any) -> Any:
        if isinstance(data, dict) and "rate" in data:
            return data
        return {"rate": data}

    @model_validator(mode="after")
    def _positive(self) -> FxRate:
        if self.rate.low <= 0:
            raise ValueError("an exchange rate must be positive")
        return self


class Profile(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    name: str = "profile"
    synthetic: bool = False
    base_currency: str = "CNY"
    fx: dict[str, FxRate] = Field(
        default_factory=dict, description="Base-currency units per unit, with date and source."
    )
    start_year: int = Field(ge=2019, le=2100)
    start_month: int = Field(1, ge=1, le=12, description="Calendar month the job starts.")
    horizon_years: int = Field(3, ge=1, le=10)
    discount_rate: float = Field(0.03, ge=-0.05, le=0.5)
    risk_attitude: RiskAttitude
    valuation: Valuation
    tax: TaxPersonal = Field(default_factory=TaxPersonal)
    criteria: dict[str, Criterion]
    missing: Missing = Field(default_factory=Missing)
    constraints: list[Constraint] = Field(default_factory=list)
    stress: Stress = Field(default_factory=Stress)
    robustness: Robustness = Field(default_factory=Robustness)
    checks: Checks = Field(default_factory=Checks)
    workload_model: WorkloadModel = Field(default_factory=WorkloadModel)

    @model_validator(mode="after")
    def _criteria(self) -> Profile:
        if not self.criteria:
            raise ValueError("profile needs at least one criterion")
        if sum(c.swing for c in self.criteria.values()) <= 0:
            raise ValueError("at least one criterion needs a positive swing")
        for key, c in self.criteria.items():
            if c.risk_domain is None:
                c.risk_domain = DEFAULT_DOMAINS.get(key, "general")
            if key in NUMERIC_DEFAULTS:
                metric, higher = NUMERIC_DEFAULTS[key]
                if c.metric is None:
                    c.metric = metric
                if c.higher_is_better is None:
                    c.higher_is_better = higher
            if c.metric is not None:
                if c.sub:
                    raise ValueError(f"criterion '{key}' is numeric and takes no sub-criteria")
                if c.higher_is_better is None:
                    if c.worst is None:
                        raise ValueError(
                            f"numeric criterion '{key}' needs higher_is_better or anchors"
                        )
                    c.higher_is_better = c.best > c.worst  # type: ignore[operator]
                if c.worst is not None and (c.best > c.worst) != c.higher_is_better:  # type: ignore[operator]
                    raise ValueError(f"criterion '{key}': anchors contradict higher_is_better")
            elif not c.sub:
                raise ValueError(f"rating criterion '{key}' needs at least one sub-criterion")
            elif sum(c.sub.values()) <= 0:
                raise ValueError(f"criterion '{key}' needs a positive sub-criterion weight")
        for name, swings in self.robustness.weight_sets.items():
            unknown = sorted(set(swings) - set(self.criteria))
            if unknown:
                raise ValueError(f"weight set '{name}' names unknown criteria {unknown}")
            if sum(swings.get(k, c.swing) for k, c in self.criteria.items()) <= 0:
                raise ValueError(f"weight set '{name}' needs a positive swing")
        self.fx.setdefault(self.base_currency, FxRate(rate=Q.exact(1.0)))
        base = self.fx[self.base_currency].rate
        if not (base.low == base.high == 1.0):
            raise ValueError("the base currency's exchange rate must be exactly 1")
        return self

    def weights(self) -> dict[str, float]:
        total = sum(c.swing for c in self.criteria.values())
        return {k: c.swing / total for k, c in self.criteria.items()}


def unknown_rating(base: float) -> Q:
    return Q(low=1.0, base=base, high=5.0, source=Source.UNKNOWN)
