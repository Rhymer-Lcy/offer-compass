import pytest
from conftest import make_offer, make_profile
from pydantic import ValidationError

from offer_compass.evaluate import check_constraint, evaluate, value_function
from offer_compass.models import Constraint, Profile, RiskAttitude


def test_value_function():
    assert value_function(5, 0, 10) == 50
    assert value_function(-1, 0, 10) == 0
    assert value_function(11, 0, 10) == 100
    assert value_function(55, 70, 40) == 50  # lower is better
    assert value_function(5, 0, 10, shape=2) > 50  # diminishing returns lifts the middle
    assert value_function(10, 0, 10, shape=2) == pytest.approx(100)


def test_weights_and_pessimism():
    p = make_profile()
    assert p.weights() == {"financial": 0.5, "workload": 0.25, "career": 0.25}
    ra = RiskAttitude.model_validate({"certainty_equivalent": {"low": 200, "high": 400, "ce": 280}})
    assert ra.coefficient() == pytest.approx(0.2)  # (300 - 280) / 100
    with pytest.raises(ValidationError):
        RiskAttitude.model_validate({"pessimism": 0.1, "certainty_equivalent": {
            "low": 1, "high": 2, "ce": 1.5}})


@pytest.mark.parametrize("over,msg", [
    ({"criteria": {"culture": {"swing": 10}}}, "needs at least one sub-criterion"),
    ({"criteria": {"workload": {"swing": 10, "sub": {"x": 1}}}}, "takes no sub-criteria"),
    ({"criteria": {"workload": {"swing": 10, "worst": 40, "best": 70}}}, "contradict"),
    ({"criteria": {"x": {"swing": 10, "metric": "fact.y"}}}, "needs higher_is_better"),
    ({"horizon_years": 11}, "less than or equal to 10"),
    ({"unexpected_key": 1}, "Extra inputs are not permitted"),
])
def test_profile_validation(over, msg):
    with pytest.raises(ValidationError, match=msg):
        make_profile(**over)


def test_offer_validation():
    with pytest.raises(ValidationError, match="needs a city"):
        make_offer(city=None)
    with pytest.raises(ValidationError, match="within 1..5"):
        make_offer(ratings={"career": {"learning": 6}})
    with pytest.raises(ValidationError, match="sum to"):
        make_offer(equity={"kind": "rsu", "units": 1, "price_per_unit": 1,
                           "vesting_schedule": [0.6, 0.6]})
    with pytest.raises(ValidationError, match="not both"):
        make_offer(compensation={"performance_bonus_months": 1, "performance_bonus_amount": 1})


def two_offers():
    a = make_offer(id="a", name="A", compensation={"monthly_base": 20000},
                   workload={"weekly_hours": 40}, ratings={"career": {"learning": 3,
                                                                      "team_quality": 3}})
    b = make_offer(id="b", name="B", compensation={"monthly_base": 26000},
                   workload={"weekly_hours": 55}, ratings={"career": {"learning": 4,
                                                                      "team_quality": [2, 4]}})
    return a, b


def test_scores_are_additive_and_bounded(rules):
    ev = evaluate(make_profile(), list(two_offers()), rules)
    for r in ev.results:
        assert sum(ev.weights[k] * c.point for k, c in r.criteria.items()) == pytest.approx(r.point)
        assert sum(ev.weights[k] * c.mid for k, c in r.criteria.items()) == pytest.approx(r.mid)
        assert 0 <= r.lo <= r.mid <= r.hi <= 100
    # local scales: best offer on a numeric criterion gets 100, worst 0
    by = {r.offer_id: r for r in ev.results}
    assert by["b"].criteria["financial"].mid == pytest.approx(100)
    assert by["a"].criteria["financial"].mid == pytest.approx(0)
    assert by["a"].criteria["workload"].mid == pytest.approx(100)
    assert any("local scale" in n for n in ev.notes)


def test_unknown_rating_is_a_full_range(rules):
    ev = evaluate(make_profile(), [make_offer()], rules)
    c = ev.results[0].criteria["career"]
    assert (c.lo, c.mid, c.hi) == pytest.approx((0, 50, 100))
    ev = evaluate(make_profile(missing={"rating_base": 2}), [make_offer()], rules)
    assert ev.results[0].criteria["career"].mid == pytest.approx(25)


def test_pessimism_moves_point_toward_low_end(rules):
    ev0 = evaluate(make_profile(), [make_offer()], rules)
    ev1 = evaluate(make_profile(risk_attitude={"pessimism": 0.5}), [make_offer()], rules)
    r0, r1 = ev0.results[0], ev1.results[0]
    assert r0.point == pytest.approx(r0.mid)
    assert r1.point == pytest.approx(r1.mid - 0.5 * (r1.mid - r1.lo))


def test_dominance(rules):
    a = make_offer(id="a", ratings={"career": {"learning": 3, "team_quality": 3}})
    better = make_offer(id="better", compensation={"monthly_base": 30000},
                        ratings={"career": {"learning": 3, "team_quality": 3}})
    ev = evaluate(make_profile(), [a, better], rules)
    assert [r.offer_id for r in ev.results] == ["better", "a"]


