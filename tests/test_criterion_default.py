"""Numeric criteria with a default for offers that lack the metric."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import evaluate


def test_criterion_default_for_missing_fact(rules):
    crit = {"financial": {"swing": 100},
            "remote": {"swing": 40, "metric": "fact.overseas_full_remote", "default": 0,
                       "worst": 0, "best": 1}}
    a = make_offer(id="a")
    r = make_offer(id="r", facts={"overseas_full_remote": True})
    ev = evaluate(make_profile(criteria=crit), [a, r], rules)
    by = {x.offer_id: x for x in ev.results}
    assert by["r"].criteria["remote"].mid == 100 and by["a"].criteria["remote"].mid == 0
    crit["remote"].pop("default")
    with pytest.raises(KeyError, match="missing for some"):
        evaluate(make_profile(criteria=crit), [a, r], rules)
