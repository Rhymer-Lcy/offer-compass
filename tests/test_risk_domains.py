"""Pessimism by risk domain."""

import pytest
from conftest import make_offer, make_profile
from pydantic import ValidationError

from offer_compass.evaluate import evaluate


def test_risk_domains(rules):
    prof = make_profile(risk_attitude={"pessimism": 0.5, "by_domain": {"technical": 0.0}})
    assert prof.criteria["career"].risk_domain == "technical"
    assert prof.criteria["financial"].risk_domain == "financial"
    ev = evaluate(prof, [make_offer()], rules)  # career unrated -> band 0..100
    r = ev.results[0]
    c = r.criteria["career"]
    assert c.point == pytest.approx(c.mid)  # technical: risk neutral
    f = r.criteria["financial"]
    assert f.point == pytest.approx(f.mid - 0.5 * (f.mid - f.lo))
    assert r.point == pytest.approx(sum(ev.weights[k] * x.point for k, x in r.criteria.items()))
    with pytest.raises(ValidationError, match="by_domain"):
        make_profile(risk_attitude={"pessimism": 0.2, "by_domain": {"technical": 2}})


def test_negative_domain_coefficient_is_noted_and_leans_optimistic(rules):
    prof = make_profile(risk_attitude={"pessimism": 0.0, "by_domain": {"technical": -0.5}})
    ev = evaluate(prof, [make_offer()], rules)
    c = ev.results[0].criteria["career"]
    assert c.point == pytest.approx(c.mid + 0.5 * (c.hi - c.mid))
    assert any("negative pessimism" in n for n in ev.notes)
