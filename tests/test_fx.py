from __future__ import annotations

from datetime import date

import pytest
from conftest import make_offer, make_profile
from pydantic import ValidationError

from offer_compass.cli import fx_warnings
from offer_compass.finance import project
from offer_compass.quantity import Picker

USD = {"rate": [6.5, 7.0, 7.5], "as_of": "2026-11-30", "source": "test quote"}


def usd_offer(**over):
    return make_offer(currency="USD", social_insurance={"base": "none"}, city=None,
                      compensation={"monthly_base": 10000, "income_type": "service_fee"}, **over)


def gross(offer, profile, scenario, rules):
    return project(offer, profile, rules, Picker(scenario)).years[0].gross_cash


def test_income_currency_range_is_a_scenario_parameter(rules):
    p = make_profile(fx={"USD": USD})
    o = usd_offer()
    assert gross(o, p, "pessimistic", rules) == pytest.approx(12 * 10000 * 6.5)
    assert gross(o, p, "base", rules) == pytest.approx(12 * 10000 * 7.0)
    assert gross(o, p, "optimistic", rules) == pytest.approx(12 * 10000 * 7.5)


def test_cost_currency_takes_the_other_end(rules):
    p = make_profile(fx={"USD": USD})
    o = make_offer(living_costs={"currency": "USD", "rent_monthly": 1000})
    costs = {s: project(o, p, rules, Picker(s)).years[0].living_costs
             for s in ("pessimistic", "optimistic")}
    assert costs["pessimistic"] == pytest.approx(12 * 1000 * 7.5)
    assert costs["optimistic"] == pytest.approx(12 * 1000 * 6.5)


def test_one_rate_per_sample(rules):
    import random

    p = make_profile(fx={"USD": USD})
    o = usd_offer(living_costs={"currency": "USD", "rent_monthly": 1000})
    y = project(o, p, rules, Picker(rng=random.Random(3))).years[0]
    rate_income = y.gross_cash / (12 * 10000)
    rate_cost = y.living_costs / (12 * 1000)
    assert rate_income == pytest.approx(rate_cost)
    assert 6.5 <= rate_income <= 7.5


def test_shorthands_and_validation():
    p = make_profile(fx={"USD": 7.1, "HKD": [0.88, 0.95], "EUR": USD})
    assert p.fx["USD"].rate.base == 7.1 and p.fx["HKD"].rate.low == 0.88
    assert p.fx["EUR"].as_of == date(2026, 11, 30)
    assert p.fx["CNY"].rate.base == 1.0
    with pytest.raises(ValidationError, match="positive"):
        make_profile(fx={"USD": [0, 7]})
    with pytest.raises(ValidationError, match="exactly 1"):
        make_profile(fx={"CNY": 1.1})


def test_report_lists_the_rate_with_date_and_source(rules):
    p = make_profile(fx={"USD": USD})
    used = project(usd_offer(), p, rules, Picker("base")).rules_used
    assert "exchange rate USD = 7 (6.5-7.5) CNY as of 2026-11-30, test quote" in used


def test_stale_undated_and_unsourced_rates_warn():
    p = make_profile(fx={"USD": USD, "HKD": 0.9})
    w = fx_warnings(p, date(2026, 12, 1))
    assert w == ["exchange rate HKD has no as_of date", "exchange rate HKD has no source"]
    w = fx_warnings(p, date(2027, 6, 1))
    assert any("USD is dated 2026-11-30, more than 90 days ago" in x for x in w)


def test_direction_follows_net_exposure(rules):
    # Review finding F07: pay of 1,000 USD a month but rent of 3,000 USD: net short USD, so a
    # stronger USD is the pessimistic case.
    p = make_profile(fx={"USD": USD})
    o = make_offer(currency="USD", social_insurance={"base": "none"}, city=None,
                   compensation={"monthly_base": 1000, "income_type": "service_fee"},
                   living_costs={"currency": "USD", "rent_monthly": 3000})
    nv = {s: project(o, p, rules, Picker(s)).years[0].net_value
          for s in ("pessimistic", "base", "optimistic")}
    assert nv["pessimistic"] < nv["base"] < nv["optimistic"]
    assert project(o, p, rules, Picker("pessimistic")).years[0].living_costs == \
        pytest.approx(12 * 3000 * 7.5)


def test_direction_uses_after_tax_exposure(rules):
    # Review finding F15: 10,000 USD pay taxed at 30% against 8,000 USD rent is long USD before
    # tax but short after tax (7,000 - 8,000 a month): a stronger USD is the pessimistic case.
    from offer_compass.evaluate import Evaluator

    p = make_profile(fx={"USD": {"rate": [6.5, 7.0, 7.5]}})
    o = make_offer(currency="USD", jurisdiction="flat", city=None,
                   flat_tax={"income_tax_rate": 0.3}, compensation={"monthly_base": 10000},
                   living_costs={"currency": "USD", "rent_monthly": 8000})
    lo, base, hi = Evaluator(p, [o], rules).gather(o).numbers["pv.net_value"]
    assert lo == pytest.approx(-12 * 1000 * 7.5)
    assert lo < base < hi


def test_direction_is_measured_per_scenario(rules):
    # Review finding F20: long USD in the base case (7,000 after tax against 6,500 rent), short at
    # the pessimistic pay (5,600 against 6,500): the pessimistic scenario must use the high rate.
    from offer_compass.evaluate import Evaluator

    p = make_profile(fx={"USD": {"rate": [6.5, 7.0, 7.5]}})
    o = make_offer(currency="USD", jurisdiction="flat", city=None,
                   flat_tax={"income_tax_rate": 0.3},
                   compensation={"monthly_base": [8000, 10000, 12000]},
                   living_costs={"currency": "USD", "rent_monthly": 6500})
    lo, base, hi = Evaluator(p, [o], rules).gather(o).numbers["pv.net_value"]
    assert lo == pytest.approx(-(6500 - 5600) * 12 * 7.5)
    assert base == pytest.approx((7000 - 6500) * 12 * 7.0)
    assert hi == pytest.approx((8400 - 6500) * 12 * 7.5)
