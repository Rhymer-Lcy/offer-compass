"""Remote, contractor and foreign-currency offers."""

import pytest
from conftest import make_offer, make_profile
from pydantic import ValidationError

from offer_compass.evaluate import evaluate
from offer_compass.finance import project
from offer_compass.quantity import Picker


def test_overseas_remote_service_fee_offer(rules):
    o = make_offer(id="remote", city=None, currency="USD",
                   compensation={"monthly_base": 10000, "income_type": "service_fee"},
                   social_insurance={"base": "none"},
                   workload={"weekly_hours": 40, "office_days_per_week": 0,
                             "commute_minutes_one_way": 60})
    prof = make_profile(fx={"USD": 7.0})
    y = project(o, prof, rules, Picker("base")).years[0]
    # 70000 CNY/month -> 840000; taxable 0.8 x 840000 - 60000 = 612000 -> x30% - 52920
    assert y.gross_cash == pytest.approx(840000)
    assert y.income_tax == pytest.approx(130680)
    assert y.employee_contributions == 0 and y.housing_fund == 0
    assert y.disposable_cash == pytest.approx(709320)
    assert y.bonus_method == "service fee"
    s = project(o, prof, rules, Picker("base"), months_limit=12)
    assert s.years[0].severance == 0
    assert any("no statutory severance" in n for n in s.notes)
    ev = evaluate(prof, [o], rules)
    assert ev.offers["remote"].numbers["workload.weekly_time"][1] == 40  # no commute when remote
    assert ev.offers["remote"].texts["offer.city"] == "none"


def test_living_costs_in_their_own_currency(rules):
    o = make_offer(currency="USD", city=None, social_insurance={"base": "none"},
                   compensation={"monthly_base": 10000},
                   living_costs={"currency": "CNY", "rent_monthly": 5000})
    y = project(o, make_profile(fx={"USD": 7.0}), rules, Picker("base")).years[0]
    assert y.living_costs == pytest.approx(60000)  # stays CNY, not 5000 USD


def test_city_still_required_with_contributions():
    with pytest.raises(ValidationError, match="needs a city"):
        make_offer(city=None)
