"""Horizon sensitivity."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import evaluate


def test_horizon_sensitivity_matches_direct_evaluation(rules):
    a = make_offer(id="a", compensation={"monthly_base": 20000, "annual_raise": 0.0})
    b = make_offer(id="b", compensation={"monthly_base": 18000, "annual_raise": 0.15})
    prof = make_profile(horizon_years=2, robustness={"samples": 0, "horizons": [1, 3, 5]})
    hz = evaluate(prof, [a, b], rules).robustness["horizons"]
    assert list(hz["by_horizon"]) == [1, 2, 3, 5]
    direct = evaluate(make_profile(horizon_years=5), [a, b], rules, robustness=False)
    for r in direct.results:
        assert hz["by_horizon"][5][r.offer_id]["score"] == pytest.approx(r.point)
        assert hz["by_horizon"][5][r.offer_id]["rank"] == r.rank
    # a fast raise overtakes a higher start salary over a long horizon
    assert hz["leaders"][1] == "a" and hz["leaders"][5] == "b" and hz["stable"] is False
