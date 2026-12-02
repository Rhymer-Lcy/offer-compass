"""Turn offers + a profile into scores, constraint verdicts and a ranking.

Method (see docs/methodology.md):

1. Each offer is projected under three coherent scenarios: pessimistic (every range at its bad
   end), base, optimistic. Every metric therefore has a band (pessimistic, base, optimistic).
2. Hard constraints screen offers first (non-compensatory). A constraint passes when even the
   pessimistic end satisfies it, fails when even the optimistic end violates it, and is
   "uncertain" otherwise.
3. Each criterion is mapped to a 0-100 value: numeric criteria by a value function between a
   worst and a best anchor; rating criteria by (rating - 1) / 4 x 100, averaged with
   sub-weights. Missing ratings are an explicit [1, 5] range, not a silent default.
4. Weights come from swing points. The total is additive, so contributions are exact.
5. The point score moves from the base case toward the pessimistic end by the profile's
   pessimism coefficient (derived from a certainty-equivalent question).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .finance import Projection, fx_directions, fx_rate, pick_rates, project, render_notes
from .models import Constraint, Criterion, Offer, Profile, unknown_rating
from .quantity import SCENARIOS, Picker, Q, Source
from .rules import RuleBook, load_rules

Triple = tuple[float, float, float]


@dataclass
class OfferData:
    offer: Offer
    numbers: dict[str, Triple]
    texts: dict[str, str]
    rating_sources: dict[str, Source]
    projections: dict[str, Projection]
    stress: dict[str, Projection]
    notes: list[str]
    rules_used: list[str]


@dataclass
class CriterionResult:
    key: str
    weight: float
    lo: float
    mid: float
    hi: float
    point: float
    leaves: dict[str, Triple] = field(default_factory=dict)  # rating sub-criteria values


@dataclass
class ConstraintResult:
    label: str
    status: str  # pass / fail / uncertain / unknown
    detail: str
    excludes: bool


@dataclass
class OfferResult:
    offer_id: str
    name: str
    criteria: dict[str, CriterionResult]
    lo: float
    mid: float
    hi: float
    point: float
    constraints: list[ConstraintResult]
    excluded: bool
    rank: int | None = None
    gaps: list[str] = field(default_factory=list)  # material missing information
    provisional: list[str] = field(default_factory=list)  # placeholder inputs
    advisories: list[str] = field(default_factory=list)  # caveats that do not block

    @property
    def ready(self) -> bool:
        return not self.gaps and not self.provisional


@dataclass
class Anchor:
    worst: float
    best: float
    local: bool
    shape: float
    extrapolate: bool = False


@dataclass
class Evaluation:
    profile: Profile
    offers: dict[str, OfferData]
    results: list[OfferResult]
    anchors: dict[str, Anchor]
    weights: dict[str, float]
    pessimism: float
    notes: list[str]
    robustness: dict = field(default_factory=dict)
    lambdas: dict[str, float] = field(default_factory=dict)


# ------------------------------------------------------------------------- metrics


class Evaluator:
    def __init__(self, profile: Profile, offers: list[Offer], rules: RuleBook | None = None):
        ids = [o.id for o in offers]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate offer ids: {sorted(i for i in ids if ids.count(i) > 1)}")
        if not offers:
            raise ValueError("no offers to evaluate")
        self.profile = profile
        self.offers = offers
        self.rules = rules if rules is not None else load_rules("cn")
        self.weights = profile.weights()
        self.pessimism = profile.risk_attitude.coefficient()
        self.lambdas = {k: profile.risk_attitude.for_domain(c.risk_domain or "general")
                        for k, c in profile.criteria.items()}
        self.anchors: dict[str, Anchor] = {}
        self._fx_directions: dict[tuple[str, str], dict[str, bool]] = {}
        self.root = link_variants(offers)
        self._unknowns: dict[tuple[str, str, str], Q] = {}

    def directions(self, offer: Offer, scenario: str = "base") -> dict[str, bool]:
        """Exchange-rate directions of an offer in a scenario, measured once (see
        `fx_directions`); samples use the base-case directions, which only matter for the
        scenario ends."""
        scenario = scenario if scenario in SCENARIOS else "base"
        key = (offer.id, scenario)
        if key not in self._fx_directions:
            rules = self.rules if offer.jurisdiction == "cn" else None
            self._fx_directions[key] = fx_directions(self.profile, offer, rules, scenario)
        return self._fx_directions[key]

    # one scenario -> flat metric dict
    def metrics(self, offer: Offer, pick: Picker, extra_annual_cash: float = 0.0,
                with_stress: bool = True) -> tuple[dict[str, float], Projection, Projection | None]:
        p = self.profile
        rules = self.rules if offer.jurisdiction == "cn" else None
        rates = pick_rates(p, offer, pick, self.directions(offer, pick.scenario))
        proj = project(offer, p, rules, pick, extra_annual_cash=extra_annual_cash, rates=rates)
        m = proj.metrics()
        stress = None
        if with_stress:
            stress = project(offer, p, rules, pick, months_limit=p.stress.tenure_months,
                             extra_annual_cash=extra_annual_cash, rates=rates)
            for name in ("net_value", "cash_savings", "disposable_cash", "severance",
                         "equity_valued"):
                m[f"stress.{name}"] = stress.total(name)
        # Guaranteed floor: the same scenario without any variable bonus that is not guaranteed.
        comp = offer.compensation
        variable = (comp.performance_bonus_months, comp.performance_bonus_amount)
        floor = proj
        if any(q is not None for q in variable) and comp.performance_bonus_certainty != "guaranteed":
            floor = project(offer, p, rules, pick, extra_annual_cash=extra_annual_cash,
                            rates=rates, floor=True)
        m["floor.year1.disposable_cash"] = floor.years[0].disposable_cash
        m["floor.year1.gross_cash"] = floor.years[0].gross_cash
        m["floor.total.disposable_cash"] = floor.total("disposable_cash")
        m["floor.pv.cash_savings"] = floor.pv("cash_savings")
        m["floor.pv.net_value"] = floor.pv("net_value")
        w = offer.workload
        hours = pick(w.weekly_hours, benefit=False)  # each input drawn once, reused below
        sprint_hours = (pick(w.sprint_weekly_hours, benefit=False)
                        if w.sprint_weekly_hours is not None else hours)
        around = (2.0 * pick(w.commute_minutes_one_way, benefit=False) * w.office_days_per_week
                  / 60.0 + pick(w.extra_hours_per_week, benefit=False))
        weekly = hours + around
        sprint = sprint_hours + around
        share = w.sprint_weeks_per_year / 52.0
        average = (1.0 - share) * weekly + share * sprint
        workdays = w.annual_workdays or (
            self.rules.labour.annual_workdays
            if offer.jurisdiction == "cn" and self.rules.labour else 250.0)
        annual_hours = average * max(workdays - w.paid_leave_days, 1.0) / 5.0
        m["workload.weekly_time"] = weekly
        m["workload.sprint_weekly_time"] = sprint
        m["workload.average_weekly_time"] = average
        # Low-value and night hours are part of the week's hours: a draw above the hours drawn
        # for the same scenario or sample is capped there, so ranges can overlap safely.
        low_value = min(pick(w.low_value_hours_per_week, benefit=False), hours)
        night = min(pick(w.night_hours_per_week, benefit=False), hours)
        m["workload.night_hours"] = night
        m["workload.burden"] = ((1.0 - share) * burden(p, weekly, low_value, night=night)
                                + share * burden(p, sprint, low_value, chronic=False,
                                                 night=night))
        m["workload.effective_hours"] = hours - low_value
        m["workload.annual_hours"] = annual_hours
        m["workload.effective_hourly"] = m["year1.disposable_cash"] / annual_hours
        cash = sum(proj.evidence.values())
        m["evidence.year1_written_share"] = (proj.evidence.get("verified", 0.0) / cash
                                             if cash > 0 else 0.0)
        m["evidence.year1_guaranteed_share"] = (proj.certainty.get("guaranteed", 0.0) / cash
                                                if cash > 0 else 0.0)
        floor_cash = sum(proj.floor_evidence.values())
        m["evidence.floor_written_share"] = (proj.floor_evidence.get("verified", 0.0) / floor_cash
                                             if floor_cash > 0 else 0.0)
        if offer.equity is not None:
            eq = offer.equity
            unit = fx_rate(p, eq.currency or offer.currency, p.base_currency, rates)
            price = pick(eq.price_per_unit) * unit
            m["equity.paper_value"] = eq.units * max(price - eq.strike_price * unit, 0.0)
        else:
            m["equity.paper_value"] = 0.0
        nv = m["pv.net_value"]
        m["equity.share_of_net_value"] = m["pv.equity_valued"] / nv if nv > 0 else 0.0
        for group, crit in p.criteria.items():
            if crit.metric is None:
                for sub in crit.sub:
                    m[f"rating.{group}.{sub}"] = pick(self.rating(offer, group, sub))
        for group, subs in offer.ratings.items():
            for sub, q in subs.items():
                m.setdefault(f"rating.{group}.{sub}", pick(q or self._unknown()))
        for k, val in offer.facts.items():
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                m[f"fact.{k}"] = float(val)
            elif isinstance(val, bool):
                m[f"fact.{k}"] = 1.0 if val else 0.0
        if offer.contract.noncompete_months is not None:
            m["contract.noncompete_months"] = offer.contract.noncompete_months
        m["contract.statutory_violations"] = float(
            sum(1 for kind, _ in contract_checks(offer, self.rules) if kind == "violation"))
        if offer.contract.term_years is not None:
            m["contract.term_years"] = offer.contract.term_years
        return m, proj, stress

    def _unknown(self) -> Q:
        return unknown_rating(self.profile.missing.rating_base)

    def rating(self, offer: Offer, group: str, sub: str) -> Q:
        """The offer's rating, or one placeholder per employer and sub-criterion: package
        variants of one employer then share the draw of a rating neither has entered."""
        q = offer.ratings.get(group, {}).get(sub)
        if q is not None:
            return q
        key = (self.root.get(offer.id, offer.id), group, sub)
        if key not in self._unknowns:
            self._unknowns[key] = self._unknown()
        return self._unknowns[key]

    def gather(self, offer: Offer) -> OfferData:
        per: dict[str, dict[str, float]] = {}
        projs: dict[str, Projection] = {}
        stresses: dict[str, Projection] = {}
        extra_notes: list[str] = []
        for s in SCENARIOS:
            m, proj, stress = self.metrics(offer, Picker(s))
            if s != "base":
                m, proj, stress = self._extreme_bonus(offer, s, m, proj, stress, extra_notes)
            per[s] = m
            projs[s] = proj
            assert stress is not None
            stresses[s] = stress
        keys = set(per["base"])
        numbers = {k: (per["pessimistic"][k], per["base"][k], per["optimistic"][k]) for k in keys}
        texts = {"offer.city": offer.city or "none", "offer.jurisdiction": offer.jurisdiction,
                 "offer.currency": offer.currency}
        for k, val in offer.facts.items():
            if isinstance(val, str):
                texts[f"fact.{k}"] = val
        sources: dict[str, Source] = {}
        for group, crit in self.profile.criteria.items():
            for sub in crit.sub:
                sources[f"{group}.{sub}"] = self.rating(offer, group, sub).source
        b, s = projs["base"], stresses["base"]
        yearly = {k: list(v) for k, v in b.yearly_notes.items()}
        for k, v in s.yearly_notes.items():
            yearly.setdefault(k, []).extend(v)
        plain = b.plain_notes + [n for n in s.plain_notes if n not in b.plain_notes]
        notes = render_notes(plain, yearly) + extra_notes + [
            f"{kind}: {msg}" for kind, msg in contract_checks(offer, self.rules)]
        return OfferData(offer, numbers, texts, sources, projs, stresses, notes,
                         projs["base"].rules_used)

    def _extreme_bonus(self, offer: Offer, scenario: str, m, proj, stress, notes: list[str]):
        """Make the pessimistic (optimistic) scenario the true minimum (maximum) over the range
        of the variable bonus. Separate annual-bonus taxation has thresholds at which one more
        yuan of bonus costs thousands in tax, so a bonus just above a threshold inside the range
        can leave less than the low end. Every threshold crossing inside the range (at the
        threshold and one fen above it, for each year of the horizon) is evaluated and the worst
        (best) present value of net economic value is kept; the report says when that happened.
        This bounds that metric over the bonus range with every other input at its scenario end;
        it is not a proof of a global bound (see docs/methodology.md, section 2)."""
        comp = offer.compensation
        q = comp.performance_bonus_months or comp.performance_bonus_amount
        if offer.jurisdiction != "cn" or comp.income_type != "wages" or q is None \
                or q.low == q.high:
            return m, proj, stress
        pol = self.rules.iit_for(self.profile.start_year)[0].policies.get("annual_bonus_separate")
        if pol is None or not pol.monthly_brackets:
            return m, proj, stress
        pick = Picker(scenario)
        unit = fx_rate(self.profile, offer.currency, "CNY",
                       pick_rates(self.profile, offer, pick, self.directions(offer, scenario)))
        base0 = pick(comp.monthly_base) * unit
        raise_ = pick(comp.annual_raise, default=0.0)
        guaranteed = pick(comp.guaranteed_bonus) * unit
        candidates = set()
        for t in range(1, self.profile.horizon_years + 1):
            growth = (1.0 + raise_) ** (t - 1)
            fixed = (comp.months_per_year - 12) * base0 * growth + guaranteed
            for b in pol.monthly_brackets:
                if b.upto is None:
                    continue
                # at the threshold, and one fen (the smallest unit of money) above it
                for total in (12 * b.upto, 12 * b.upto + 0.01):
                    perf = total - fixed
                    v = (perf / (base0 * growth) if comp.performance_bonus_months is not None
                         else perf / (unit * growth))
                    if q.low < v < q.high:
                        candidates.add(v)
        sign = 1.0 if scenario == "optimistic" else -1.0
        best, chosen = sign * m["pv.net_value"], None
        for v in sorted(candidates):
            m2, p2, s2 = self.metrics(offer, Picker(scenario, pinned={id(q): v}))
            if sign * m2["pv.net_value"] > best + 1e-6:
                best, chosen, m, proj, stress = sign * m2["pv.net_value"], v, m2, p2, s2
        if chosen is not None:
            unit_txt = "months" if comp.performance_bonus_months is not None else offer.currency
            notes.append(f"{offer.id}: the {scenario} scenario uses a variable bonus of "
                         f"{chosen:,.4g} {unit_txt} rather than the end of its range: at that point "
                         "separate annual-bonus taxation makes the outcome "
                         + ("worse" if sign < 0 else "better") + " than at the end")
        return m, proj, stress

    # ------------------------------------------------------------------- scoring

    def set_anchors(self, data: dict[str, OfferData]) -> list[str]:
        notes = []
        for key, c in self.profile.criteria.items():
            if c.metric is None:
                continue
            if c.default is None and any(c.metric not in d.numbers for d in data.values()):
                raise KeyError(f"criterion '{key}': unknown metric '{c.metric}' (missing for some "
                               "offers; set a default in the criterion if that is intended)")
            if c.worst is not None and c.best is not None:
                self.anchors[key] = Anchor(c.worst, c.best, False, c.shape, c.extrapolate)
                if not c.extrapolate:
                    lo, hi = sorted((c.worst, c.best))
                    out = sorted(oid for oid, d in data.items()
                                 if any(x < lo or x > hi
                                        for x in d.numbers.get(c.metric, (c.default,) * 3)
                                        if x is not None))
                    if out:
                        notes.append(
                            f"criterion '{key}': {', '.join(out)} reach beyond the anchors "
                            f"({_fmt(c.worst)} to {_fmt(c.best)}) in at least one scenario; scores "
                            "are clamped there, so differences beyond an anchor do not count. "
                            "Widen the anchors, or set extrapolate: true for a linear criterion.")
                continue
            trios = [d.numbers.get(c.metric, (c.default,) * 3) for d in data.values()]
            lows = [min(x) for x in trios]
            highs = [max(x) for x in trios]
            lo, hi = min(lows), max(highs)
            if lo == hi:
                self.anchors[key] = Anchor(lo, hi, True, c.shape)
                notes.append(f"criterion '{key}': every offer has the same {c.metric} "
                             f"({_fmt(lo)}), so it scores a neutral 50 and cannot change the "
                             "ranking")
                continue
            if c.higher_is_better:
                self.anchors[key] = Anchor(lo, hi, True, c.shape)
            else:
                self.anchors[key] = Anchor(hi, lo, True, c.shape)
            notes.append(
                f"criterion '{key}' uses a local scale ({_fmt(lo)} to {_fmt(hi)} across these "
                "offers); its weight then means 'importance of this range'. Set worst/best "
                "anchors in the profile to make scores comparable across runs."
            )
        return notes

    def value(self, key: str, c: Criterion, m: dict[str, float]) -> float:
        if c.metric is not None:
            a = self.anchors[key]
            x = m.get(c.metric, c.default)
            if x is None:
                raise KeyError(f"criterion '{key}': metric '{c.metric}' missing")
            return value_function(x, a.worst, a.best, a.shape, a.extrapolate)
        total = sum(c.sub.values())
        return sum(w / total * (m[f"rating.{key}.{sub}"] - 1.0) / 4.0 * 100.0
                   for sub, w in c.sub.items())

    def criterion_values(self, m: dict[str, float]) -> dict[str, float]:
        return {k: self.value(k, c, m) for k, c in self.profile.criteria.items()}

    def total(self, values: dict[str, float], weights: dict[str, float] | None = None) -> float:
        w = weights or self.weights
        return sum(w[k] * v for k, v in values.items())

    def point(self, lo: float, mid: float, hi: float, lam: float | None = None) -> float:
        lam = self.pessimism if lam is None else lam
        return mid - lam * (mid - lo) if lam >= 0 else mid + (-lam) * (hi - mid)

    def score_scenarios(self, metrics: list[dict[str, float]],
                        sources: dict[str, Source] | None = None):
        """Metrics for (pessimistic, base, optimistic) -> per-criterion (lo, mid, hi, point)
        and weighted totals (lo, mid, hi, point). Each criterion applies the pessimism of its
        own risk domain; the total point is the weighted sum of points.

        Missing information is never rewarded: in a rated criterion whose coefficient is
        negative (upside-seeking), each sub-criterion is scored separately and an unrated one
        (source 'unknown') uses a coefficient floored at 0, so a less transparent offer cannot
        score higher merely because its range is wider."""
        vals = [self.criterion_values(m) for m in metrics]
        per = {}
        for key, c in self.profile.criteria.items():
            trio = [v[key] for v in vals]
            lo, hi = min(trio), max(trio)
            mid = min(max(vals[1][key], lo), hi)
            lam = self.lambdas[key]
            if lam < 0 and c.metric is None:
                total = sum(c.sub.values())
                pt = 0.0
                for sub, w in c.sub.items():
                    r = [(m[f"rating.{key}.{sub}"] - 1.0) / 4.0 * 100.0 for m in metrics]
                    s_lo, s_hi = min(r), max(r)
                    s_mid = min(max(r[1], s_lo), s_hi)
                    unknown = (sources or {}).get(f"{key}.{sub}") == Source.UNKNOWN
                    pt += w / total * self.point(s_lo, s_mid, s_hi, 0.0 if unknown else lam)
            else:
                pt = self.point(lo, mid, hi, lam)
            per[key] = (lo, mid, hi, pt)
        w = self.weights
        totals = tuple(sum(w[k] * per[k][i] for k in per) for i in range(4))
        return per, totals


LINKED_SECTIONS = ("compensation", "social_insurance", "benefits", "equity", "workload",
                   "living_costs")


def link_variants(offers: list[Offer]) -> dict[str, str]:
    """Offer id -> id of its employer's original offer (`variant_of`). A variant's inputs that
    equal the original's at the same place are replaced by the original's objects, so a
    sample draws them once for both packages. Values never change, only object identity."""
    by_id = {o.id: o for o in offers}
    root = {o.id: o.id for o in offers}
    for o in offers:
        if o.variant_of is None:
            continue
        base = by_id.get(o.variant_of)
        if base is None or base is o:
            raise ValueError(f"{o.id}: variant_of names no other offer in this evaluation "
                             f"({o.variant_of!r})")
        if base.variant_of is not None:
            raise ValueError(f"{o.id}: variant_of must name the original offer, not the "
                             f"variant {base.id!r}")
        root[o.id] = base.id
        for section in LINKED_SECTIONS:
            mine, theirs = getattr(o, section), getattr(base, section)
            if mine is None or theirs is None:
                continue
            for name in type(mine).model_fields:
                q, r = getattr(mine, name), getattr(theirs, name)
                if isinstance(q, Q) and isinstance(r, Q) and q == r and q is not r:
                    setattr(mine, name, r)
        for group, subs in o.ratings.items():
            for sub, q in subs.items():
                r = base.ratings.get(group, {}).get(sub)
                if q is not None and r is not None and q == r:
                    subs[sub] = r
    return root


def burden(profile: Profile, weekly_time: float, low_value_hours: float,
           chronic: bool = True, night: float = 0.0) -> float:
    """Weekly time burden in equivalent hours.

    Low-value hours (inefficient overtime, face-time) count `low_value_weight` times; every hour
    of total weekly time above `overload_threshold` counts `overload_multiplier` times, so
    sustained overwork costs more than proportionally. Sprint weeks (`chronic=False`) use
    `sprint_overload_multiplier` instead (1 by default), so a time-limited crunch is counted
    once, linearly, rather than as chronic overload as well. Hours worked at night local
    time (time-zone overlap) count `night_hour_weight` times. Neutral parameters return
    weekly_time."""
    wm = profile.workload_model
    b = weekly_time + (wm.low_value_weight - 1.0) * max(low_value_hours, 0.0)
    b += (wm.night_hour_weight - 1.0) * max(night, 0.0)
    factor = wm.overload_multiplier if chronic else wm.sprint_overload_multiplier
    if wm.overload_threshold is not None and weekly_time > wm.overload_threshold:
        b += (factor - 1.0) * (weekly_time - wm.overload_threshold)
    return b


def value_function(x: float, worst: float, best: float, shape: float = 0.0,
                   extrapolate: bool = False) -> float:
    """0 at `worst`, 100 at `best`, clamped; `shape` > 0 gives diminishing returns. With
    `extrapolate` (linear only) the scale continues beyond the anchors.

    A degenerate scale (worst == best: every offer is identical on this metric) scores a
    neutral 50, so the criterion shifts all offers equally and cannot change the ranking."""
    if best == worst:
        return 50.0
    u = (x - worst) / (best - worst)
    if extrapolate:
        return 100.0 * u
    u = max(0.0, min(1.0, u))
    if abs(shape) > 1e-9:
        u = (1.0 - math.exp(-shape * u)) / (1.0 - math.exp(-shape))
    return 100.0 * u


def _fmt(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:,.2f}"


def contract_checks(offer: Offer, rules: RuleBook) -> list[tuple[str, str]]:
    """Labour-law checks for China offers, as (kind, message) with kind 'violation' (the terms
    as stated breach a statutory rule) or 'warning' (something to clarify in writing). The
    number of violations is the metric `contract.statutory_violations`. Not legal advice."""
    out: list[tuple[str, str]] = []
    lab = rules.labour if offer.jurisdiction == "cn" else None
    if lab is None:
        return out
    c, comp = offer.contract, offer.compensation
    if (offer.social_insurance.base == "none" and comp.income_type == "wages"
            and offer.city is not None):
        out.append(("violation", f"{offer.id}: a local wage employee without social insurance "
                    "or housing fund contributions (employers must contribute)"))
    if comp.probation_months and comp.probation_pay_ratio < lab.probation_pay_floor:
        out.append(("violation", f"{offer.id}: probation pay {comp.probation_pay_ratio:.0%} is "
                    f"below the statutory floor of {lab.probation_pay_floor:.0%} of the agreed "
                    "wage"))
    if comp.probation_months and c.term_years is not None:
        limit = 0.0
        for term, months in sorted(((float(k), v) for k, v in lab.probation_max_months.items())):
            if c.term_years >= term:
                limit = months
        if comp.probation_months > limit:
            out.append(("violation", f"{offer.id}: probation of {comp.probation_months} months "
                        f"exceeds the statutory maximum of {limit:g} for a {c.term_years:g}-year "
                        "contract"))
    absolute = max(lab.probation_max_months.values())
    if comp.probation_months > absolute and c.term_years is None:
        out.append(("violation", f"{offer.id}: probation of {comp.probation_months} months "
                    f"exceeds the statutory maximum of {absolute:g} for any contract term"))
    elif comp.probation_months and c.term_years is None:
        need = min(float(k) for k, v in lab.probation_max_months.items()
                   if v >= comp.probation_months)
        out.append(("warning", f"{offer.id}: probation of {comp.probation_months} months but no "
                    f"contract term stated; it is lawful only with a fixed term of at least "
                    f"{need:g} years or an open-ended contract - confirm the term"))
    nc = c.noncompete_months or 0.0
    if nc > lab.noncompete_max_months:
        out.append(("violation", f"{offer.id}: non-compete of {c.noncompete_months:g} months "
                    f"exceeds the statutory maximum of {lab.noncompete_max_months:g}"))
    if nc > 0 and c.noncompete_compensation_ratio is None:
        out.append(("warning", f"{offer.id}: non-compete without stated compensation; the "
                    f"judicial default is {lab.noncompete_default_compensation_ratio:.0%} of the "
                    "average wage of the last 12 months - get the amount in writing"))
    return out


# ------------------------------------------------------------------- readiness


PLACEHOLDER = (Source.UNKNOWN, Source.ASSUMPTION)
MATERIAL_WEIGHT = 0.01  # a placeholder rating below this share of the weight is only an advisory
OFFER_SECTIONS = ("compensation", "social_insurance", "benefits", "equity", "workload",
                  "living_costs")
FRIENDLY = {
    "workload.weekly_hours": "weekly hours",
    "workload.commute_minutes_one_way": "commute",
    "workload.low_value_hours_per_week": "low-value hours",
    "workload.night_hours_per_week": "night hours",
    "living_costs.rent_monthly": "rent",
    "living_costs.other_monthly": "other living costs",
    "compensation.monthly_base": "base salary",
    "compensation.performance_bonus_months": "variable bonus",
    "compensation.performance_bonus_amount": "variable bonus",
}


def offer_inputs(o: Offer):
    """Every quantity entered in an offer, as (section.field, Q)."""
    for section in OFFER_SECTIONS:
        model = getattr(o, section)
        if model is None:
            continue
        for name in type(model).model_fields:
            q = getattr(model, name)
            if isinstance(q, Q):
                yield f"{section}.{name}", q


def readiness(profile: Profile, weights: dict[str, float], d: OfferData,
              cons: list[ConstraintResult]) -> tuple[list[str], list[str], list[str]]:
    """(missing, provisional, advisories) for one offer.

    missing: material information not entered (an unset field is not a zero: write 0 when a
    cost is known to be zero) or unresolved constraints. provisional: material inputs that are
    still placeholders (source `assumption` or `unknown`). advisories: caveats that do not block
    a decision on their own, such as city rules not fully verified. An offer is decision-ready
    only when nothing is missing or provisional; values are never filled in."""
    o = d.offer
    comp, lc, w = o.compensation, o.living_costs, o.workload
    missing: list[str] = []
    provisional: list[str] = []
    advisories: list[str] = []
    if lc.rent_monthly is None:
        missing.append("rent not entered (0 if none)")
    if lc.other_monthly is None:
        missing.append("other living costs not entered (0 if none)")
    if w.office_days_per_week > 0 and w.commute_minutes_one_way is None:
        missing.append("commute not entered")
    unrated = sum(weights[key] * sw / sum(c.sub.values())
                  for key, c in profile.criteria.items() if c.metric is None
                  for sub, sw in c.sub.items()
                  if d.rating_sources[f"{key}.{sub}"] == Source.UNKNOWN)
    if unrated > 1e-9:
        missing.append(f"{unrated:.0%} of the total weight rests on unrated sub-criteria")
    bonus = comp.performance_bonus_months or comp.performance_bonus_amount
    if bonus is not None:
        if comp.performance_bonus_certainty == "unknown":
            missing.append("variable bonus certainty unknown (guaranteed, target or discretionary)")
        elif comp.performance_bonus_certainty != "guaranteed" \
                and not comp.performance_bonus_conditions.strip():
            missing.append("variable bonus payment conditions not stated")
    if comp.probation_months and o.contract.term_years is None:
        missing.append("contract term not stated (it limits the lawful probation)")
    for c in cons:
        if c.status in ("uncertain", "unknown"):
            missing.append(f"to verify: {c.label}")
        elif c.status == "review":
            missing.append(f"review: {c.label}")
    untagged = 0
    for path, q in offer_inputs(o):
        if q.source in PLACEHOLDER:
            provisional.append(f"{FRIENDLY.get(path, path)} ({q.source.value})")
        elif q.source == Source.UNSPECIFIED and (q.base or q.high):
            untagged += 1
    for group, subs in o.ratings.items():
        crit = profile.criteria.get(group)
        for sub, q in subs.items():
            if q is None or q.source not in PLACEHOLDER:
                continue
            share = (weights.get(group, 0.0) * crit.sub.get(sub, 0.0) / sum(crit.sub.values())
                     if crit is not None and crit.sub else 0.0)
            text = f"rating {group}.{sub} ({q.source.value}, {share:.0%} of the weight)"
            (provisional if share >= MATERIAL_WEIGHT else advisories).append(text)
    if untagged:
        advisories.append(f"{untagged} numeric input(s) carry no source tag")
    if any("are marked '" in n for n in d.notes):
        advisories.append("city contribution rules not fully verified (see notes)")
    if comp.performance_bonus_certainty == "guaranteed" and bonus is not None \
            and bonus.source != Source.VERIFIED:
        advisories.append("bonus classed as guaranteed but not in writing")
    return missing, provisional, advisories


# ------------------------------------------------------------------- constraints


def check_constraint(c: Constraint, d: OfferData) -> ConstraintResult:
    """pass / fail / uncertain (the range straddles the bound) / unknown (no information) /
    n/a (a `when` condition does not hold) / review (a violated `on_fail: review` limit).
    Only 'fail', or 'uncertain'/'unknown' under `strict`, excludes an offer; insufficient
    information is flagged, never decided."""
    r = _check(c, d)
    if c.on_fail == "review":
        status = "review" if r.status == "fail" else r.status
        return ConstraintResult(r.label, status, r.detail, False)
    return r


def _check(c: Constraint, d: OfferData) -> ConstraintResult:
    label = c.label or _describe(c)
    if c.when is not None:
        if c.when not in d.numbers:
            if c.when_missing == "verify":
                return ConstraintResult(label, "unknown",
                                        f"applicability unresolved: {c.when} not set", c.strict)
            return ConstraintResult(label, "n/a", f"{c.when} not set: assumed not applicable",
                                    False)
        if d.numbers[c.when][1] <= 0:
            return ConstraintResult(label, "n/a", f"{c.when} = 0: not applicable", False)
    if c.in_ is not None:
        val = d.texts.get(c.metric)
        if val is None:
            return ConstraintResult(label, "unknown", f"{c.metric} not given", c.strict)
        ok = val in c.in_
        return ConstraintResult(label, "pass" if ok else "fail", f"{c.metric} = {val}", not ok)
    if c.metric not in d.numbers:
        return ConstraintResult(label, "unknown", f"{c.metric} not given", c.strict)
    lo, hi = min(d.numbers[c.metric]), max(d.numbers[c.metric])
    worst_ok = (c.min is None or lo >= c.min) and (c.max is None or hi <= c.max)
    best_ok = (c.min is None or hi >= c.min) and (c.max is None or lo <= c.max)
    span = _fmt(lo) if lo == hi else f"{_fmt(lo)} to {_fmt(hi)}"
    if worst_ok:
        return ConstraintResult(label, "pass", span, False)
    if not best_ok:
        return ConstraintResult(label, "fail", span, True)
    return ConstraintResult(label, "uncertain", span, c.strict)


def _describe(c: Constraint) -> str:
    parts = []
    if c.min is not None:
        parts.append(f">= {_fmt(c.min)}")
    if c.max is not None:
        parts.append(f"<= {_fmt(c.max)}")
    if c.in_ is not None:
        parts.append("in " + ", ".join(c.in_))
    return f"{c.metric} " + " and ".join(parts)


# ------------------------------------------------------------------- entry point


def evaluate(profile: Profile, offers: list[Offer], rules: RuleBook | None = None,
             robustness: bool = True) -> Evaluation:
    ev = Evaluator(profile, offers, rules)
    data = {o.id: ev.gather(o) for o in offers}
    notes = ev.set_anchors(data)
    for key, lam in ev.lambdas.items():
        if lam < 0:
            notes.append(f"criterion '{key}' has a negative pessimism coefficient ({lam:.2f}, "
                         "risk seeking): its point score leans toward the optimistic end")
    results = []
    for oid, d in data.items():
        per = {s: {k: v[i] for k, v in d.numbers.items()} for i, s in enumerate(SCENARIOS)}
        scored, (lo_t, mid_t, hi_t, point_t) = ev.score_scenarios(
            [per[s] for s in SCENARIOS], d.rating_sources)
        crits = {}
        for key, c in profile.criteria.items():
            lo, mid, hi, pt = scored[key]
            leaves = {}
            if c.metric is None:
                for sub in c.sub:
                    r = d.numbers[f"rating.{key}.{sub}"]
                    leaves[sub] = tuple((x - 1.0) / 4.0 * 100.0 for x in r)
            crits[key] = CriterionResult(key, ev.weights[key], lo, mid, hi, pt, leaves)
        cons = [check_constraint(c, d) for c in profile.constraints]
        excluded = any(c.excludes for c in cons)
        results.append(OfferResult(oid, d.offer.name, crits, lo_t, mid_t, hi_t, point_t,
                                   cons, excluded))
        results[-1].gaps, results[-1].provisional, results[-1].advisories = readiness(
            profile, ev.weights, d, cons)
    ranked = sorted(results, key=lambda r: (r.excluded, -r.point, r.offer_id))
    for i, r in enumerate(x for x in ranked if not x.excluded):
        r.rank = i + 1
    evaluation = Evaluation(profile, data, ranked, ev.anchors, ev.weights, ev.pessimism, notes,
                            lambdas=dict(ev.lambdas))
    if robustness:
        from .robustness import analyse

        evaluation.robustness = analyse(ev, evaluation)
    return evaluation
