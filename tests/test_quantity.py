import random

import pytest
from pydantic import ValidationError

from offer_compass.quantity import Picker, Q, Source


def test_shorthands():
    assert Q.model_validate(5) == Q(low=5, base=5, high=5)
    q = Q.model_validate([2, 6])
    assert (q.low, q.base, q.high) == (2, 4, 6)
    q = Q.model_validate([1, 2, 6])
    assert (q.low, q.base, q.high) == (1, 2, 6)
    q = Q.model_validate({"value": 3, "source": "verified"})
    assert q.source is Source.VERIFIED and q.is_exact
    q = Q.model_validate({"low": 1, "high": 3})
    assert q.base == 2
    assert Q.model_validate(7).source is Source.UNSPECIFIED


@pytest.mark.parametrize("bad", [[3, 1], [1, 5, 2], {"value": 1, "base": 1}, "x", True, [1],
                                 {"low": 1}, {"value": 1, "source": "rumour"},
                                 {"value": 1, "extra": 2}])
def test_rejects_bad_input(bad):
    with pytest.raises(ValidationError):
        Q.model_validate(bad)


def test_picker_directions():
    q = Q.model_validate([10, 20, 40])
    assert Picker("base")(q) == 20
    assert Picker("pessimistic")(q, benefit=True) == 10
    assert Picker("pessimistic")(q, benefit=False) == 40
    assert Picker("optimistic")(q, benefit=True) == 40
    assert Picker("optimistic")(q, benefit=False) == 10
    assert Picker("base")(None, default=7) == 7
    with pytest.raises(ValueError):
        Picker("worst")


def test_random_picker_stays_in_range_and_is_seeded():
    # One picker is one sample; a stream of samples uses a fresh picker per draw.
    q = Q.model_validate([10, 20, 40])
    r1, r2 = random.Random(1), random.Random(1)
    first = [Picker(rng=r1)(q) for _ in range(5)]
    assert first == [Picker(rng=r2)(q) for _ in range(5)]
    assert len(set(first)) == 5  # a real sequence, not one value repeated
    r = random.Random(2)
    assert all(10 <= Picker(rng=r)(q) <= 40 for _ in range(500))
    assert Picker(rng=r)(Q.model_validate(3)) == 3


def test_scaled_keeps_order_for_negative_factor():
    q = Q.model_validate([1, 2, 3]).scaled(-1)
    assert (q.low, q.base, q.high) == (-3, -2, -1)


def test_temporary_quantities_never_share_a_draw():
    # Review finding F11: a quantity created and dropped inside one sample (an unrated
    # sub-criterion) must not inherit the draw of an earlier, already released one.
    pick = Picker(rng=random.Random(0))
    draws = [pick(Q.model_validate([1, 3, 5])) for _ in range(10)]
    assert len(set(draws)) == 10


def test_unrated_subcriteria_are_independent_and_profile_values_shared(rules):
    from conftest import make_offer, make_profile

    from offer_compass.evaluate import Evaluator

    prof = make_profile(valuation={"housing_fund": [0.5, 0.8, 1.0]},
                        criteria={"career": {"swing": 50, "sub": {f"s{k}": 1 for k in range(8)}}})
    a, b = make_offer(id="a"), make_offer(id="b")
    ev = Evaluator(prof, [a, b], rules)
    for seed in range(4):
        pick = Picker(rng=random.Random(seed))
        ma, pa, _ = ev.metrics(a, pick, with_stress=False)
        mb, pb, _ = ev.metrics(b, pick, with_stress=False)
        ratings = [ma[f"rating.career.s{k}"] for k in range(8)]
        assert len(set(ratings)) == 8  # independent within an offer
        assert ma["rating.career.s0"] != mb["rating.career.s0"]  # and across offers
        # the profile's housing-fund value is one draw shared by both offers
        ya, yb = pa.years[0], pb.years[0]
        assert ya.restricted_valued - ya.enterprise_annuity - ya.pension_account \
            - ya.medical_account == pytest.approx(
                (yb.restricted_valued - yb.enterprise_annuity - yb.pension_account
                 - yb.medical_account) * ya.housing_fund / yb.housing_fund)
