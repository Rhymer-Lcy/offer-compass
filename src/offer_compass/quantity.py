"""Uncertain quantities with provenance.

Every number a user types about an offer is either a fact from a document, something a
recruiter said, the user's own estimate, or a placeholder. `Q` keeps that distinction next to
the value and carries an explicit range (low, base, high) instead of a single point.

Accepted YAML shorthands:

    25000                          -> exact value, source "unspecified"
    [22000, 28000]                 -> low/high, base is the midpoint
    [22000, 25000, 28000]          -> low/base/high
    {value: 25000, source: verified}
    {base: 3, low: 1, high: 4, source: stated, note: "HR said 1-4 months"}
"""

from __future__ import annotations

import random
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class Source(str, Enum):
    VERIFIED = "verified"  # written in a contract, offer letter or official document
    STATED = "stated"  # said by the employer but not in writing
    ESTIMATE = "estimate"  # the user's own estimate from evidence
    ASSUMPTION = "assumption"  # a placeholder with no evidence behind it
    UNKNOWN = "unknown"  # missing; filled in by policy
    UNSPECIFIED = "unspecified"  # a bare number with no tag


class Q(BaseModel):
    """A quantity with a range and a provenance tag."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    low: float
    base: float
    high: float
    source: Source = Source.UNSPECIFIED
    note: str = ""

    @model_validator(mode="before")
    @classmethod
    def _coerce(cls, data: Any) -> Any:
        if isinstance(data, Q):
            return data
        if isinstance(data, bool):
            raise ValueError("a boolean is not a quantity")
        if isinstance(data, (int, float)):
            v = float(data)
            return {"low": v, "base": v, "high": v}
        if isinstance(data, (list, tuple)):
            if len(data) == 2:
                lo, hi = float(data[0]), float(data[1])
                return {"low": lo, "base": (lo + hi) / 2.0, "high": hi}
            if len(data) == 3:
                return {"low": data[0], "base": data[1], "high": data[2]}
            raise ValueError("a list quantity needs 2 items [low, high] or 3 [low, base, high]")
        if isinstance(data, dict):
            d = dict(data)
            if "value" in d:
                if "base" in d:
                    raise ValueError("give either 'value' or 'base', not both")
                d["base"] = d.pop("value")
            if "base" not in d:
                if "low" in d and "high" in d:
                    d["base"] = (float(d["low"]) + float(d["high"])) / 2.0
                else:
                    raise ValueError("a quantity needs 'value'/'base' or both 'low' and 'high'")
            d.setdefault("low", d["base"])
            d.setdefault("high", d["base"])
            return d
        raise ValueError(f"cannot read a quantity from {data!r}")

    @model_validator(mode="after")
    def _ordered(self) -> Q:
        if not (self.low <= self.base <= self.high):
            raise ValueError(
                f"quantity must satisfy low <= base <= high, got {self.low}, {self.base}, {self.high}"
            )
        return self

    @property
    def is_exact(self) -> bool:
        return self.low == self.high

    def scaled(self, k: float) -> Q:
        lo, hi = sorted((self.low * k, self.high * k))
        return Q(low=lo, base=self.base * k, high=hi, source=self.source, note=self.note)

    @classmethod
    def exact(cls, v: float, source: Source = Source.UNSPECIFIED) -> Q:
        return cls(low=v, base=v, high=v, source=source)


SCENARIOS = ("pessimistic", "base", "optimistic")


class Picker:
    """Chooses one number out of a Q for a given scenario.

    `benefit=True` means more is better for the person evaluating the offer (income);
    `benefit=False` means more is worse (hours, rent). A pessimistic scenario takes the bad
    end of every range at once, which is the widest band the stated ranges allow.
    """

    def __init__(self, scenario: str = "base", rng: random.Random | None = None,
                 shared: dict[int, tuple[Q, float]] | None = None,
                 pinned: dict[int, float] | None = None):
        """With `rng`, each quantity is drawn at most once per picker: the same `Q` object
        (an exchange rate or a personal valuation factor in the profile) gets the same value
        wherever it is used, so one picker reused for every offer makes one coherent sample of
        the shared uncertainties, while each offer's own inputs stay independent."""
        if rng is None and scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario!r}")
        self.scenario = scenario if rng is None else "sample"
        self.rng = rng
        # The cache keeps a reference to every quantity it has sampled: while the picker lives,
        # no other object can be given the same id(), so a temporary quantity (an unrated
        # sub-criterion is created afresh each time) never inherits another's draw.
        self.shared: dict[int, tuple[Q, float]] = {} if shared is None else shared
        # `pinned` fixes chosen quantities (by object) to a value inside their range, e.g. a
        # bonus just above a tax threshold when searching a scenario for its true extreme.
        self.pinned: dict[int, float] = pinned or {}

    def __call__(self, q: Q | None, benefit: bool = True, default: float = 0.0) -> float:
        if q is None:
            return default
        if id(q) in self.pinned:
            return self.pinned[id(q)]
        if self.rng is not None:
            if q.low == q.high:
                return q.base
            key = id(q)
            hit = self.shared.get(key)
            if hit is None or hit[0] is not q:
                hit = (q, self.rng.triangular(q.low, q.high, q.base))
                self.shared[key] = hit
            return hit[1]
        if self.scenario == "base":
            return q.base
        good = self.scenario == "optimistic"
        if good == benefit:
            return q.high
        return q.low