def test_global_anchors_no_local_note(rules):
    prof = make_profile(criteria={"financial": {"swing": 100, "worst": 0, "best": 400000},
                                  "workload": {"swing": 50, "worst": 70, "best": 40}})
    ev = evaluate(prof, [make_offer()], rules)
    assert not any("criterion 'financial' uses a local scale" in n for n in ev.notes)
    assert ev.results[0].criteria["workload"].mid == pytest.approx(100)  # 40 h at the best end


def test_unknown_metric_is_reported(rules):
    prof = make_profile(criteria={"x": {"swing": 1, "metric": "nope.metric",
                                        "higher_is_better": True}})
    with pytest.raises(KeyError, match="unknown metric"):
        evaluate(prof, [make_offer()], rules)


def test_constraints(rules):
    a, b = two_offers()
    prof = make_profile(constraints=[
        {"metric": "workload.weekly_time", "max": 50},
        {"metric": "offer.city", "in": ["testville"]},
        {"metric": "rating.career.team_quality", "min": 3},
        {"metric": "fact.remote_days", "min": 1},
    ])
    ev = evaluate(prof, [a, b], rules)
    by = {r.offer_id: r for r in ev.results}
    assert [c.status for c in by["a"].constraints] == ["pass", "pass", "pass", "unknown"]
    assert [c.status for c in by["b"].constraints] == ["fail", "pass", "uncertain", "unknown"]
    assert by["b"].excluded and by["b"].rank is None
    assert by["a"].rank == 1 and ev.results[-1].offer_id == "b"


def test_strict_constraint_excludes_uncertain(rules):
    _, b = two_offers()
    c = Constraint.model_validate({"metric": "rating.career.team_quality", "min": 3,
                                   "strict": True})
    from offer_compass.evaluate import Evaluator
    d = Evaluator(make_profile(), [b], rules).gather(b)
    r = check_constraint(c, d)
    assert r.status == "uncertain" and r.excludes


def test_profile_template_parses():
    from importlib import resources

    import yaml
    text = (resources.files("offer_compass") / "data" / "profile.template.yaml").read_text("utf-8")
    Profile.model_validate(yaml.safe_load(text))


def test_extrapolated_linear_scale_is_not_clamped():
    assert value_function(150, 0, 100) == 100.0
    assert value_function(150, 0, 100, extrapolate=True) == 150.0
    assert value_function(-20, 0, 100, extrapolate=True) == -20.0
    assert value_function(30, 50, 10, extrapolate=True) == 50.0  # lower is better


def test_extrapolate_needs_fixed_linear_anchors():
    with pytest.raises(ValidationError, match="extrapolate"):
        make_profile(criteria={"financial": {"swing": 100, "extrapolate": True}})
    with pytest.raises(ValidationError, match="extrapolate"):
        make_profile(criteria={"financial": {"swing": 100, "worst": 0, "best": 1e6,
                                             "shape": 2, "extrapolate": True}})


def test_offers_beyond_fixed_anchors_are_reported(rules):
    a = make_offer(id="a", workload={"weekly_hours": 70})
    b = make_offer(id="b")
    clamp = make_profile(criteria={"workload": {"swing": 50, "worst": 60, "best": 40}})
    ev = evaluate(clamp, [a, b], rules, robustness=False)
    assert any("criterion 'workload': a reach beyond the anchors" in n for n in ev.notes)
    work = {r.offer_id: r.criteria["workload"].mid for r in ev.results}
    assert work["a"] == 0.0
    ext = make_profile(criteria={"workload": {"swing": 50, "worst": 60, "best": 40,
                                              "extrapolate": True}})
    ev = evaluate(ext, [a, b], rules, robustness=False)
    assert not any("beyond the anchors" in n for n in ev.notes)
    assert {r.offer_id: r.criteria["workload"].mid for r in ev.results}["a"] == -50.0


@pytest.mark.parametrize("over,match", [
    ({"compensation": {"monthly_base": -5000}}, "monthly_base cannot be negative"),
    ({"living_costs": {"rent_monthly": -100}}, "rent_monthly cannot be negative"),
    ({"compensation": {"monthly_base": 1000, "performance_bonus_months": -1}},
     "performance_bonus_months cannot be negative"),
    ({"workload": {"weekly_hours": 200}}, "exceeds the 168 hours"),
    ({"workload": {"weekly_hours": 40, "low_value_hours_per_week": 60}}, "cannot exceed weekly"),
])
def test_impossible_inputs_are_rejected(over, match):
    with pytest.raises(ValidationError, match=match):
        make_offer(**over)


def test_a_pay_cut_is_allowed():
    assert make_offer(compensation={"monthly_base": 1000, "annual_raise": -0.1})


def test_when_condition_distinguishes_unset_from_false(rules):
    # Review finding F19: an absent activation fact is not the same as a confirmed "no".
    def status(facts, when_missing="not_applicable"):
        prof = make_profile(constraints=[{"metric": "fact.legal", "min": 1, "when": "fact.remote",
                                          "when_missing": when_missing}])
        r = evaluate(prof, [make_offer(facts=facts)], rules, robustness=False).results[0]
        return r.constraints[0].status, r.constraints[0].detail

    assert status({"remote": False}) == ("n/a", "fact.remote = 0: not applicable")
    assert status({}) == ("n/a", "fact.remote not set: assumed not applicable")
    assert status({}, "verify") == ("unknown", "applicability unresolved: fact.remote not set")
    assert status({"remote": False}, "verify")[0] == "n/a"
    assert status({"remote": True})[0] == "unknown"  # applies, and fact.legal is missing
