"""Written is not guaranteed: bonus certainty, the guaranteed floor and the payment month."""

from __future__ import annotations

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import Evaluator
from offer_compass.finance import project
from offer_compass.quantity import Picker

BASE = Picker("base")
NOCONTRIB = {"city": None, "social_insurance": {"base": "none"}}


def target_offer(**comp):
    # 12 guaranteed months plus a written target of 3 months "per company rules".
    return make_offer(**NOCONTRIB, compensation={
        "monthly_base": {"value": 50000, "source": "verified"},
        "performance_bonus_months": {"low": 0, "base": 3, "high": 3, "source": "verified"},
        "performance_bonus_certainty": "target", **comp})


def test_written_target_is_not_guaranteed(rules):
    o = target_offer()
    p = project(o, make_profile(start_year=2027), rules, BASE)
    assert p.evidence == pytest.approx({"verified": 750000})
    assert p.certainty == pytest.approx({"guaranteed": 600000, "target": 150000})
    m, _, _ = Evaluator(make_profile(start_year=2027), [o], rules).metrics(o, BASE)
    assert m["evidence.year1_written_share"] == pytest.approx(1.0)
    assert m["evidence.year1_guaranteed_share"] == pytest.approx(0.8)
    # floor: 600,000 - T(540,000) = 600,000 - 109,080
    assert m["floor.year1.disposable_cash"] == pytest.approx(600000 - 109080)
    assert m["year1.disposable_cash"] > m["floor.year1.disposable_cash"]


def test_guaranteed_bonus_is_its_own_floor(rules):
    o = target_offer(performance_bonus_certainty="guaranteed")
    m, _, _ = Evaluator(make_profile(start_year=2027), [o], rules).metrics(o, BASE)
    assert m["floor.year1.disposable_cash"] == pytest.approx(m["year1.disposable_cash"])


def test_bonus_paid_after_the_year_is_taxed_in_the_next_calendar_year(rules):
    # Paid in February 2028, after separate bonus taxation expired (2027-12-31): combined with
    # 2028 income. 2027: T(540,000) = 109,080. 2028: T(150,000 + 600,000 - 60,000) = 155,580,
    # shared by income: job year 1 holds 150,000 of 750,000 -> 31,116.
    on_time = project(target_offer(), make_profile(start_year=2027), rules, BASE).years[0]
    late = project(target_offer(bonus_payment_delay_months=2), make_profile(start_year=2027),
                   rules, BASE).years[0]
    assert on_time.income_tax == pytest.approx(109080 + 28590)  # separate: 150,000 x 20% - 1,410
    assert late.income_tax == pytest.approx(109080 + 31116)
    assert late.bonus_method == "combined"
