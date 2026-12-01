"""JSON report determinism across Python versions."""

from conftest import make_offer, make_profile

from offer_compass.evaluate import evaluate
from offer_compass.report import to_json


def test_json_floats_are_rounded(rules):
    ev = evaluate(make_profile(), [make_offer()], rules)
    data = to_json(ev, {})

    def floats(x):
        if isinstance(x, float):
            yield x
        elif isinstance(x, dict):
            for v in x.values():
                yield from floats(v)
        elif isinstance(x, list):
            for v in x:
                yield from floats(v)

    vals = list(floats(data))
    assert vals and all(round(v, 6) == v for v in vals)
