"""Tax arithmetic. Expected values are computed by hand in the comments, not by the code."""

import pytest

from offer_compass.tax import (
    bonus_notch,
    bonus_separate_tax,
    progressive,
    quick_deduction_tax,
    severance_months,
)


@pytest.fixture()
def iit(rules):
    v, _ = rules.iit_for(2025)
    return v


def test_annual_table_hand_values(iit):
    b = iit.annual_brackets
    assert progressive(0, b) == 0
    assert progressive(-5, b) == 0
    assert progressive(36000, b) == pytest.approx(1080)  # 36000 x 3%
    # 137964: 1080 + (137964 - 36000) x 10% = 1080 + 10196.4
    assert progressive(137964, b) == pytest.approx(11276.4)
    # 500000: 1080 + 10800 + 31200 + 30000 + 24000
    assert progressive(500000, b) == pytest.approx(97080)


def test_quick_deductions_match_marginal_schedule(iit):
    """The YAML quick deductions must reproduce the marginal schedule exactly; a typo in any
    quick deduction makes this fail."""
    for amount in [1, 35999, 36000, 36001, 100000, 144000, 144001, 299999, 300000, 420000,
                   500000, 660000, 959999, 960000, 960001, 2_000_000]:
        assert quick_deduction_tax(amount, iit.annual_brackets) == pytest.approx(
            progressive(amount, iit.annual_brackets), abs=1e-6)


def test_monthly_bonus_table_is_annual_over_twelve(iit):
    monthly = iit.policies["annual_bonus_separate"].monthly_brackets
    annual = iit.annual_brackets
    assert len(monthly) == len(annual) == 7
    for m, a in zip(monthly, annual, strict=True):
        assert m.rate == a.rate
        assert m.quick_deduction == pytest.approx(a.quick_deduction / 12)
        if a.upto is None:
            assert m.upto is None
        else:
            assert m.upto == pytest.approx(a.upto / 12)


def test_bonus_separate_and_notch(iit):
    mb = iit.policies["annual_bonus_separate"].monthly_brackets
    assert bonus_separate_tax(36000, mb) == pytest.approx(1080)  # 3000/month -> 3%
    # 36001: 3000.08/month -> 10%: 3600.1 - 210
    assert bonus_separate_tax(36001, mb) == pytest.approx(3390.1)
    threshold, excess = bonus_notch(36001, mb)
    assert threshold == 36000
    # net at 36001 = 32610.9; net at 36000 = 34920
    assert excess == pytest.approx(2309.1)
    assert bonus_notch(36000, mb) is None
    assert bonus_notch(60000, mb) is None  # far enough above the notch
    assert bonus_separate_tax(0, mb) == 0


@pytest.mark.parametrize(
    "months,n", [(0, 0), (1, 0.5), (5, 0.5), (6, 1), (12, 1), (13, 1.5), (18, 2), (24, 2)]
)
def test_statutory_severance_months(months, n):
    assert severance_months(months) == n
