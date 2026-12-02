"""Package variants of one employer share the draws of their common uncertain inputs."""

import pytest
from conftest import make_offer, make_profile

from offer_compass.evaluate import Evaluator, evaluate, link_variants


def pair(variant: bool):
    a = make_offer(id="a", name="A", workload={"weekly_hours": [40, 60]},
                   ratings={"career": {"learning": [2, 4]}})
    b = make_offer(id="b", name="B", compensation={"monthly_base": 20500},
                   workload={"weekly_hours": [40, 60]},
                   ratings={"career": {"learning": [2, 4]}},
                   **({"variant_of": "a"} if variant else {}))
    return a, b


def test_identical_inputs_become_one_object():
    a, b = pair(variant=True)
    assert a.workload.weekly_hours is not b.workload.weekly_hours
    root = link_variants([a, b])
    assert root == {"a": "a", "b": "a"}
    assert b.workload.weekly_hours is a.workload.weekly_hours
    assert b.ratings["career"]["learning"] is a.ratings["career"]["learning"]
    assert b.compensation.monthly_base is not a.compensation.monthly_base  # they differ
    ev = Evaluator(make_profile(), [a, b])
    # an unrated sub-criterion is one placeholder per employer
    assert ev.rating(b, "career", "team_quality") is ev.rating(a, "career", "team_quality")


@pytest.mark.parametrize("variant", [True, False])
def test_shared_draws_isolate_the_package_difference(rules, variant):
    prof = make_profile(robustness={"samples": 300}, criteria={
        "financial": {"swing": 100, "worst": 100000, "best": 400000},
        "workload": {"swing": 50, "worst": 70, "best": 40},
        "career": {"swing": 50, "sub": {"learning": 1, "team_quality": 1}}})
    ev = evaluate(prof, list(pair(variant)), rules)
    mc = ev.robustness["monte_carlo"]
    if variant:
        # B pays more and is otherwise identical: ahead in every sample, not by chance
        row = mc["variants"]["b|a"]
        assert row["inputs"] == 1.0 and row["financial_only"] == 1.0
        assert mc["modes"]["inputs"]["b"] == 1.0
    else:
        # independent draws of hours and ratings blur the same comparison
        assert "variants" not in mc
        assert mc["modes"]["inputs"]["b"] < 0.9


def test_variant_must_name_an_original_offer():
    a, b = pair(variant=True)
    c = make_offer(id="c", name="C", variant_of="b")
    with pytest.raises(ValueError, match="original offer"):
        link_variants([a, b, c])
    d = make_offer(id="d", name="D", variant_of="zzz")
    with pytest.raises(ValueError, match="names no other offer"):
        link_variants([a, d])


def test_frontier_and_missing_information_compare_other_employers(rules):
    a, b = pair(variant=True)
    c = make_offer(id="c", name="C", compensation={"monthly_base": 15000},
                   workload={"weekly_hours": [40, 60]},
                   ratings={"career": {"learning": 2, "team_quality": 2}})
    prof = make_profile(criteria={
        "financial": {"swing": 100, "worst": 100000, "best": 400000},
        "workload": {"swing": 50, "worst": 70, "best": 40},
        "career": {"swing": 50, "sub": {"learning": 1, "team_quality": 1}}})
    ev = evaluate(prof, [a, b, c], rules)
    assert [r.offer_id for r in ev.results][:2] == ["b", "a"]
    fr = ev.robustness["frontier"]
    assert fr["leader"] == "b" and fr["runner_up"] == "c"  # not its own variant `a`
    mi = ev.robustness["missing_information"]
    # b's unknowns at worst still beat c (fully rated); a's best (above b's worst) is no rival
    rows = mi["by_offer"]
    assert rows["c"]["best"] < rows["b"]["worst"] < rows["a"]["best"]
    assert mi["robust"] is True
