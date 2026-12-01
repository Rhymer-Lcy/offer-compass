"""Projection arithmetic against hand calculations (fictional city 'testville', 2025-26 rules:
SI/HF bases 5000-30000, employee 8% + 2% + 0.5% + 3 yuan fixed, HF default 7%)."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.finance import project, vested_fraction
from offer_compass.quantity import Picker

BASE = Picker("base")


def year1(offer, profile=None, rules=None, **kw):
    return project(offer, profile or make_profile(), rules, BASE, **kw)


def test_plain_salary_year(rules):
    y = year1(make_offer(), rules=rules).years[0]
    # SI: 20000 x 10.5% + 3 = 2103/month; HF: 20000 x 7% = 1400/month
    assert y.employee_si == pytest.approx(25236)
    assert y.employee_hf == pytest.approx(16800)
    # taxable 240000 - 60000 - 25236 - 16800 = 137964 -> 11276.4
    assert y.income_tax == pytest.approx(11276.4)
    assert y.disposable_cash == pytest.approx(186687.6)
    assert y.housing_fund == pytest.approx(33600)
    assert y.pension_account == pytest.approx(19200)
    assert y.medical_account == pytest.approx(4800)
    # valuations are all 1.0 in the test profile
    assert y.net_value == pytest.approx(186687.6 + 33600 + 19200 + 4800)
    assert y.bonus_method == "combined"  # no bonus at all


def test_bonus_taxed_separately_when_cheaper(rules):
    o = make_offer(compensation={"monthly_base": 25000, "months_per_year": 14})
    y = year1(o, rules=rules).years[0]
    # SI 25000 x 10.5% + 3 = 2628 -> 31536; HF 1750 -> 21000
    # taxable without bonus: 300000 - 60000 - 31536 - 21000 = 187464 -> 20572.8
    # bonus 50000: 4166.67/month -> 10%: 5000 - 210 = 4790; combined would be 30572.8
    assert y.annual_bonus == pytest.approx(50000)
    assert y.bonus_method == "separate"
    assert y.income_tax == pytest.approx(25362.8)


def test_probation_and_contribution_bases(rules):
    o = make_offer(compensation={"probation_months": 6, "probation_pay_ratio": 0.8})
    assert year1(o, rules=rules).years[0].regular_wages == pytest.approx(216000)
    high = make_offer(compensation={"monthly_base": 40000})
    assert year1(high, rules=rules).years[0].employee_si == pytest.approx(12 * (30000 * 0.105 + 3))
    low = make_offer(social_insurance={"base": "minimum"})
    y = year1(low, rules=rules).years[0]
    assert y.employee_si == pytest.approx(12 * (5000 * 0.105 + 3))
    assert y.employee_hf == pytest.approx(12 * 5000 * 0.07)


def test_separate_medical_base_bounds(rules):
    # Shenzhen/Guangzhou style: medical has its own ceiling above the pension ceiling.
    o = make_offer(compensation={"monthly_base": 40000},
                   social_insurance={"city_overrides": {"medical_base_max": 35000}})
    y = year1(o, rules=rules).years[0]
    # pension + unemployment on 30000 (ceiling), medical on 35000, plus 3 yuan
    assert y.employee_si == pytest.approx(12 * (30000 * 0.085 + 35000 * 0.02 + 3))
    assert y.medical_account == pytest.approx(12 * 35000 * 0.02)


def test_housing_fund_rate_clamped_with_note(rules):
    o = make_offer(social_insurance={"housing_fund_rate": 0.04})
    p = year1(o, rules=rules)
    assert p.years[0].employee_hf == pytest.approx(12 * 20000 * 0.05)
    assert any("outside the city range" in n for n in p.notes)


def test_city_override(rules):
    o = make_offer(social_insurance={"city_overrides": {"si_base_max": 10000}})
    p = year1(o, rules=rules)
    assert p.years[0].employee_si == pytest.approx(12 * (10000 * 0.105 + 3))
    bad = make_offer(social_insurance={"city_overrides": {"si_base_maximum": 1}})
    with pytest.raises(ValueError, match="unknown city_overrides"):
        year1(bad, rules=rules)


def test_bonus_policy_expiry(rules):
    o = make_offer(compensation={"monthly_base": 25000, "months_per_year": 14})
    p = year1(o, make_profile(start_year=2028), rules)
    assert p.years[0].bonus_method == "combined"
    assert any("expired on 2027-12-31" in n for n in p.notes)
    assert any("no published version is in force on 1 July of 2028" in n for n in p.notes)
    p2 = year1(o, make_profile(start_year=2028, tax={"assume_expiring_policies_extended": True}),
               rules)
    assert p2.years[0].bonus_method == "separate"
    assert any("assumed the separate annual-bonus taxation is extended" in n for n in p2.notes)


def test_per_year_notes_merge_into_one_line(rules):
    o = make_offer(compensation={"monthly_base": 25000, "months_per_year": 14})
    p = project(o, make_profile(start_year=2027, horizon_years=3), rules, BASE)
    stale = [n for n in p.notes if "no published version" in n]
    assert stale == [stale[0]] and "1 July of 2027-2029" in stale[0]
    expired = [n for n in p.notes if "annual-bonus taxation expired" in n]
    assert len(expired) == 1 and expired[0].startswith("2028-2029:")


def test_rule_version_selection(rules):
    p = year1(make_offer(), make_profile(start_year=2024), rules)
    assert p.years[0].employee_si == pytest.approx(12 * 20000 * 0.105)  # 2024 version: no fixed
    p = year1(make_offer(), make_profile(start_year=2023), rules)
    assert any("used the earliest version" in n for n in p.notes)


def test_listed_rsu_in_foreign_currency(rules):
    o = make_offer(equity={"kind": "rsu", "units": 1000, "price_per_unit": 100, "currency": "USD",
                           "vesting_schedule": [0.25, 0.25, 0.25, 0.25], "listed": True})
    p = make_profile(fx={"USD": 7.0})
    y = year1(o, p, rules).years[0]
    # 250 units x 700 CNY = 175000; separate annual table: 175000 x 20% - 16920 = 18080
    assert y.equity_vest_value == pytest.approx(175000)
    assert y.equity_tax == pytest.approx(18080)
    assert y.equity_valued == pytest.approx(156920)


def test_private_option_deferral_and_realization(rules):
    o = make_offer(equity={"kind": "option", "units": 10000, "strike_price": 1, "price_per_unit": 5,
                           "vesting_schedule": [0.25, 0.25, 0.25, 0.25],
                           "realization_factor": 0.5})
    y = year1(o, rules=rules).years[0]
    # 2500 units x (5 - 1) = 10000; 20% = 2000; (10000 - 2000) x 0.5
    assert y.equity_vest_value == pytest.approx(10000)
    assert y.equity_tax == pytest.approx(2000)
    assert y.equity_valued == pytest.approx(4000)


def test_vesting_cliff_and_monthly_interpolation():
    s = [0.25, 0.25, 0.25, 0.25]
    assert vested_fraction(s, 12, 11) == 0
    assert vested_fraction(s, 12, 12) == pytest.approx(0.25)
    assert vested_fraction(s, 12, 18) == pytest.approx(0.375)
    assert vested_fraction(s, 18, 17) == 0
    assert vested_fraction(s, 18, 18) == pytest.approx(0.375)
    assert vested_fraction(s, 12, 60) == pytest.approx(1.0)


def test_cliff_beyond_first_year(rules):
    o = make_offer(equity={"kind": "rsu", "units": 1000, "price_per_unit": 10,
                           "vesting_schedule": [0.25, 0.25, 0.25, 0.25], "cliff_months": 18,
                           "listed": True})
    p = project(o, make_profile(horizon_years=2), rules, BASE)
    assert p.years[0].equity_vest_value == 0
    assert p.years[1].equity_vest_value == pytest.approx(5000)  # 50% of 1000 x 10


def test_stress_test_at_twelve_months(rules):
    o = make_offer(compensation={"months_per_year": 13, "performance_bonus_months": 2,
                                 "signing_bonus": 50000, "signing_bonus_clawback_months": 24},
                   living_costs={"rent_monthly": 5000})
    prof = make_profile(stress={"tenure_months": 12, "gap_months": 3})
    s = project(o, prof, rules, BASE, months_limit=12)
    y = s.years[0]
    assert y.signing_bonus == 0  # repaid inside the clawback window
    assert y.annual_bonus == pytest.approx(20000)  # 13th month accrues, variable bonus forfeited
    assert y.severance == pytest.approx(260000 / 12)  # N = 1 x average monthly wage
    assert y.living_costs == pytest.approx(5000 * 15)


def test_stress_test_partial_year(rules):
    o = make_offer(compensation={"months_per_year": 13, "performance_bonus_months": 2})
    s = project(o, make_profile(), rules, BASE, months_limit=18)
    y1, y2 = s.years
    assert (y1.months, y2.months) == (12, 6)
    assert y1.annual_bonus == pytest.approx(60000)  # full year: extra month + 2 months variable
    assert y2.annual_bonus == pytest.approx(10000)  # half of the extra month only
    assert y2.severance == pytest.approx(2 * 130000 / 6)  # 18 months -> N = 2


def test_severance_cap(rules):
    o = make_offer(compensation={"monthly_base": 50000})
    s = project(o, make_profile(), rules, BASE, months_limit=12)
    assert s.years[0].severance == pytest.approx(30000)  # capped at the city ceiling


def test_flat_jurisdiction_with_fx():
    o = make_offer(jurisdiction="flat", city=None, currency="USD",
                   compensation={"monthly_base": 10000},
                   flat_tax={"income_tax_rate": 0.3, "employee_contribution_rate": 0.1,
                             "restricted_contribution_rate": 0.05})
    y = year1(o, make_profile(fx={"USD": 7.0})).years[0]
    # gross 120000; contributions 12000; tax (120000 - 12000) x 30% = 32400
    assert y.disposable_cash == pytest.approx(75600 * 7)
    assert y.enterprise_annuity == pytest.approx(6000 * 7)


def test_discounting_raise_inkind_and_extra_cash(rules):
    o = make_offer(compensation={"annual_raise": 0.1},
                   benefits={"in_kind_monthly": 800, "in_kind_annual": 6000})
    prof = make_profile(horizon_years=2, discount_rate=0.1,
                        valuation={"in_kind": 0.5})
    p = project(o, prof, rules, BASE)
    assert p.years[1].regular_wages == pytest.approx(264000)
    assert p.years[0].pv_factor == pytest.approx(1.1 ** -0.5)
    assert p.years[1].pv_factor == pytest.approx(1.1 ** -1.5)
    assert p.years[0].in_kind_valued == pytest.approx(7800)
    q = project(o, prof, rules, BASE, extra_annual_cash=10000)
    assert q.years[0].disposable_cash - p.years[0].disposable_cash == pytest.approx(10000)
    assert p.pv("net_value") == pytest.approx(sum(y.net_value * y.pv_factor for y in p.years))


def test_missing_fx_rate_is_an_error(rules):
    o = make_offer(equity={"kind": "rsu", "units": 1, "price_per_unit": 1, "currency": "EUR",
                           "vesting_schedule": [1.0]})
    with pytest.raises(ValueError, match="no exchange rate for EUR"):
        year1(o, rules=rules)


def test_city_without_rule_pack_is_estimated_not_dropped(rules):
    o = make_offer(city="atlantis", compensation={"monthly_base": 50000})
    p = year1(o, rules=rules)
    y = p.years[0]
    # national standard employee rates on the full wage (no ceiling): 8% + 2% + 0.5%
    assert y.employee_si == pytest.approx(12 * 50000 * 0.105)
    assert y.employee_hf == pytest.approx(12 * 50000 * 0.05)
    assert any("atlantis: no social insurance rule pack" in n and "to verify" in n
               for n in p.notes)
    assert any("marked 'estimated'" in n for n in p.notes)


def test_housing_fund_value_range_and_offer_override(rules):
    # 20000 x 7% x 2 sides x 12 = 33600 of housing fund in the year
    prof = make_profile(valuation={"housing_fund": {"low": 0.9, "base": 0.9, "high": 1.0}})
    o = make_offer()
    assert project(o, prof, rules, Picker("base")).years[0].restricted_valued == \
        pytest.approx(33600 * 0.9 + 19200 + 4800)
    assert project(o, prof, rules, Picker("optimistic")).years[0].restricted_valued == \
        pytest.approx(33600 * 1.0 + 19200 + 4800)
    # an offer whose city cannot use the fund for this mortgage overrides the profile
    o2 = make_offer(social_insurance={"housing_fund_value": 0.5})
    assert project(o2, prof, rules, Picker("base")).years[0].restricted_valued == \
        pytest.approx(33600 * 0.5 + 19200 + 4800)
    with pytest.raises(ValueError, match="0..1.2"):
        make_profile(valuation={"housing_fund": [0.5, 1.5]})


def test_year1_cash_evidence_by_source(rules):
    from offer_compass.evaluate import Evaluator

    o = make_offer(compensation={
        "monthly_base": {"value": 20000, "source": "verified"}, "months_per_year": 13,
        "performance_bonus_months": {"low": 0, "base": 2, "high": 3, "source": "stated"},
        "signing_bonus": {"value": 20000, "source": "estimate"}})
    p = year1(o, rules=rules)
    assert p.evidence == pytest.approx({"verified": 13 * 20000, "stated": 40000,
                                        "estimate": 20000})
    m, _, _ = Evaluator(make_profile(), [o], rules).metrics(o, BASE)
    assert m["evidence.year1_written_share"] == pytest.approx(260000 / 320000)


def test_foreign_currency_option_strike_is_converted(rules):
    # Review finding F05: 1,000 USD options, price 10, strike 5, 7 CNY per USD -> 35,000 CNY.
    o = make_offer(equity={"kind": "option", "units": 1000, "strike_price": 5,
                           "price_per_unit": 10, "currency": "USD", "vesting_schedule": [1.0],
                           "cliff_months": 0, "listed": True})
    y = year1(o, make_profile(fx={"USD": 7.0}), rules).years[0]
    assert y.equity_vest_value == pytest.approx(35000)
