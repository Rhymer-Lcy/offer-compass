"""How fragile is the ranking?

* weight break-even: for each criterion, the weight at which the leader would lose first place
  (other weights rescaled proportionally). Exact for an additive model.
* cash break-even: extra disposable cash per year a challenger would need to tie the leader.
* implied trade-off: what the weights say one weekly hour is worth, compared with what the
  person said directly - a consistency check on the elicited weights.
* Monte Carlo (seeded, so reproducible): the share of samples in which each offer comes first
  when inputs vary within their stated ranges (triangular), when weights are perturbed
  (Dirichlet), and both. Shared uncertainties (exchange rates, personal valuation factors) are
  drawn once per sample for all offers; each offer's own inputs are drawn independently; an
  exact tie is split equally. This is stability under the stated ranges, not a probability that
  an offer is "really" best.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from .quantity import SCENARIOS, Picker

if TYPE_CHECKING:
    from .evaluate import Anchor, Evaluation, Evaluator, OfferResult
    from .models import Profile


def analyse(ev: Evaluator, evaluation: Evaluation) -> dict:
    eligible = [r for r in evaluation.results if not r.excluded]
    out: dict = {"eligible": [r.offer_id for r in eligible]}
    if len(eligible) >= 2:
        out["weight_breakeven"] = weight_breakeven(ev, eligible)
        out["cash_breakeven"] = cash_breakeven(ev, evaluation, eligible)
    out["tradeoffs"] = implied_tradeoffs(ev.profile, ev.weights, ev.anchors)
    out["swing_values"] = swing_values(ev.profile, ev.weights, ev.anchors)
    if len(eligible) >= 2 and ev.profile.robustness.samples > 0:
        out["monte_carlo"] = monte_carlo(ev, evaluation, eligible)
    if ev.profile.robustness.horizons:
        out["horizons"] = horizon_sensitivity(ev, evaluation)
    if ev.profile.robustness.weight_sets:
        out["weight_sets"] = weight_set_sensitivity(ev, evaluation)
    if len(eligible) >= 2:
        out["missing_information"] = missing_information(ev, evaluation, eligible)
        out["frontier"] = decision_frontier(ev, evaluation, eligible)
    local = any(a.local for a in ev.anchors.values())
    if local and len(eligible) >= 2 and len(evaluation.results) >= 3:
        out["rank_reversal"] = rank_reversal(ev, evaluation)
    return out


def rank_reversal(ev: Evaluator, evaluation: Evaluation) -> dict:
    """Leave-one-out check for local scales. A local anchor is the range spanned by the offers,
    so adding or removing an offer can reorder the others (rank reversal, a known property of
    normalisation by the observed range). Remove each offer in turn and list the pairs of
    remaining eligible offers whose order flips."""
    from .evaluate import evaluate

    order = [r.offer_id for r in evaluation.results if not r.excluded]
    offers = [d.offer for d in evaluation.offers.values()]
    prof = ev.profile.model_copy(deep=True)
    prof.robustness.samples = 0
    prof.robustness.horizons = []
    flips = []
    for drop in sorted(evaluation.offers):
        alt = evaluate(prof, [o for o in offers if o.id != drop], ev.rules, robustness=False)
        pos = {r.offer_id: i for i, r in enumerate(x for x in alt.results if not x.excluded)}
        rest = [o for o in order if o != drop and o in pos]
        for i, a in enumerate(rest):
            for b in rest[i + 1:]:
                if pos[a] > pos[b]:
                    flips.append({"removed": drop, "pair": [a, b]})
    return {"local": sorted(k for k, a in ev.anchors.items() if a.local), "flips": flips}


def annuity(p: Profile, years: int) -> float:
    return sum((1 + p.discount_rate) ** -(t - 0.5) for t in range(1, years + 1))


def horizon_scale(p: Profile, metric: str, h: int) -> float:
    """Factor that keeps a fixed anchor's per-year meaning when the horizon changes from the
    profile's to `h`: present values scale with the annuity factor, totals with the years."""
    if metric.startswith("pv."):
        return annuity(p, h) / annuity(p, p.horizon_years)
    if metric.startswith("total."):
        return h / p.horizon_years
    return 1.0


