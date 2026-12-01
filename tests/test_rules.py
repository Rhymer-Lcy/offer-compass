"""The shipped rule packs: structure, provenance and internal consistency."""

import datetime as dt

import pytest

from offer_compass.rules import load_rules, year_span

STATUSES = {"verified", "partial", "unverified", "estimated"}


@pytest.fixture(scope="module")
def builtin():
    return load_rules("cn")


def test_builtin_cities_have_sources_and_honest_status(builtin):
    assert set(builtin.cities) >= {"beijing", "shanghai", "shenzhen", "guangzhou", "hangzhou"}
    for city, versions in builtin.cities.items():
        for v in versions:
            assert v.sources, f"{city} {v.effective_from} has no sources"
            assert all("http" in s for s in v.sources)
            assert v.status in STATUSES
            if v.status != "verified":
                assert v.note.strip(), f"{city}: a non-verified version must say what is missing"
            assert v.si_base_min < v.si_base_max
            assert 0.07 <= v.employee_rates.pension <= 0.09
            assert v.hf_rate_max <= 0.12


def test_city_versions_do_not_overlap(builtin):
    for city, versions in builtin.cities.items():
        for a, b in zip(versions, versions[1:], strict=False):
            assert a.effective_to is not None and a.effective_to < b.effective_from, city


def test_iit_and_labour_have_sources(builtin):
    v = builtin.iit[0]
    assert v.sources and v.basic_deduction_annual == 60000
    for name in ("annual_bonus_separate", "listed_equity_separate", "private_equity_deferral"):
        assert v.policies[name].sources, name
    assert v.policies["annual_bonus_separate"].effective_to == dt.date(2027, 12, 31)
    assert builtin.labour is not None and builtin.labour.sources
    assert builtin.labour.annual_workdays == 365 - 104 - 13


def test_user_rules_extend_builtin(tmp_path, builtin):
    (tmp_path / "x.yaml").write_text(
        "jurisdiction: cn\nkind: cities\ncities:\n  mycity:\n    - effective_from: 2026-01-01\n"
        "      si_base_min: 1000\n      si_base_max: 2000\n"
        "      employee_rates: {pension: 0.08, medical: 0.02, unemployment: 0.005}\n"
        "      employer_rates: {pension: 0.16, medical: 0.08, unemployment: 0.005}\n"
        "      hf_base_min: 1000\n      hf_base_max: 2000\n      hf_rate_min: 0.05\n"
        "      hf_rate_max: 0.12\n      hf_rate_default: 0.05\n      sources: [mine]\n",
        encoding="utf-8")
    book = load_rules("cn", [tmp_path])
    assert "mycity" in book.cities and "shanghai" in book.cities
    v, note = book.city_for("atlantis", 2026)  # no pack: national fallback, flagged
    assert v.status == "estimated" and "to verify" in note
    book.cities.pop("_national_fallback")
    with pytest.raises(KeyError, match="no social insurance rules for city 'atlantis'"):
        book.city_for("atlantis", 2026)


def test_year_span():
    assert year_span([2029, 2027, 2028]) == "2027-2029"
    assert year_span([2027, 2029]) == "2027, 2029"
    assert year_span([2027, 2027]) == "2027"


def test_builtin_nanjing_high_earner_contributions():
    # Employee SI capped at the 2026 Jiangsu ceiling 25,127: 10.5% + 10 CNY = 2,648.335 a month;
    # housing fund capped at 42,400 x 12% = 5,088 a month.
    from conftest import make_offer, make_profile

    from offer_compass.finance import project
    from offer_compass.quantity import Picker
    from offer_compass.rules import load_rules

    o = make_offer(city="nanjing", compensation={"monthly_base": 60000},
                   social_insurance={"housing_fund_rate": 0.12})
    y = project(o, make_profile(start_year=2027), load_rules("cn"), Picker("base")).years[0]
    assert y.employee_si == pytest.approx(12 * 2648.335)
    assert y.employee_hf == pytest.approx(12 * 5088)
