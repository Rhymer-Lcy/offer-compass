"""Workload burden: low-value hours and overload."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import burden, evaluate


def test_burden_function():
    neutral = make_profile()
    assert burden(neutral, 55, 10) == 55
    p = make_profile(workload_model={"low_value_weight": 2.0})
    assert burden(p, 55, 10) == 65  # 10 low-value hours count double
    p = make_profile(workload_model={"overload_threshold": 50, "overload_multiplier": 2.0})
    assert burden(p, 60, 0) == 70  # 10 hours above 50 count double
    assert burden(p, 45, 0) == 45
    p = make_profile(workload_model={"low_value_weight": 1.5, "overload_threshold": 50,
                                     "overload_multiplier": 3.0})
    assert burden(p, 60, 8) == pytest.approx(60 + 0.5 * 8 + 2.0 * 10)


def test_burden_is_the_default_workload_metric(rules):
    o = make_offer(workload={"weekly_hours": 60, "low_value_hours_per_week": 10})
    prof = make_profile(workload_model={"low_value_weight": 2.0, "overload_threshold": 50,
                                        "overload_multiplier": 2.0})
    ev = evaluate(prof, [o], rules)
    n = ev.offers["a"].numbers
    assert n["workload.weekly_time"][1] == 60
    assert n["workload.effective_hours"][1] == 50
    assert n["workload.burden"][1] == 60 + 10 + 10
    assert prof.criteria["workload"].metric == "workload.burden"


def test_sprints_are_counted_once_and_linearly(rules):
    # 40 normal weeks at 50 h (below the 55 h threshold) and 12 sprint weeks at 70 h.
    o = make_offer(workload={"weekly_hours": 50, "sprint_weeks_per_year": 12,
                             "sprint_weekly_hours": 70})
    prof = make_profile(workload_model={"overload_threshold": 55, "overload_multiplier": 2.0})
    n = evaluate(prof, [o], rules).offers["a"].numbers
    assert n["workload.weekly_time"][1] == 50
    assert n["workload.sprint_weekly_time"][1] == 70
    assert n["workload.average_weekly_time"][1] == pytest.approx((40 * 50 + 12 * 70) / 52)
    # sprint hours count linearly: burden equals the average time, no chronic penalty
    assert n["workload.burden"][1] == pytest.approx((40 * 50 + 12 * 70) / 52)
    # the same 70 h as a normal week is chronic overload: 70 + (2 - 1) x 15
    chronic = make_offer(workload={"weekly_hours": 70})
    assert evaluate(prof, [chronic], rules).offers["a"].numbers["workload.burden"][1] == 85
    # an explicit sprint factor applies only to sprint weeks
    prof2 = make_profile(workload_model={"overload_threshold": 55, "overload_multiplier": 2.0,
                                         "sprint_overload_multiplier": 1.5})
    n2 = evaluate(prof2, [o], rules).offers["a"].numbers
    assert n2["workload.burden"][1] == pytest.approx((40 * 50 + 12 * (70 + 0.5 * 15)) / 52)


def test_low_value_hours_weighted_three_times(rules):
    o = make_offer(workload={"weekly_hours": 50, "low_value_hours_per_week": 6})
    prof = make_profile(workload_model={"low_value_weight": 3.0})
    n = evaluate(prof, [o], rules).offers["a"].numbers
    assert n["workload.burden"][1] == 50 + 2 * 6
    assert n["workload.effective_hours"][1] == 44


def test_night_hours_from_time_zone_overlap(rules):
    o = make_offer(workload={"weekly_hours": 45, "night_hours_per_week": 6,
                             "low_value_hours_per_week": 2})
    prof = make_profile(workload_model={"low_value_weight": 3.0, "night_hour_weight": 2.0})
    n = evaluate(prof, [o], rules).offers["a"].numbers
    assert n["workload.night_hours"][1] == 6
    assert n["workload.burden"][1] == 45 + 2 * 2 + 1 * 6
    assert burden(make_profile(), 45, 0, night=6) == 45  # neutral weight: no extra cost


def test_low_value_hours_never_exceed_the_hours_of_the_same_draw(rules):
    # Review finding F21: overlapping ranges must not produce more low-value than total hours.
    import random

    from offer_compass.evaluate import Evaluator
    from offer_compass.quantity import Picker

    o = make_offer(workload={"weekly_hours": [20, 40, 60],
                             "low_value_hours_per_week": [30, 35, 40]})
    ev = Evaluator(make_profile(), [o], rules)
    for pick in [Picker(s) for s in ("pessimistic", "base", "optimistic")] + [
            Picker(rng=random.Random(k)) for k in range(50)]:
        m, _, _ = ev.metrics(o, pick, with_stress=False)
        assert m["workload.effective_hours"] >= 0
