from __future__ import annotations

import copy
from pathlib import Path

import pytest

from offer_compass.models import Offer, Profile
from offer_compass.rules import load_rules

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parent.parent

BASE_PROFILE = {
    "name": "test",
    "synthetic": True,
    "start_year": 2025,
    "horizon_years": 1,
    "discount_rate": 0.0,
    "risk_attitude": {"pessimism": 0.0},
    "valuation": {
        "housing_fund": 1.0, "medical_account": 1.0, "pension_account": 1.0,
        "enterprise_annuity": 1.0, "in_kind": 1.0,
        "equity_realization_listed": 1.0, "equity_realization_private": 1.0,
    },
    "criteria": {
        "financial": {"swing": 100},
        "workload": {"swing": 50},
        "career": {"swing": 50, "sub": {"learning": 1, "team_quality": 1}},
    },
    "robustness": {"samples": 0},
}

BASE_OFFER = {
    "id": "a",
    "name": "Offer A",
    "synthetic": True,
    "city": "testville",
    "compensation": {"monthly_base": 20000},
    "workload": {"weekly_hours": 40},
}


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


@pytest.fixture(scope="session")
def rules():
    return load_rules("cn", [FIXTURES / "rules"])


def make_profile(**over) -> Profile:
    return Profile.model_validate(merge(BASE_PROFILE, over))


def make_offer(**over) -> Offer:
    return Offer.model_validate(merge(BASE_OFFER, over))