def horizon_sensitivity(ev: Evaluator, evaluation: Evaluation) -> dict:
    """Re-evaluate under each alternative horizon. Local anchors are re-derived; fixed anchors on
    present-value or total metrics are rescaled (see `horizon_scale`), so the money-per-year
    exchange rate the anchors encode stays the same at every horizon."""
    from .evaluate import evaluate

    base_h = ev.profile.horizon_years
    rows: dict[int, dict] = {base_h: {r.offer_id: {"rank": r.rank, "score": r.point}
                                      for r in evaluation.results}}
    offers = [d.offer for d in evaluation.offers.values()]
    for h in ev.profile.robustness.horizons:
        if h == base_h:
            continue
        prof = ev.profile.model_copy(deep=True)
        prof.horizon_years = h
        prof.robustness.samples = 0
        prof.robustness.horizons = []
        for c in prof.criteria.values():
            if c.metric is not None and c.worst is not None and c.best is not None:
                k = horizon_scale(ev.profile, c.metric, h)
                c.worst, c.best = c.worst * k, c.best * k
        alt = evaluate(prof, offers, ev.rules, robustness=False)
        rows[h] = {r.offer_id: {"rank": r.rank, "score": r.point} for r in alt.results}
    leaders = {h: next((o for o, v in r.items() if v["rank"] == 1), None)
               for h, r in rows.items()}
    return {"base": base_h, "by_horizon": dict(sorted(rows.items())), "leaders": leaders,
            "stable": len(set(leaders.values())) == 1}


def decision_frontier(ev: Evaluator, evaluation: Evaluation,
                      eligible: list[OfferResult]) -> dict:
    """What would change the order of the leader and the runner-up?

    * ratings: for each rated criterion, the average rating shift (on every sub-criterion) the
      runner-up would need relative to the leader to tie: gap / (weight x 25), since one rating
      point is 25 value points. `rating_reach` is the largest such shift the 1-5 scale allows
      from the current base ratings (runner-up to 5, leader to 1; unrated = 3), sub-weighted;
      a required shift above it is out of reach.
    * hours: extra normal weekly hours at the leader's job (all scenarios) that would tie, by
      bisection up to 40 hours.
    * no variable bonus: the order when neither offer pays any variable bonus.
    The cash the runner-up would need is the cash break-even above. The runner-up is the best
    offer from another employer: a package variant of the leader's own employer shares its
    ratings and hours, so neither can separate the two (the Monte Carlo compares them)."""
    from .evaluate import evaluate

    leader = eligible[0]
    root = ev.root.get(leader.offer_id, leader.offer_id)
    runner = next((r for r in eligible[1:] if ev.root.get(r.offer_id, r.offer_id) != root), None)
    if runner is None:
        return {}
    gap = leader.point - runner.point
    offers = {oid: d.offer for oid, d in evaluation.offers.items()}

    def base(oid: str, key: str, sub: str) -> float:
        q = (offers[oid].ratings.get(key) or {}).get(sub)
        return 3.0 if q is None else q.base

    ratings, reach = {}, {}
    for key, c in ev.profile.criteria.items():
        if c.metric is None and ev.weights[key] > 0:
            ratings[key] = gap / (ev.weights[key] * 25.0)
            total = sum(c.sub.values())
            if total > 0:
                reach[key] = sum(w * ((5.0 - base(runner.offer_id, key, s))
                                      + (base(leader.offer_id, key, s) - 1.0))
                                 for s, w in c.sub.items()) / total
    prof = ev.profile.model_copy(deep=True)
    prof.robustness.samples = 0
    prof.robustness.horizons = []
    prof.robustness.weight_sets = {}

    def gap_with(changed: dict) -> float:
        alt = evaluate(prof, [changed.get(oid, o) for oid, o in offers.items()], ev.rules,
                       robustness=False)
        pts = {r.offer_id: r.point for r in alt.results}
        return pts[leader.offer_id] - pts[runner.offer_id]

    def more_hours(h: float):
        o = offers[leader.offer_id].model_copy(deep=True)
        q = o.workload.weekly_hours
        o.workload.weekly_hours = q.model_copy(update={"low": q.low + h, "base": q.base + h,
                                                       "high": q.high + h})
        return o

    hours = None
    if gap_with({leader.offer_id: more_hours(40.0)}) <= 0:
        lo, hi = 0.0, 40.0
        for _ in range(30):
            mid = (lo + hi) / 2
            if gap_with({leader.offer_id: more_hours(mid)}) > 0:
                lo = mid
            else:
                hi = mid
        hours = hi

    def no_bonus(o):
        o = o.model_copy(deep=True)
        o.compensation.performance_bonus_months = None
        o.compensation.performance_bonus_amount = None
        return o

    nb_gap = gap_with({oid: no_bonus(o) for oid, o in offers.items()})
    return {"leader": leader.offer_id, "runner_up": runner.offer_id, "gap": gap,
            "rating_shift": ratings, "rating_reach": reach, "extra_hours": hours,
            "gap_without_bonus": nb_gap}


