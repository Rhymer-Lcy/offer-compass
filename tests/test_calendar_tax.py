"""China income tax settled per calendar year (annual reconciliation), hand-calculated.

Annual table: 3% to 36,000; 10% to 144,000 (quick deduction 2,520); 20% to 300,000 (16,920).
"""

from __future__ import annotations

import pytest
from conftest import make_offer, make_profile

from offer_compass.finance import project
from offer_compass.quantity import Picker

BASE = Picker("base")


def offer(**comp):
    return make_offer(city=None, social_insurance={"base": "none"},
                      compensation={"monthly_base": 20000, **comp})


def year1_tax(o, p, rules, **kw):
    return project(o, p, rules, BASE, **kw).years[0].income_tax


def test_january_start_is_one_tax_year(rules):
    # 240,000 - 60,000 = 180,000 -> 180,000 x 20% - 16,920 = 19,080
    assert year1_tax(offer(), make_profile(), rules) == pytest.approx(19080)


def test_mid_year_start_splits_the_job_year(rules):
    # Jul 2025 - Jun 2026. 2025: 120,000 - 60,000 -> 3,480. 2026 is completed with the next job
    # year: 240,000 - 60,000 -> 19,080, half of which belongs to job year 1 -> 9,540.
    p = make_profile(start_month=7)
    assert year1_tax(offer(), p, rules) == pytest.approx(3480 + 9540)


def test_other_income_shares_the_deductions(rules):
    # 2025: T(100,000 + 120,000 - 60,000) - T(100,000 - 60,000) = 15,080 - 1,480 = 13,600
    p = make_profile(start_month=7, tax={"other_income": {2025: 100000}})
    assert year1_tax(offer(), p, rules) == pytest.approx(13600 + 9540)


def test_bonus_taxed_in_the_calendar_year_it_is_paid(rules):
    # The 30,000 bonus of job year 1 is paid in June 2026. Separate: 30,000 / 12 = 2,500 -> 3%
    # -> 900, plus T(240,000 - 60,000) = 19,080 shared by income (9,540 each); combined would
    # cost T(210,000) = 25,080. Job year 1: 3,480 + 9,540 + 900.
    p = make_profile(start_month=7)
    proj = project(offer(performance_bonus_months=1.5), p, rules, BASE)
    assert proj.years[0].income_tax == pytest.approx(3480 + 9540 + 900)
    assert proj.years[0].bonus_method == "separate"


def test_part_year_job_gets_the_full_annual_deduction(rules):
    # Stress: the job ends after 6 months; the basic deduction is claimed for the whole year
    # at reconciliation: T(120,000 - 60,000) = 3,480 (not T(120,000 - 30,000) = 6,480).
    stress = project(offer(), make_profile(), rules, BASE, months_limit=6)
    assert stress.years[0].income_tax == pytest.approx(3480)


def test_sign_on_falls_in_the_first_month(rules):
    # December start, 10,000 a month, 50,000 sign-on. 2025: 60,000 - 60,000 -> 0.
    # 2026: 110,000 (job year 1) + 10,000 (December, job year 2) - 60,000 -> 3,480, of which
    # 110/120 belongs to job year 1.
    o = make_offer(city=None, social_insurance={"base": "none"},
                   compensation={"monthly_base": 10000, "signing_bonus": 50000})
    assert year1_tax(o, make_profile(start_month=12), rules) == pytest.approx(3480 * 110 / 120)


def test_special_deductions_count_twelve_months_per_calendar_year(rules):
    # 2025 with 1,000 a month of special deductions: T(120,000 - 72,000) = 48,000 x 10% - 2,520
    p = make_profile(start_month=7, tax={"special_deductions_monthly": 1000})
    tax_2026_share = (0.2 * (240000 - 72000) - 16920) / 2
    assert year1_tax(offer(), p, rules) == pytest.approx(2280 + tax_2026_share)


def test_probation_months_fall_in_their_own_calendar_year(rules):
    # Review finding F03: July start, 40,000 a month, six months at 80%, exit after 12 months.
    # 2027: 6 x 32,000 = 192,000 -> T(132,000) = 10,680; 2028: 240,000 -> T(180,000) = 19,080.
    o = make_offer(city=None, social_insurance={"base": "none"},
                   compensation={"monthly_base": 40000, "probation_months": 6,
                                 "probation_pay_ratio": 0.8})
    p = make_profile(start_year=2027, start_month=7)
    stress = project(o, p, rules, BASE, months_limit=12)
    assert stress.years[0].income_tax == pytest.approx(10680 + 19080)
