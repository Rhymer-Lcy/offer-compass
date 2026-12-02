"""Leaver terms: the share of vested equity kept on an early exit, by who ends the job."""

import pytest
from conftest import FIXTURES, make_offer, make_profile

from offer_compass.finance import project
from offer_compass.quantity import Picker
from offer_compass.rules import load_rules

RULES = load_rules("cn", [FIXTURES / "rules"])

GRANT = {"kind": "option", "units": 100000, "price_per_unit": 10,
         "vesting_schedule": [0.25, 0.25, 0.25, 0.25], "cliff_months": 12,
         "tax_treatment": "flat", "flat_tax_rate": 0.2}


def run(exit_type: str | None, retention: dict | None = None, tenure: int = 24):
    eq = dict(GRANT, retained_on_exit=retention) if retention else dict(GRANT)
    offer = make_offer(equity=eq)
    stress = {"tenure_months": tenure, "gap_months": 0}
    if exit_type:
        stress["exit"] = exit_type
    prof = make_profile(horizon_years=2, stress=stress)
    return project(offer, prof, RULES, Picker("base"), months_limit=tenure)


def test_default_keeps_all_vested_equity():
    p = run(None)
    # two of four annual tranches vested: 1,000,000 x 50%, taxed at 20%, realization 1
    assert p.total("equity_valued") == pytest.approx(400000)


def test_involuntary_and_voluntary_retention():
    terms = {"voluntary": 0.1, "involuntary": 0.5}
    inv = run("involuntary", terms)
    vol = run("voluntary", terms)
    assert inv.total("equity_valued") == pytest.approx(200000)
    assert vol.total("equity_valued") == pytest.approx(40000)
    # a resignation earns no statutory severance; a dismissal after two years does
    assert vol.total("severance") == 0
    assert inv.total("severance") > 0
    assert any("keeps 10% of the vested equity" in n for n in vol.notes)


def test_retention_does_not_touch_the_horizon_projection():
    offer = make_offer(equity=dict(GRANT, retained_on_exit={"voluntary": 0.1,
                                                             "involuntary": 0.5}))
    prof = make_profile(horizon_years=2)
    p = project(offer, prof, RULES, Picker("base"))
    assert p.total("equity_valued") == pytest.approx(400000)
