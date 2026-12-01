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
