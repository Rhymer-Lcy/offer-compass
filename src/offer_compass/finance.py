"""Year-by-year cash-flow projection of one offer under one scenario.

Money is split into buckets that are never summed blindly:

    gross_cash          salary, bonuses, sign-on, cash allowances
    disposable_cash     gross cash - income tax - employee contributions (what reaches you)
    restricted          housing fund, enterprise annuity, pension/medical personal accounts
    in_kind             meals, insurance and other non-cash benefits
    equity              vested equity after tax, times the expected realization factor
    living/one-off      costs of taking this job (rent, living costs, relocation)

and two headline aggregates:

    cash_savings = disposable_cash + valued in_kind - living costs - one-off costs
    net_value    = cash_savings + valued restricted + valued equity

Restricted, in-kind and equity amounts enter `net_value` only after multiplying by the
profile's personal valuation factors, so nominal equity is never treated as cash.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .models import Offer, Profile
from .quantity import Picker
from .rules import CityVersion, RuleBook, year_span
from .tax import bonus_notch, bonus_separate_tax, clamp, progressive, severance_months

MONEY_FIELDS = (
    "regular_wages",
    "annual_bonus",
    "signing_bonus",
    "gross_cash",
    "income_tax",
    "employee_si",
    "employee_hf",
    "employee_annuity",
    "employee_contributions",
    "severance",
    "disposable_cash",
    "housing_fund",
    "enterprise_annuity",
    "pension_account",
    "medical_account",
    "restricted_nominal",
    "restricted_valued",
    "in_kind_nominal",
    "in_kind_valued",
    "equity_vest_value",
    "equity_tax",
    "equity_valued",
    "living_costs",
    "one_off_costs",
    "cash_savings",
    "net_value",
    "employer_cost",
)


@dataclass
class Year:
    t: int
    year: int
    months: int
    pv_factor: float
    bonus_method: str = "n/a"
    regular_wages: float = 0.0
    annual_bonus: float = 0.0
    signing_bonus: float = 0.0
    gross_cash: float = 0.0
    income_tax: float = 0.0
    employee_si: float = 0.0
    employee_hf: float = 0.0
    employee_annuity: float = 0.0
    employee_contributions: float = 0.0
    severance: float = 0.0
    disposable_cash: float = 0.0
    housing_fund: float = 0.0
    enterprise_annuity: float = 0.0
    pension_account: float = 0.0
    medical_account: float = 0.0
    restricted_nominal: float = 0.0
    restricted_valued: float = 0.0
    in_kind_nominal: float = 0.0
    in_kind_valued: float = 0.0
    equity_vest_value: float = 0.0
    equity_tax: float = 0.0
    equity_valued: float = 0.0
    living_costs: float = 0.0
    one_off_costs: float = 0.0
    cash_savings: float = 0.0
    net_value: float = 0.0
    employer_cost: float = 0.0


@dataclass
class Projection:
    years: list[Year]
    notes: list[str] = field(default_factory=list)
    rules_used: list[str] = field(default_factory=list)
    plain_notes: list[str] = field(default_factory=list)
    # Year-1 gross cash by the provenance tag of the input it comes from (shares matter only).
    evidence: dict[str, float] = field(default_factory=dict)
    # Year-1 gross cash by certainty: guaranteed, target, discretionary, unknown.
    certainty: dict[str, float] = field(default_factory=dict)
    # The guaranteed part of year-1 gross cash by evidence: written (verified) or not.
    floor_evidence: dict[str, float] = field(default_factory=dict)
    yearly_notes: dict[str, list[int]] = field(default_factory=dict)

    def total(self, name: str) -> float:
        return sum(getattr(y, name) for y in self.years)

    def pv(self, name: str) -> float:
        return sum(getattr(y, name) * y.pv_factor for y in self.years)

    def metrics(self, prefix: str = "") -> dict[str, float]:
        out: dict[str, float] = {}
        for name in MONEY_FIELDS:
            out[f"{prefix}total.{name}"] = self.total(name)
            out[f"{prefix}pv.{name}"] = self.pv(name)
            for y in self.years:
                out[f"{prefix}year{y.t}.{name}"] = getattr(y, name)
        return out

    def as_dict(self) -> dict:
        return {"years": [asdict(y) for y in self.years], "notes": self.notes}


class FxError(ValueError):
    pass


Rates = dict[str, float]


def fx_directions(profile: Profile, offer: Offer, rules: RuleBook | None,
                  scenario: str = "base") -> dict[str, bool]:
    """For each currency with a rate range: True when a higher rate is better for this offer.

    Measured, not estimated: the offer is projected in `scenario` (every other input at that
    scenario's end, every other rate at its base value) with that rate at the low and at the
    high end of its range, and the present value of net economic value is compared. Measuring
    per scenario matters when the exposure changes sign between scenarios (pay that covers
    foreign costs in the base case but not at its pessimistic end). This includes tax,
    contributions, vesting, the equity realization factor and the horizon, so an offer that is
    long a currency before tax but short after tax gets the right direction. Exact rates need no
    direction."""
    base = {cur: fx.rate.base for cur, fx in profile.fx.items()}
    out: dict[str, bool] = {}
    for cur, fx in profile.fx.items():
        q = fx.rate
        if q.low == q.high:
            out[cur] = True
            continue
        values = [project(offer, profile, rules, Picker(scenario), rates={**base, cur: r})
                  .pv("net_value") for r in (q.low, q.high)]
        out[cur] = values[1] >= values[0]
    return out


def pick_rates(profile: Profile, offer: Offer, pick: Picker,
               directions: dict[str, bool]) -> Rates:
    """One exchange rate per currency for one scenario (or sample), drawn once so that every
    conversion in the projection uses the same rate; `directions` (from `fx_directions`) says
    for each currency whether the high end is the favourable one."""
    return {cur: pick(fx.rate, benefit=directions.get(cur, True))
            for cur, fx in profile.fx.items()}


def fx_rate(profile: Profile, cur_from: str, cur_to: str, rates: Rates | None = None) -> float:
    """Units of `cur_to` per unit of `cur_from`, via the profile's base currency. Without
    `rates`, the base value of each rate is used."""
    if cur_from == cur_to:
        return 1.0
    table = rates if rates is not None else {c: fx.rate.base for c, fx in profile.fx.items()}
    try:
        return table[cur_from] / table[cur_to]
    except KeyError as e:
        raise FxError(
            f"no exchange rate for {e.args[0]}; add it to the profile's fx table "
            f"(base currency {profile.base_currency})"
        ) from None


def describe_rate(profile: Profile, cur: str) -> str:
    fx = profile.fx[cur]
    q = fx.rate
    span = f"{q.base:g}" if q.is_exact else f"{q.base:g} ({q.low:g}-{q.high:g})"
    when = f" as of {fx.as_of.isoformat()}" if fx.as_of else " (no date)"
    src = f", {fx.source}" if fx.source else " (no source)"
    return f"exchange rate {cur} = {span} {profile.base_currency}{when}{src}"


def _add(notes: list[str], msg: str | None) -> None:
    if msg and msg not in notes:
        notes.append(msg)


class Notes(list):
    """Plain notes plus per-year notes merged into one line per template ('{years}')."""

    def __init__(self) -> None:
        super().__init__()
        self._yearly: dict[str, list[int]] = {}

    def year(self, template: str | None, year: int) -> None:
        if template:
            self._yearly.setdefault(template, []).append(year)

    def render(self) -> list[str]:
        return render_notes(list(self), self._yearly)


def render_notes(plain: list[str], yearly: dict[str, list[int]]) -> list[str]:
    out = list(plain)
    for template, years in yearly.items():
        _add(out, template.format(years=year_span(years)))
    return out


def vested_fraction(schedule: list[float], cliff_months: int, month: float) -> float:
    """Cumulative vested share after `month` months, monthly vesting within each year."""
    if month < cliff_months or month <= 0:
        return 0.0
    done = 0.0
    for k, frac in enumerate(schedule):
        start, end = 12 * k, 12 * (k + 1)
        if month >= end:
            done += frac
        elif month > start:
            done += frac * (month - start) / 12.0
            break
        else:
            break
    return done


def _city(offer: Offer, rules: RuleBook, year: int, notes: Notes, used: list[str]):
    assert offer.city is not None
    cv, warn = rules.city_for(offer.city, year)
    notes.year(warn, year)
    if offer.social_insurance.city_overrides:
        unknown = set(offer.social_insurance.city_overrides) - set(CityVersion.model_fields)
        if unknown:
            raise ValueError(f"{offer.id}: unknown city_overrides keys {sorted(unknown)}")
        cv = CityVersion.model_validate(
            {**cv.model_dump(), **offer.social_insurance.city_overrides}
        )
        _add(notes, f"{offer.id}: city rules partly overridden by the offer file")
    if cv.status != "verified":
        detail = f": {' '.join(cv.note.split())}" if cv.note else ""
        _add(notes, f"{offer.city} social insurance rules ({cv.effective_from} to "
             f"{cv.effective_to or 'open'}) are marked '{cv.status}'{detail}")
    _add(used, f"{offer.city} social insurance {cv.effective_from}..{cv.effective_to or 'open'}")
    return cv


def project(
    offer: Offer,
    profile: Profile,
    rules: RuleBook | None,
    pick: Picker,
    *,
    months_limit: int | None = None,
    extra_annual_cash: float = 0.0,
    rates: Rates | None = None,
    floor: bool = False,
) -> Projection:
    """Project one offer. `months_limit` truncates the job (stress test); in that case a
    year that ends early pays no annual bonus, sign-on bonuses inside the clawback window
    are repaid, and statutory severance plus a job-search gap are added if configured. With
    `floor`, a variable bonus that is not guaranteed is left out (the guaranteed floor)."""
    notes = Notes()
    used: list[str] = []
    comp = offer.compensation
    stress = months_limit is not None
    total_months = months_limit if stress else profile.horizon_years * 12
    n_years = math.ceil(total_months / 12)
    # China rules are in CNY: a foreign-currency China offer is converted first.
    calc_cur = "CNY" if offer.jurisdiction == "cn" else offer.currency
    if rates is None:
        scenarios = ("pessimistic", "base", "optimistic")
        scenario = pick.scenario if pick.scenario in scenarios else "base"
        rates = pick_rates(profile, offer, pick, fx_directions(profile, offer, rules, scenario))
    unit = fx_rate(profile, offer.currency, calc_cur, rates)
    to_base = fx_rate(profile, calc_cur, profile.base_currency, rates)
    v = profile.valuation
    hf_value = pick(offer.social_insurance.housing_fund_value or v.housing_fund)

    base0 = pick(comp.monthly_base) * unit
    allowance = pick(comp.cash_allowances_monthly) * unit
    raise_ = pick(comp.annual_raise, default=0.0)
    perf_months = pick(comp.performance_bonus_months) if comp.performance_bonus_months else None
    perf_amount = (pick(comp.performance_bonus_amount) * unit
                   if comp.performance_bonus_amount else 0.0)
    if floor and comp.performance_bonus_certainty != "guaranteed":
        perf_months, perf_amount = None, 0.0
    guaranteed = pick(comp.guaranteed_bonus) * unit
    signing = pick(comp.signing_bonus) * unit
    if stress and months_limit < comp.signing_bonus_clawback_months:
        signing = 0.0  # repaid
    in_kind_annual = unit * (pick(offer.benefits.in_kind_monthly) * 12
                             + pick(offer.benefits.in_kind_annual))
    lc = offer.living_costs
    lc_unit = fx_rate(profile, lc.currency or offer.currency, calc_cur, rates)
    for cur in sorted({offer.currency, calc_cur, profile.base_currency, lc.currency or calc_cur}
                      | ({offer.equity.currency or offer.currency} if offer.equity else set())):
        if cur != profile.base_currency and cur in profile.fx:
            _add(used, describe_rate(profile, cur))
    monthly_living = lc_unit * (pick(lc.rent_monthly, benefit=False)
                                + pick(lc.other_monthly, benefit=False))
    relocation = lc_unit * (pick(lc.relocation_one_off, benefit=False)
                            - pick(lc.relocation_reimbursed))

    eq = offer.equity
    eq_price = eq_strike = eq_real = 0.0
    voluntary = stress and profile.stress.exit == "voluntary"
    # Leaver terms: on an early exit only this share of the equity vested so far is kept.
    retained = 1.0
    if eq is not None and stress:
        retained = (eq.retained_on_exit.voluntary if voluntary
                    else eq.retained_on_exit.involuntary)
        if retained < 1.0:
            _add(notes, f"{offer.id}: stress test keeps {retained:.0%} of the vested equity "
                 f"({'voluntary' if voluntary else 'involuntary'} exit)")
    if eq is not None:
        # price and strike are quoted in the equity currency: convert both at the same rate
        eq_unit = fx_rate(profile, eq.currency or offer.currency, calc_cur, rates)
        eq_price = pick(eq.price_per_unit) * eq_unit
        eq_strike = eq.strike_price * eq_unit
        realization = eq.realization_factor or (
            v.equity_realization_listed if eq.listed else v.equity_realization_private
        )
        eq_real = pick(realization)

    years: list[Year] = []
    pieces: list[_Piece] = []
    evidence: dict[str, float] = {}
    certainty: dict[str, float] = {}
    floor_evidence: dict[str, float] = {}
    # Income tax is settled per calendar year. When the job starts after January, the last
    # calendar year of the horizon is completed with one more (discarded) job year, so that its
    # annual deductions are not spread over a part-year of income.
    # A bonus paid after the job year can likewise fall into a calendar year after the horizon.
    delay = comp.bonus_payment_delay_months
    n_internal = n_years + (1 if not stress and (profile.start_month > 1 or delay > 0) else 0)
    for t in range(1, n_internal + 1):
        months = 12 if t > n_years else min(12, total_months - 12 * (t - 1))
        cal_year = profile.start_year + t - 1
        y = Year(t=t, year=cal_year, months=months,
                 pv_factor=(1.0 + profile.discount_rate) ** -(t - 0.5))
        growth = (1.0 + raise_) ** (t - 1)
        base_t = base0 * growth
        prob = int(clamp(comp.probation_months - 12 * (t - 1), 0, months))
        y.regular_wages = (
            base_t * (months - prob) + base_t * comp.probation_pay_ratio * prob + allowance * months
        )
        # Guaranteed extra months and fixed bonuses accrue pro rata. The variable bonus of the
        # year in which the job ends (stress test) follows `bonus_if_leaving`: by default a
        # guaranteed bonus accrues pro rata and any other bonus is forfeited.
        perf = perf_months * base_t if perf_months is not None else perf_amount * growth
        if stress and t == n_years:
            rule = comp.bonus_if_leaving
            if rule == "auto":
                rule = "pro_rata" if comp.performance_bonus_certainty == "guaranteed" else "forfeit"
            perf = {"forfeit": 0.0, "pro_rata": perf * months / 12.0, "full": perf}[rule]
        elif months < 12:
            perf = 0.0
        y.annual_bonus = ((comp.months_per_year - 12) * base_t + guaranteed) * months / 12.0 + perf
        y.signing_bonus = signing if t == 1 else 0.0
        if t == 1:
            perf_q = comp.performance_bonus_months or comp.performance_bonus_amount
            extra_src = comp.extra_months_source or comp.monthly_base.source
            items = [
                (comp.monthly_base.source, "guaranteed", y.regular_wages - allowance * months),
                (extra_src, "guaranteed", (comp.months_per_year - 12) * base_t * months / 12.0),
            ]
            for q, kind, amount in (
                (comp.cash_allowances_monthly, "guaranteed", allowance * months),
                (comp.guaranteed_bonus, "guaranteed", guaranteed * months / 12.0),
                (perf_q, comp.performance_bonus_certainty, perf),
                (comp.signing_bonus, "guaranteed", signing),
            ):
                if q is not None:
                    items.append((q.source, kind, amount))
            for src, kind, amount in items:
                if amount > 0:
                    evidence[src.value] = evidence.get(src.value, 0.0) + amount
                    certainty[kind] = certainty.get(kind, 0.0) + amount
                    if kind == "guaranteed":
                        floor_evidence[src.value] = floor_evidence.get(src.value, 0.0) + amount
        y.gross_cash = y.regular_wages + y.annual_bonus + y.signing_bonus

        # ---------------- contributions (China income tax is settled per calendar year below)
        if offer.jurisdiction == "cn":
            assert rules is not None
            iit, warn = rules.iit_for(cal_year)
            notes.year(warn, cal_year)
            _add(used, f"individual income tax table from {iit.effective_from}")
            si = offer.social_insurance
            si_base = 0.0
            if si.base == "none":
                y.employer_cost = y.gross_cash
                _add(used, f"{offer.id}: no social insurance or housing fund contributions")
            else:
                cv = _city(offer, rules, cal_year, notes, used)
                wage_m = base_t + allowance
                if si.base == "full":
                    si_raw = wage_m
                elif si.base == "minimum":
                    si_raw = cv.si_base_min
                else:
                    si_raw = float(si.base)
                si_base = clamp(si_raw, cv.si_base_min, cv.si_base_max)
                med_base = clamp(si_raw, cv.medical_base_min or cv.si_base_min,
                                 cv.medical_base_max or cv.si_base_max)
                hf_policy = si.base if si.housing_fund_base == "same" else si.housing_fund_base
                if hf_policy == "full":
                    hf_raw = wage_m
                elif hf_policy == "minimum":
                    hf_raw = cv.hf_base_min
                elif hf_policy == "none":
                    hf_raw = 0.0
                else:
                    hf_raw = float(hf_policy)
                hf_base = 0.0 if hf_policy == "none" else clamp(hf_raw, cv.hf_base_min,
                                                                 cv.hf_base_max)
                hf_rate = (si.housing_fund_rate if si.housing_fund_rate is not None
                           else cv.hf_rate_default)
                if not cv.hf_rate_min <= hf_rate <= cv.hf_rate_max:
                    _add(notes, f"{offer.id}: housing fund rate {hf_rate:.0%} outside the city range "
                         f"{cv.hf_rate_min:.0%}-{cv.hf_rate_max:.0%}; clamped")
                    hf_rate = clamp(hf_rate, cv.hf_rate_min, cv.hf_rate_max)
                hf_er_rate = (si.housing_fund_employer_rate
                              if si.housing_fund_employer_rate is not None else hf_rate)
                er = cv.employer_rates
                ee = cv.employee_rates
                y.employee_si = months * (
                    si_base * (ee.pension + ee.unemployment) + med_base * ee.medical
                    + cv.employee_fixed_monthly
                )
                y.employee_hf = months * hf_base * hf_rate
                y.employee_annuity = months * si_base * si.enterprise_annuity_employee_rate
                y.housing_fund = months * hf_base * (hf_rate + hf_er_rate)
                y.enterprise_annuity = months * si_base * (
                    si.enterprise_annuity_employee_rate + si.enterprise_annuity_employer_rate
                )
                y.pension_account = months * si_base * ee.pension
                y.medical_account = months * med_base * ee.medical
                y.employer_cost = y.gross_cash + months * (
                    si_base * (er.pension + er.unemployment + er.injury) + med_base * er.medical
                    + hf_base * hf_er_rate + si_base * si.enterprise_annuity_employer_rate
                )

            annuity_deductible = min(
                y.employee_annuity, months * si_base * iit.annuity_employee_deductible_cap
            )
            # Month-by-month comprehensive income, so that probation months, the sign-on and
            # the bonus land in the calendar year in which they are actually paid.
            pre_tax_month = (y.employee_si + y.employee_hf + annuity_deductible) / months
            fee = comp.income_type == "service_fee"
            share = 0.8 if fee else 1.0  # service fees enter comprehensive income at 80%
            first = 12 * (t - 1)
            monthly = []
            for j in range(months):
                ratio = comp.probation_pay_ratio if first + j < comp.probation_months else 1.0
                pay = base_t * ratio + allowance + (y.signing_bonus if j == 0 else 0.0)
                monthly.append(share * pay - pre_tax_month)
            if fee and y.annual_bonus:  # ordinary fee income in the month it is paid
                late = months - 1 + delay
                monthly += [0.0] * max(0, late + 1 - len(monthly))
                monthly[late] += share * y.annual_bonus
            if fee:
                _add(used, f"{offer.id}: taxed as service fees (80% of income counted)")
            pieces.append(_Piece(t, first, monthly, 0.0 if fee else y.annual_bonus,
                                 first + months - 1 + delay))
        else:
            ft = offer.flat_tax
            assert ft is not None
            wages = y.regular_wages + y.annual_bonus
            y.employee_si = wages * ft.employee_contribution_rate
            y.enterprise_annuity = wages * ft.restricted_contribution_rate
            y.income_tax = (y.gross_cash - y.employee_si) * ft.income_tax_rate
            y.employer_cost = y.gross_cash + y.enterprise_annuity
            _add(used, f"{offer.id}: flat effective rates supplied by the offer file")

        years.append(y)

    comp_taxable: dict[int, float] = {}
    if offer.jurisdiction == "cn":
        assert rules is not None
        comp_taxable = _settle_china_tax(offer, profile, rules, pick, years, pieces, notes)
    years = years[:n_years]  # drop the year projected only to complete a calendar year
    for y in years:
        t, months, cal_year = y.t, y.months, y.year
        y.employee_contributions = y.employee_si + y.employee_hf + y.employee_annuity
        y.disposable_cash = y.gross_cash - y.income_tax - y.employee_contributions

        # ---------------- equity
        if eq is not None:
            frac = vested_fraction(eq.vesting_schedule, eq.cliff_months, 12 * (t - 1) + months) \
                - vested_fraction(eq.vesting_schedule, eq.cliff_months, 12 * (t - 1))
            y.equity_vest_value = eq.units * frac * retained * max(eq_price - eq_strike, 0.0)
            y.equity_tax = _equity_tax(offer, rules, profile, y, comp_taxable.get(t, 0.0),
                                       notes)
            y.equity_valued = (y.equity_vest_value - y.equity_tax) * eq_real

        # ---------------- benefits and costs
        y.in_kind_nominal = in_kind_annual * months / 12.0
        y.in_kind_valued = y.in_kind_nominal * v.in_kind
        y.living_costs = monthly_living * months
        y.one_off_costs = relocation if t == 1 else 0.0

        # ---------------- stress: severance and job-search gap after the last month
        if stress and t == n_years:
            y.living_costs += monthly_living * profile.stress.gap_months
            no_contract = (offer.social_insurance.base == "none"
                           or comp.income_type == "service_fee" or offer.city is None)
            if voluntary:
                pass  # a resignation earns no statutory severance
            elif profile.stress.severance == "statutory" and offer.jurisdiction == "cn" \
                    and no_contract:
                _add(notes, f"{offer.id}: stress test assumes no statutory severance (no local "
                     "labour contract with social insurance)")
            elif profile.stress.severance == "statutory" and offer.jurisdiction == "cn":
                assert rules is not None and rules.labour is not None
                cv = _city(offer, rules, cal_year, notes, used)
                monthly_wage = (y.regular_wages + y.annual_bonus) / months
                n = severance_months(total_months)
                cap = cv.si_base_max * rules.labour.severance_cap_multiple / 3.0
                if monthly_wage > cap:
                    monthly_wage = cap
                    n = min(n, rules.labour.severance_years_cap)
                y.severance = n * monthly_wage  # within the statutory exemption
                y.disposable_cash += y.severance

        # convert to the base currency
        if to_base != 1.0:
            for name in MONEY_FIELDS:
                setattr(y, name, getattr(y, name) * to_base)
        y.disposable_cash += extra_annual_cash * months / 12.0

        y.restricted_nominal = (y.housing_fund + y.enterprise_annuity + y.pension_account
                                + y.medical_account)
        y.restricted_valued = (y.housing_fund * hf_value
                               + y.enterprise_annuity * v.enterprise_annuity
                               + y.pension_account * v.pension_account
                               + y.medical_account * v.medical_account)
        y.cash_savings = y.disposable_cash + y.in_kind_valued - y.living_costs - y.one_off_costs
        y.net_value = y.cash_savings + y.restricted_valued + y.equity_valued

    return Projection(years=years, notes=notes.render(), rules_used=used,
                      plain_notes=list(notes), yearly_notes=dict(notes._yearly),
                      evidence=evidence, certainty=certainty, floor_evidence=floor_evidence)


@dataclass
class _Piece:
    """One job year's comprehensive income for China tax purposes, month by month."""

    t: int
    first_month: int  # index of the job year's first month, counted from the start date
    monthly: list[float]  # income per month after employee contributions, before deductions
    bonus: float  # annual bonus eligible for separate taxation
    bonus_month: int  # month index (from the start date) in which the bonus is paid


def _calendar_year(profile: Profile, month_index: int) -> int:
    return profile.start_year + (profile.start_month - 1 + month_index) // 12


def _settle_china_tax(offer: Offer, profile: Profile, rules: RuleBook, pick: Picker,
                      years: list[Year], pieces: list[_Piece], notes: Notes) -> dict[int, float]:
    """Annual reconciliation per calendar year, attributed back to job years.

    For calendar year c: personal deductions D (basic 60,000 for the year, special additional
    deductions for 12 months, other annual deductions) are claimed once per person; income from
    other sources in c (`tax.other_income`) is taxed together with this job's. The tax charged
    to this job is the increase it causes: T(other + job - D) - T(other - D). At most one
    annual bonus per calendar year may be taxed separately while that policy is in force; the
    cheaper option is taken. The separate bonus tax goes to the job year that paid the bonus;
    the rest is shared among the job years in c in proportion to their income. Returns the
    comprehensive taxable income of the calendar year in which each job year ends."""
    tp = profile.tax
    cells: dict[int, dict[int, list[float]]] = {}
    for pc in pieces:
        for j, inc in enumerate(pc.monthly):
            cal = _calendar_year(profile, pc.first_month + j)
            cells.setdefault(cal, {}).setdefault(pc.t, [0.0, 0.0])[0] += inc
        if pc.bonus > 0:
            cal = _calendar_year(profile, pc.bonus_month)
            cells.setdefault(cal, {}).setdefault(pc.t, [0.0, 0.0])[1] += pc.bonus
    by_cal = {cal: [[t, inc, b] for t, (inc, b) in sorted(per.items())]
              for cal, per in cells.items()}
    tax = dict.fromkeys((pc.t for pc in pieces), 0.0)
    method: dict[int, str] = {}
    comp_taxable: dict[int, float] = {}
    for cal, segs in sorted(by_cal.items()):
        iit, warn = rules.iit_for(cal)
        notes.year(warn, cal)
        brackets = iit.annual_brackets
        deductions = (iit.basic_deduction_annual + 12 * tp.special_deductions_monthly
                      + tp.other_deductions_annual)
        other = tp.other_income.get(cal, 0.0)
        job = sum(s[1] for s in segs)
        bonuses = [(k, s[2]) for k, s in enumerate(segs) if s[2] > 0]
        all_bonus = sum(b for _, b in bonuses)
        best, k_sep, sep_tax = progressive(other + job + all_bonus - deductions, brackets), None, 0.0
        pol = iit.policies.get("annual_bonus_separate")
        if bonuses and pol is not None and pol.monthly_brackets:
            active = pol.active(cal)
            if not active and tp.assume_expiring_policies_extended:
                active = True
                notes.year("{years}: assumed the separate annual-bonus taxation is "
                           f"extended beyond {pol.effective_to}", cal)
            elif not active:
                notes.year("{years}: separate annual-bonus taxation expired on "
                           f"{pol.effective_to}; bonus taxed with comprehensive income", cal)
            if active:
                for k, b in bonuses:
                    st = bonus_separate_tax(b, pol.monthly_brackets)
                    total = progressive(other + job + all_bonus - b - deductions, brackets) + st
                    if total < best:
                        best, k_sep, sep_tax = total, k, st
        rest = best - sep_tax - progressive(other - deductions, brackets)
        shares = [s[1] + (s[2] if k != k_sep else 0.0) for k, s in enumerate(segs)]
        whole = sum(shares)
        taxable = other + job + all_bonus - (segs[k_sep][2] if k_sep is not None else 0.0) \
            - deductions
        for k, s in enumerate(segs):
            t = int(s[0])
            tax[t] += (rest * shares[k] / whole if whole > 0 else 0.0) + (
                sep_tax if k == k_sep else 0.0)
            comp_taxable[t] = taxable
            if s[2] > 0:
                method[t] = "separate" if k == k_sep else "combined"
        if k_sep is not None and isinstance(pick.scenario, str) and pick.scenario == "base":
            assert pol is not None and pol.monthly_brackets
            b = segs[k_sep][2]
            notch = bonus_notch(b, pol.monthly_brackets)
            if notch:
                _add(notes, f"{offer.id} year {int(segs[k_sep][0])}: bonus {b:,.0f} is just above "
                     f"the {notch[0]:,.0f} separate-taxation threshold; it nets "
                     f"{notch[1]:,.0f} less than a bonus at the threshold")
    fee = offer.compensation.income_type == "service_fee"
    for y in years:
        y.income_tax = tax.get(y.t, 0.0)
        y.bonus_method = "service fee" if fee else method.get(y.t, "combined")
    return comp_taxable


def _equity_tax(offer: Offer, rules: RuleBook | None, profile: Profile, y: Year,
                comp_taxable: float, notes: Notes) -> float:
    eq = offer.equity
    assert eq is not None
    value = y.equity_vest_value
    if value <= 0:
        return 0.0
    treatment = eq.tax_treatment
    if treatment == "flat" or offer.jurisdiction == "flat":
        rate = eq.flat_tax_rate
        if rate is None and offer.flat_tax is not None:
            rate = offer.flat_tax.equity_tax_rate
            if rate is None:
                rate = offer.flat_tax.income_tax_rate
        if rate is None:
            raise ValueError(f"{offer.id}: equity tax_treatment 'flat' needs flat_tax_rate")
        return value * rate
    assert rules is not None
    iit, _ = rules.iit_for(y.year)
    if treatment == "auto":
        treatment = "listed_separate" if eq.listed else "private_deferral"
    if treatment == "private_deferral":
        pol = iit.policies["private_equity_deferral"]
        assert pol.rate is not None
        return value * pol.rate
    pol = iit.policies["listed_equity_separate"]
    if pol.active(y.year) or profile.tax.assume_expiring_policies_extended:
        return progressive(value, iit.annual_brackets)
    notes.year(f"{{years}}: listed equity separate taxation expired on {pol.effective_to}; "
               "vested equity taxed at the margin of comprehensive income", y.year)
    return (progressive(comp_taxable + value, iit.annual_brackets)
            - progressive(comp_taxable, iit.annual_brackets))
