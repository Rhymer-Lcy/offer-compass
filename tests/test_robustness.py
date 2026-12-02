"""Break-even answers are checked by re-running the evaluation at the reported point."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import evaluate
from offer_compass.report import to_markdown


def offers():
    a = make_offer(id="a", name="A", compensation={"monthly_base": 20000},
                   workload={"weekly_hours": 42}, ratings={"career": {"learning": 4,
                                                                      "team_quality": 4}})
    b = make_offer(id="b", name="B", compensation={"monthly_base": 24000},
                   workload={"weekly_hours": 55}, ratings={"career": {"learning": 3,
                                                                      "team_quality": 3}})
    return [a, b]


ANCHORED = {"financial": {"swing": 100, "worst": 100000, "best": 400000},
            "workload": {"swing": 60, "worst": 70, "best": 40},
            "career": {"swing": 50, "sub": {"learning": 1, "team_quality": 1}}}


def test_weight_breakeven_produces_a_tie(rules):
    prof = make_profile(criteria=ANCHORED)
    ev = evaluate(prof, offers(), rules)
    leader = ev.results[0]
    rows = {r["criterion"]: r for r in ev.robustness["weight_breakeven"]}
    checked = 0
    for key, row in rows.items():
        if row["flip_weight"] is None:
            continue
        w_star, w0 = row["flip_weight"], ev.weights[key]
        # rebuild swings so that `key` has weight w_star and the others keep their proportions
        swings = {k: c.swing for k, c in prof.criteria.items()}
        rest = sum(v for k, v in swings.items() if k != key)
        new_swing = w_star * rest / (1 - w_star)
        crit = {k: dict(ANCHORED[k]) for k in ANCHORED}
        crit[key]["swing"] = new_swing
        ev2 = evaluate(make_profile(criteria=crit), offers(), rules, robustness=False)
        scores = {r.offer_id: r.point for r in ev2.results}
        assert scores[leader.offer_id] == pytest.approx(scores[row["challenger"]], abs=1e-6)
        # just past the break-even weight the challenger must lead
        step = 0.01 if w_star > w0 else -0.01
        crit[key]["swing"] = (w_star + step) * rest / (1 - (w_star + step))
        ev3 = evaluate(make_profile(criteria=crit), offers(), rules, robustness=False)
        assert ev3.results[0].offer_id == row["challenger"]
        checked += 1
    assert checked >= 1


def test_cash_breakeven_produces_a_tie(rules):
    prof = make_profile(criteria=ANCHORED)
    ev = evaluate(prof, offers(), rules)
    row = ev.robustness["cash_breakeven"][0]
    x = row["extra_annual_cash"]
    assert x and x > 0
    from offer_compass.evaluate import Evaluator
    from offer_compass.robustness import _point_with_cash
    e = Evaluator(prof, offers(), rules)
    e.anchors = ev.anchors
    leader = ev.results[0].point
    assert _point_with_cash(e, ev, row["offer"], x, False) == pytest.approx(leader, abs=1e-3)
    assert _point_with_cash(e, ev, row["offer"], 0.9 * x, False) < leader


def test_monte_carlo_is_seeded_and_complete(rules):
    prof = make_profile(criteria=ANCHORED, robustness={"samples": 300, "seed": 7})
    a = evaluate(prof, offers(), rules).robustness["monte_carlo"]
    b = evaluate(prof, offers(), rules).robustness["monte_carlo"]
    assert a == b
    for shares in a["modes"].values():
        assert sum(shares.values()) == pytest.approx(1.0)
    c = evaluate(make_profile(criteria=ANCHORED, robustness={"samples": 300, "seed": 8}),
                 offers(), rules).robustness["monte_carlo"]
    assert c["seed"] == 8


def test_implied_tradeoff_and_consistency(rules):
    crit = {"financial": {"swing": 100, "worst": 0, "best": 100000,
                          "metric": "year1.disposable_cash"},
            "workload": {"swing": 50, "worst": 70, "best": 40}}
    # weights 2/3 and 1/3 -> (1/3)/(2/3) x 100000 / 30 = 1666.67 per weekly hour per year
    ev = evaluate(make_profile(criteria=crit, checks={"hours_tradeoff_annual": 1500}),
                  offers(), rules)
    t = ev.robustness["tradeoffs"]
    assert t["per_weekly_hour_per_year"] == pytest.approx(100000 / 60)
    assert t["consistent"] is True
    ev = evaluate(make_profile(criteria=crit, checks={"hours_tradeoff_annual": 500}),
                  offers(), rules)
    assert ev.robustness["tradeoffs"]["consistent"] is False


def test_pv_tradeoff_converts_to_per_year(rules):
    crit = {"financial": {"swing": 100, "worst": 0, "best": 300000},
            "workload": {"swing": 50, "worst": 70, "best": 40}}
    prof = make_profile(criteria=crit, horizon_years=3, discount_rate=0.0)
    t = evaluate(prof, offers(), rules).robustness["tradeoffs"]
    assert t["per_weekly_hour_per_year"] == pytest.approx(0.5 * 300000 / 30 / 3)


def test_rank_reversal_is_detected_with_local_scales(rules):
    # Two criteria on local scales: removing an offer changes a range, hence the exchange
    # rate between money and hours for the remaining two. Each reported flip is re-checked.
    prof = make_profile(criteria={"financial": {"swing": 100}, "workload": {"swing": 100},
                                  "career": {"swing": 0, "sub": {"learning": 1}}})
    a = make_offer(id="a", compensation={"monthly_base": 30000}, workload={"weekly_hours": 50})
    b = make_offer(id="b", compensation={"monthly_base": 25000}, workload={"weekly_hours": 45})
    c = make_offer(id="c", compensation={"monthly_base": 24000}, workload={"weekly_hours": 30})
    ev = evaluate(prof, [a, b, c], rules)
    rr = ev.robustness["rank_reversal"]
    assert set(rr["local"]) == {"financial", "workload"}
    assert rr["flips"]
    full = [r.offer_id for r in ev.results]
    for f in rr["flips"]:
        x, y = f["pair"]
        assert full.index(x) < full.index(y)
        alt = evaluate(prof, [o for o in (a, b, c) if o.id != f["removed"]], rules,
                       robustness=False)
        order = [r.offer_id for r in alt.results]
        assert order.index(y) < order.index(x)
    fixed = make_profile(criteria={
        "financial": {"swing": 100, "worst": 200000, "best": 400000},
        "workload": {"swing": 100, "worst": 60, "best": 30},
        "career": {"swing": 0, "sub": {"learning": 1}}})
    assert "rank_reversal" not in evaluate(fixed, [a, b, c], rules).robustness


def test_swing_values_follow_weights_and_financial_scale():
    from offer_compass.evaluate import Anchor
    from offer_compass.robustness import swing_values

    prof = make_profile(horizon_years=1, discount_rate=0.0)
    w = prof.weights()  # financial 100, workload 50, career 50
    sv = swing_values(prof, w, {"financial": Anchor(0, 400000, False, 0.0)})
    assert sv == pytest.approx({"financial": 400000, "workload": 200000, "career": 200000})
    assert swing_values(prof, w, {"financial": Anchor(0, 400000, False, 2.0)}) == {}


def test_weight_sets_reproduce_direct_evaluations(rules):
    a = make_offer(id="a", compensation={"monthly_base": 30000}, workload={"weekly_hours": 60})
    b = make_offer(id="b", compensation={"monthly_base": 22000}, workload={"weekly_hours": 40})
    crit = {"financial": {"swing": 100}, "workload": {"swing": 20, "worst": 70, "best": 40},
            "career": {"swing": 0, "sub": {"learning": 1}}}
    prof = make_profile(criteria=crit, robustness={"samples": 0,
                                                   "weight_sets": {"hours-first": {"workload": 300}}})
    ws = evaluate(prof, [a, b], rules).robustness["weight_sets"]
    assert list(ws["by_set"]) == ["current", "hours-first"]
    direct = evaluate(make_profile(criteria={**crit, "workload": {**crit["workload"], "swing": 300}}),
                      [a, b], rules, robustness=False)
    for r in direct.results:
        assert ws["by_set"]["hours-first"][r.offer_id]["score"] == pytest.approx(r.point)
    assert ws["leaders"] == {"current": "a", "hours-first": "b"} and not ws["stable"]


def test_weight_sets_reject_unknown_criteria():
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="unknown criteria"):
        make_profile(robustness={"weight_sets": {"old": {"remote": 50}}})


def test_monte_carlo_splits_exact_ties_and_shares_common_draws(rules):
    # Review finding F08: identical offers must not split 100% / 0% under weight perturbation.
    prof = make_profile(fx={"USD": {"rate": [6.0, 7.0, 8.0]}},
                        robustness={"samples": 200, "seed": 3})
    a = make_offer(id="a", currency="USD", city=None, social_insurance={"base": "none"},
                   compensation={"monthly_base": 3000, "income_type": "service_fee"},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    b = make_offer(id="b", currency="USD", city=None, social_insurance={"base": "none"},
                   compensation={"monthly_base": 3000, "income_type": "service_fee"},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    modes = evaluate(prof, [a, b], rules).robustness["monte_carlo"]["modes"]
    # The only uncertainty is the shared exchange rate, so every sample is an exact tie.
    for mode in ("inputs", "weights", "both"):
        assert modes[mode] == pytest.approx({"a": 0.5, "b": 0.5})


def test_one_picker_draws_each_shared_quantity_once():
    import random

    from offer_compass.quantity import Picker, Q

    q = Q(low=1, base=2, high=3)
    pick = Picker(rng=random.Random(1))
    assert pick(q) == pick(q)
    assert Picker(rng=random.Random(1))(q) == pick(q)


def test_missing_information_check(rules):
    # A known-weak offer against an unknown one: the unknown one leads only by default.
    prof = make_profile(criteria={"financial": {"swing": 10},
                                  "career": {"swing": 100, "sub": {"learning": 1,
                                                                   "team_quality": 1}}})
    known = make_offer(id="known", ratings={"career": {"learning": 2, "team_quality": 2}})
    unknown = make_offer(id="unknown")
    mi = evaluate(prof, [known, unknown], rules).robustness["missing_information"]
    assert mi["leader"] == "unknown" and not mi["robust"]
    assert mi["by_offer"]["unknown"]["unrated"] == 2
    assert mi["by_offer"]["unknown"]["worst"] < mi["by_offer"]["known"]["score"]
    assert mi["by_offer"]["known"]["worst"] == mi["by_offer"]["known"]["best"]
    strong = make_offer(id="strong", ratings={"career": {"learning": 5, "team_quality": 5}})
    assert evaluate(prof, [known, strong], rules).robustness["missing_information"]["robust"]


def test_monte_carlo_reports_the_financial_criterion_separately(rules):
    # Money favours "rich"; the career ratings favour "poor" by far more weight.
    prof = make_profile(criteria={"financial": {"swing": 10},
                                  "career": {"swing": 100, "sub": {"learning": 1,
                                                                   "team_quality": 1}}},
                        robustness={"samples": 100, "seed": 1})
    rich = make_offer(id="rich", compensation={"monthly_base": 40000},
                      ratings={"career": {"learning": 1, "team_quality": 1}})
    poor = make_offer(id="poor", compensation={"monthly_base": 20000},
                      ratings={"career": {"learning": 5, "team_quality": 5}})
    mc = evaluate(prof, [rich, poor], rules).robustness["monte_carlo"]
    assert mc["financial_only"] == pytest.approx({"poor": 0.0, "rich": 1.0})
    assert mc["modes"]["inputs"]["poor"] == pytest.approx(1.0)


def test_decision_frontier_values_reproduce_a_tie(rules):
    prof = make_profile(criteria={"financial": {"swing": 100, "worst": 0, "best": 1000000},
                                  "workload": {"swing": 50, "worst": 70, "best": 40},
                                  "career": {"swing": 50, "sub": {"learning": 1,
                                                                  "team_quality": 1}}})
    a = make_offer(id="a", compensation={"monthly_base": 26000},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    b = make_offer(id="b", compensation={"monthly_base": 25000},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    fr = evaluate(prof, [a, b], rules).robustness["frontier"]
    assert (fr["leader"], fr["runner_up"]) == ("a", "b")
    shift = fr["rating_shift"]["career"]
    b2 = make_offer(id="b", compensation={"monthly_base": 25000},
                    ratings={"career": {"learning": 3 + shift, "team_quality": 3 + shift}})
    pts = {r.offer_id: r.point for r in evaluate(prof, [a, b2], rules, robustness=False).results}
    assert pts["a"] == pytest.approx(pts["b"])
    h = fr["extra_hours"]
    a2 = make_offer(id="a", compensation={"monthly_base": 26000}, workload={"weekly_hours": 40 + h},
                    ratings={"career": {"learning": 3, "team_quality": 3}})
    pts = {r.offer_id: r.point for r in evaluate(prof, [a2, b], rules, robustness=False).results}
    assert pts["a"] == pytest.approx(pts["b"], abs=1e-6)
    assert fr["gap_without_bonus"] == pytest.approx(fr["gap"])  # no bonuses in either offer


def test_frontier_reach_depends_on_both_offers_not_a_fixed_four_points(rules):
    prof = make_profile(criteria={"financial": {"swing": 100, "worst": 0, "best": 1000000},
                                  "career": {"swing": 50, "sub": {"learning": 1,
                                                                  "team_quality": 1}}})
    a = make_offer(id="a", compensation={"monthly_base": 30000},
                   ratings={"career": {"learning": 5, "team_quality": 5}})
    b = make_offer(id="b", compensation={"monthly_base": 25000},
                   ratings={"career": {"learning": 1, "team_quality": 1}})
    ev = evaluate(prof, [a, b], rules)
    fr = ev.robustness["frontier"]
    shift, reach = fr["rating_shift"]["career"], fr["rating_reach"]["career"]
    assert reach == pytest.approx(8.0)  # b up to 5 (+4), a down to 1 (-4)
    assert 4.0 < shift < reach
    # reachable: move both sides by the required relative shift and the two tie
    down = shift - 4.0
    a2 = make_offer(id="a", compensation={"monthly_base": 30000},
                    ratings={"career": {"learning": 5 - down, "team_quality": 5 - down}})
    b2 = make_offer(id="b", compensation={"monthly_base": 25000},
                    ratings={"career": {"learning": 5, "team_quality": 5}})
    pts = {r.offer_id: r.point for r in evaluate(prof, [a2, b2], rules, robustness=False).results}
    assert pts["a"] == pytest.approx(pts["b"], abs=1e-6)
    md = to_markdown(ev, {"inputs": {}})
    assert "out of reach" not in md
    # unreachable: equal neutral ratings leave a reach of 4, below a large money gap
    c = make_offer(id="c", compensation={"monthly_base": 60000},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    d = make_offer(id="d", compensation={"monthly_base": 20000},
                   ratings={"career": {"learning": 3, "team_quality": 3}})
    prof2 = make_profile(criteria={"financial": {"swing": 100, "worst": 0, "best": 1000000},
                                   "career": {"swing": 10, "sub": {"learning": 1,
                                                                   "team_quality": 1}}})
    ev2 = evaluate(prof2, [c, d], rules)
    fr2 = ev2.robustness["frontier"]
    assert fr2["rating_reach"]["career"] == pytest.approx(4.0)
    assert fr2["rating_shift"]["career"] > 4.0
    assert "out of reach: the 1-5 scale allows at most 4.00" in to_markdown(ev2, {"inputs": {}})
