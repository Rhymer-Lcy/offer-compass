"""Scenario ends must bound the outcome over a variable bonus's whole range (review F04)."""

from __future__ import annotations

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import Evaluator, evaluate
from offer_compass.finance import project
from offer_compass.quantity import Picker

NOCONTRIB = {"city": None, "social_insurance": {"base": "none"}}


def offer(bonus):
    return make_offer(**NOCONTRIB, compensation={"monthly_base": 50000,
                                                 "performance_bonus_amount": bonus})


def test_reviewer_case_pessimistic_is_the_minimum(rules):
    # Bonus range [140,000, 144,000, 170,000]: 144,001 crosses the 144,000 threshold (monthly
    # 12,000) and leaves 607,530.8 against 617,130 at the low end.
    prof = make_profile(start_year=2027)
    ev = evaluate(prof, [offer([140000, 144000, 170000])], rules, robustness=False)
    pess = ev.offers["a"].numbers["year1.disposable_cash"][0]
    at = project(offer(144001), prof, rules, Picker("base")).years[0].disposable_cash
    assert at == pytest.approx(607530.8)
    assert pess <= at + 1e-6  # at least as low as the value just above the threshold
    assert any("pessimistic scenario uses a variable bonus" in n for n in ev.offers["a"].notes)


@pytest.mark.parametrize("bonus", [[30000, 60000, 160000], [100000, 150000, 320000],
                                   [0, 36000, 36001]])
def test_scenarios_bound_every_bonus_in_the_range(rules, bonus):
    prof = make_profile(start_year=2027)
    data = Evaluator(prof, [offer(bonus)], rules).gather(offer(bonus))
    lo, _, hi = data.numbers["pv.net_value"]
    grid = [bonus[0] + (bonus[2] - bonus[0]) * k / 400 for k in range(401)]
    grid += [x + d for x in (36000, 144000, 300000) for d in (0, 1) if bonus[0] <= x + d <= bonus[2]]
    values = [project(offer(x), prof, rules, Picker("base")).pv("net_value") for x in grid]
    assert lo <= min(values) + 1e-6
    assert hi >= max(values) - 1e-6


def test_fractional_amount_just_above_a_threshold(rules):
    # Review finding F13: 144,000.5 is a valid bonus between 144,000 and 144,001.
    prof = make_profile(start_year=2027, horizon_years=1, discount_rate=0.0)
    o = offer([140000, 144000, 144000.5])
    data = Evaluator(prof, [o], rules).gather(o)
    at = project(offer(144000.5), prof, rules, Picker("base")).pv("net_value")
    assert at == pytest.approx(607530.4)
    assert data.numbers["pv.net_value"][0] <= at + 1e-6