def missing_information(ev: Evaluator, evaluation: Evaluation,
                        eligible: list[OfferResult]) -> dict:
    """Does the ranking depend on what is not known? An unrated sub-criterion is scored as the
    range 1-5 around a neutral base, so an unknown can look better than a known weakness. For
    each eligible offer, every unrated sub-criterion is set to 1 (worst) and then to 5 (best),
    everything else unchanged. The leader is robust to missing information only if its score
    with its own unknowns at worst still beats every other offer's score with theirs at best."""
    from .evaluate import evaluate
    from .quantity import Q, Source

    prof = ev.profile.model_copy(deep=True)
    prof.robustness.samples = 0
    prof.robustness.horizons = []
    prof.robustness.weight_sets = {}
    offers = [d.offer for d in evaluation.offers.values()]
    rows: dict[str, dict] = {}
    for r in eligible:
        d = evaluation.offers[r.offer_id]
        unrated = [(g, s) for g, c in ev.profile.criteria.items() if c.metric is None
                   for s in c.sub if d.rating_sources[f"{g}.{s}"] == Source.UNKNOWN]
        row = {"unrated": len(unrated), "score": r.point, "worst": r.point, "best": r.point}
        for label, value in (("worst", 1.0), ("best", 5.0)):
            if not unrated:
                continue
            o = d.offer.model_copy(deep=True)
            for g, s in unrated:
                o.ratings.setdefault(g, {})[s] = Q.exact(value, Source.ASSUMPTION)
            alt = evaluate(prof, [o if x.id == o.id else x for x in offers], ev.rules,
                           robustness=False)
            row[label] = next(x.point for x in alt.results if x.offer_id == o.id)
        rows[r.offer_id] = row
    leader = eligible[0].offer_id
    # a package variant of the leader's employer shares its unknowns: it is not a rival here
    root = ev.root.get(leader, leader)
    others = [v["best"] for k, v in rows.items() if ev.root.get(k, k) != root]
    if not others:
        return {"by_offer": rows, "leader": leader, "robust": True}
    return {"by_offer": rows, "leader": leader,
            "robust": rows[leader]["worst"] > max(others)}


def weight_set_sensitivity(ev: Evaluator, evaluation: Evaluation) -> dict:
    """Re-evaluate under each alternative set of swing points (everything else unchanged),
    for example an earlier calibration kept as a comparison group."""
    from .evaluate import evaluate

    rows: dict[str, dict] = {"current": {r.offer_id: {"rank": r.rank, "score": r.point}
                                         for r in evaluation.results}}
    offers = [d.offer for d in evaluation.offers.values()]
    for name, swings in ev.profile.robustness.weight_sets.items():
        prof = ev.profile.model_copy(deep=True)
        prof.robustness.samples = 0
        prof.robustness.horizons = []
        prof.robustness.weight_sets = {}
        for k, s in swings.items():
            prof.criteria[k].swing = s
        alt = evaluate(prof, offers, ev.rules, robustness=False)
        rows[name] = {r.offer_id: {"rank": r.rank, "score": r.point} for r in alt.results}
    leaders = {n: next((o for o, v in r.items() if v["rank"] == 1), None) for n, r in rows.items()}
    return {"by_set": rows, "leaders": leaders, "stable": len(set(leaders.values())) == 1}


