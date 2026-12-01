"""Horizon sensitivity."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import evaluate


def test_horizon_sensitivity_matches_direct_evaluation(rules):
    a = make_offer(id="a", compensation={"monthly_base": 20000, "annual_raise": 0.0})
    b = make_offer(id="b", compensation={"monthly_base": 18000, "annual_raise": 0.15})
    prof = make_profile(horizon_years=2, robustness={"samples": 0, "horizons": [1, 3, 5]})
    hz = evaluate(prof, [a, b], rules).robustness["horizons"]
    assert list(hz["by_horizon"]) == [1, 2, 3, 5]
    direct = evaluate(make_profile(horizon_years=5), [a, b], rules, robustness=False)
    for r in direct.results:
        assert hz["by_horizon"][5][r.offer_id]["score"] == pytest.approx(r.point)
        assert hz["by_horizon"][5][r.offer_id]["rank"] == r.rank
    # a fast raise overtakes a higher start salary over a long horizon
    assert hz["leaders"][1] == "a" and hz["leaders"][5] == "b" and hz["stable"] is False


def test_fixed_present_value_anchors_keep_their_per_year_meaning(rules):
    # Identical years: the per-year money is the same at every horizon, so with anchors rescaled
    # by the annuity factor the financial score must not move with the horizon.
    prof = make_profile(
        horizon_years=2, discount_rate=0.03,
        criteria={"financial": {"swing": 100, "worst": 0, "best": 1_000_000},
                  "workload": {"swing": 0}, "career": {"swing": 0, "sub": {"learning": 1}}},
        robustness={"samples": 0, "horizons": [1, 2, 5]})
    o = make_offer(city=None, social_insurance={"base": "none"})
    o2 = make_offer(id="b", city=None, social_insurance={"base": "none"},
                    compensation={"monthly_base": 10000})
    ev = evaluate(prof, [o, o2], rules)
    scores = {h: row["a"]["score"] for h, row in ev.robustness["horizons"]["by_horizon"].items()}
    assert scores[1] == pytest.approx(scores[2]) and scores[5] == pytest.approx(scores[2])


def test_calibrated_spans_reproduce_the_stated_tradeoff():
    from offer_compass.evaluate import Anchor
    from offer_compass.robustness import implied_tradeoffs

    prof = make_profile(horizon_years=2, discount_rate=0.03,
                        criteria={"financial": {"swing": 100, "worst": 0, "best": 1_000_000},
                                  "workload": {"swing": 55, "worst": 80, "best": 40}},
                        checks={"hours_tradeoff_annual": 6000})
    w = prof.weights()

    def implied(fin_span, work_span):
        anchors = {"financial": Anchor(0, fin_span, False, 0.0),
                   "workload": Anchor(40 + work_span, 40, False, 0.0)}
        return implied_tradeoffs(prof, w, anchors)

    to = implied(1_000_000, 40)
    assert to["ratio"] != pytest.approx(1.0)
    assert implied(to["calibrated_financial_span"], 40)["ratio"] == pytest.approx(1.0)
    assert implied(1_000_000, to["calibrated_workload_span"])["ratio"] == pytest.approx(1.0)