def weight_breakeven(ev: Evaluator, eligible: list[OfferResult]) -> list[dict]:
    top, rows = eligible[0], []
    for key, w0 in ev.weights.items():
        best = None
        if w0 >= 1.0:
            rows.append({"criterion": key, "weight": w0, "flip_weight": None, "challenger": None})
            continue
        for other in eligible[1:]:
            # Score gap as a function of this weight w (others rescaled): S(w) = w*d + (1-w)*R,
            # with S(w0) = current gap >= 0. The challenger strictly leads beyond w* only if
            # S changes sign inside [0, 1]: d < 0 (raise w) or R < 0 (lower w).
            d_k = top.criteria[key].point - other.criteria[key].point
            gap = top.point - other.point
            rest = (gap - w0 * d_k) / (1.0 - w0)
            if not (d_k < -1e-9 or rest < -1e-9):
                continue
            w_star = rest / (rest - d_k)
            if best is None or abs(w_star - w0) < abs(best[0] - w0):
                best = (w_star, other.offer_id)
        rows.append({
            "criterion": key,
            "weight": w0,
            "flip_weight": None if best is None else best[0],
            "challenger": None if best is None else best[1],
        })
    return rows


def _point_with_cash(ev: Evaluator, evaluation: Evaluation, offer_id: str, extra: float,
                     need_stress: bool) -> float:
    offer = evaluation.offers[offer_id].offer
    ms = []
    for s in SCENARIOS:
        m, _, _ = ev.metrics(offer, Picker(s), extra_annual_cash=extra, with_stress=need_stress)
        ms.append(m)
    _, totals = ev.score_scenarios(ms, evaluation.offers[offer_id].rating_sources)
    return totals[3]


def cash_breakeven(ev: Evaluator, evaluation: Evaluation, eligible: list[OfferResult]) -> list[dict]:
    top = eligible[0]
    need_stress = any((c.metric or "").startswith("stress.") for c in ev.profile.criteria.values())
    gross = max(1.0, evaluation.offers[top.offer_id].numbers["year1.gross_cash"][1])
    rows = []
    for other in eligible[1:]:
        def gap(x: float, oid: str = other.offer_id) -> float:
            return _point_with_cash(ev, evaluation, oid, x, need_stress) - top.point

        if gap(0.0) >= 0:
            rows.append({"offer": other.offer_id, "extra_annual_cash": 0.0})
            continue
        hi = max(10000.0, 0.25 * gross)
        while gap(hi) < 0 and hi < 20 * gross:
            hi *= 2
        if gap(hi) < 0:
            rows.append({"offer": other.offer_id, "extra_annual_cash": None})
            continue
        lo = 0.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if gap(mid) >= 0:
                hi = mid
            else:
                lo = mid
        rows.append({"offer": other.offer_id, "extra_annual_cash": hi})
    return rows


def implied_tradeoffs(p: Profile, weights: dict[str, float], anchors: dict[str, Anchor]) -> dict:
    fin, work = p.criteria.get("financial"), p.criteria.get("workload")
    if fin is None or work is None or "financial" not in anchors or "workload" not in anchors:
        return {}
    af, aw = anchors["financial"], anchors["workload"]
    w_f, w_w = weights["financial"], weights["workload"]
    if w_f <= 0 or w_w <= 0 or af.best == af.worst or aw.best == aw.worst:
        return {}
    per_unit = (w_w / w_f) * abs(af.best - af.worst) / abs(aw.worst - aw.best)
    metric = fin.metric or ""
    per_year = None
    years = 1.0
    if metric.startswith("pv."):
        years = annuity(p, p.horizon_years)
        per_year = per_unit / years
    elif metric.startswith("total."):
        years = float(p.horizon_years)
        per_year = per_unit / years
    elif metric.startswith("year"):
        per_year = per_unit
    out = {
        "metric": metric,
        "per_weekly_hour": per_unit,
        "per_weekly_hour_per_year": per_year,
        "workload_metric": work.metric,
        "nonlinear": abs(af.shape) > 1e-9 or abs(aw.shape) > 1e-9,
    }
    stated = p.checks.hours_tradeoff_annual
    if stated and per_year:
        ratio = per_year / stated
        out["stated_per_year"] = stated
        out["ratio"] = ratio
        out["consistent"] = 0.5 <= ratio <= 2.0
        # The anchor spans that would reproduce the stated trade-off exactly (one at a time).
        out["calibrated_financial_span"] = abs(af.best - af.worst) / ratio
        out["calibrated_workload_span"] = abs(aw.worst - aw.best) * ratio
        out["years_factor"] = years
    return out


def swing_values(p: Profile, weights: dict[str, float], anchors: dict[str, Anchor]) -> dict:
    """Per-year money equivalent of each criterion's full swing (worst to best anchor), implied
    by the weights and the financial scale: w_k / w_fin x |fin_best - fin_worst|, divided by the
    years the financial metric spans. A plausibility check on the swing weights: for example,
    what an overseas-remote preference or a 1-to-5 move in career ratings is worth per year.
    Empty unless the financial criterion is linear with a present-value, total or yearly metric."""
    fin = p.criteria.get("financial")
    a = anchors.get("financial")
    if fin is None or a is None or weights.get("financial", 0) <= 0 or abs(a.shape) > 1e-9:
        return {}
    metric = fin.metric or ""
    if metric.startswith("pv."):
        years = annuity(p, p.horizon_years)
    elif metric.startswith("total."):
        years = float(p.horizon_years)
    elif metric.startswith("year"):
        years = 1.0
    else:
        return {}
    span = abs(a.best - a.worst) / years
    return {k: w / weights["financial"] * span for k, w in weights.items()}


def _dirichlet(rng: random.Random, weights: dict[str, float], kappa: float) -> dict[str, float]:
    draws = {k: (rng.gammavariate(kappa * w, 1.0) if w > 0 else 0.0) for k, w in weights.items()}
    s = sum(draws.values())
    return {k: v / s for k, v in draws.items()} if s > 0 else dict(weights)


def _beats(a: float, b: float) -> float:
    if abs(a - b) <= 1e-9:
        return 0.5
    return 1.0 if a > b else 0.0


def monte_carlo(ev: Evaluator, evaluation: Evaluation, eligible: list[OfferResult]) -> dict:
    cfg = ev.profile.robustness
    ids = [r.offer_id for r in eligible]
    need_stress = any((c.metric or "").startswith("stress.") for c in ev.profile.criteria.values())
    base_vals = {}
    for oid in ids:
        m = {k: v[1] for k, v in evaluation.offers[oid].numbers.items()}
        base_vals[oid] = ev.criterion_values(m)
    out = {"samples": cfg.samples, "seed": cfg.seed, "modes": {}}
    # Package variants of one employer: how often each is ahead of its original offer.
    pairs = [(oid, ev.root[oid]) for oid in ids if ev.root.get(oid, oid) in ids
             and ev.root[oid] != oid]
    if pairs:
        out["variants"] = {}
    for mode_i, mode in enumerate(("inputs", "weights", "both")):
        rng = random.Random(cfg.seed + mode_i)
        wins = dict.fromkeys(ids, 0.0)
        ahead = {pair: 0.0 for pair in pairs}
        ahead_fin = {pair: 0.0 for pair in pairs}
        money = dict.fromkeys(ids, 0.0)  # first on the financial criterion alone (inputs mode)
        for _ in range(cfg.samples):
            weights = ev.weights
            if mode in ("weights", "both"):
                weights = _dirichlet(rng, ev.weights, cfg.weight_concentration)
            pick = Picker(rng=rng)  # one sample of the shared uncertainties for every offer
            scores = {}
            fin = {}
            for oid in ids:
                if mode == "weights":
                    vals = base_vals[oid]
                else:
                    m, _, _ = ev.metrics(evaluation.offers[oid].offer, pick,
                                         with_stress=need_stress)
                    vals = ev.criterion_values(m)
                scores[oid] = ev.total(vals, weights)
                fin[oid] = vals.get("financial", 0.0)
            top = max(scores.values())
            leaders = [oid for oid, s in scores.items() if s >= top - 1e-9]
            for oid in leaders:  # an exact tie is shared, whatever the order of the offers
                wins[oid] += 1.0 / len(leaders)
            for v, o in pairs:
                ahead[(v, o)] += _beats(scores[v], scores[o])
                ahead_fin[(v, o)] += _beats(fin[v], fin[o])
            if mode == "inputs" and "financial" in ev.weights:
                best = max(fin.values())
                tops = [oid for oid, v in fin.items() if v >= best - 1e-9]
                for oid in tops:
                    money[oid] += 1.0 / len(tops)
        out["modes"][mode] = {oid: wins[oid] / cfg.samples for oid in ids}
        for v, o in pairs:
            row = out["variants"].setdefault(f"{v}|{o}", {"variant": v, "original": o})
            row[mode] = ahead[(v, o)] / cfg.samples
            if mode == "inputs":
                row["financial_only"] = ahead_fin[(v, o)] / cfg.samples
        if mode == "inputs" and "financial" in ev.weights:
            out["financial_only"] = {oid: money[oid] / cfg.samples for oid in ids}
    return out
