"""Time-versioned jurisdiction rules (tax brackets, social insurance, labour law parameters).

Rule packs are YAML files shipped under `offer_compass/data/rules/<jurisdiction>/`. Users can add
or override cities with `--rules DIR` (same layout, files merged by city key). Every version
records `effective_from`, `effective_to` (null = open-ended) and its sources, and the engine
prints which version it used for every projection year.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Bracket(_Strict):
    upto: float | None
    rate: float = Field(ge=0, lt=1)
    quick_deduction: float = Field(ge=0)


class Policy(_Strict):
    effective_to: dt.date | None = None
    monthly_brackets: list[Bracket] | None = None
    rate: float | None = None
    sources: list[str] = Field(default_factory=list)
    note: str = ""

    def active(self, year: int) -> bool:
        return self.effective_to is None or dt.date(year, 1, 1) <= self.effective_to


class IITVersion(_Strict):
    effective_from: dt.date
    effective_to: dt.date | None = None
    basic_deduction_annual: float
    annual_brackets: list[Bracket]
    housing_fund_rate_deductible_cap: float
    annuity_employee_deductible_cap: float
    policies: dict[str, Policy]
    sources: list[str]
    note: str = ""

    @model_validator(mode="after")
    def _brackets(self) -> IITVersion:
        _check_brackets(self.annual_brackets, "annual_brackets")
        for name, p in self.policies.items():
            if p.monthly_brackets:
                _check_brackets(p.monthly_brackets, f"policies.{name}.monthly_brackets")
        return self


def _check_brackets(bs: list[Bracket], where: str) -> None:
    if not bs or bs[-1].upto is not None:
        raise ValueError(f"{where}: the last bracket must have upto: null")
    prev = 0.0
    for b in bs[:-1]:
        if b.upto is None or b.upto <= prev:
            raise ValueError(f"{where}: bracket bounds must increase")
        prev = b.upto


class Rates(_Strict):
    pension: float = Field(ge=0, lt=1)
    medical: float = Field(ge=0, lt=1)
    unemployment: float = Field(ge=0, lt=1)
    injury: float = Field(0.0, ge=0, lt=1)


class CityVersion(_Strict):
    effective_from: dt.date
    effective_to: dt.date | None = None
    si_base_min: float = Field(gt=0)
    si_base_max: float = Field(gt=0)
    medical_base_min: float | None = None
    medical_base_max: float | None = None
    employee_rates: Rates
    employee_fixed_monthly: float = 0.0
    employer_rates: Rates
    hf_base_min: float = Field(gt=0)
    hf_base_max: float = Field(gt=0)
    hf_rate_min: float = Field(ge=0, le=0.12)
    hf_rate_max: float = Field(ge=0, le=0.12)
    hf_rate_default: float = Field(ge=0, le=0.12)
    status: str = "verified"
    sources: list[str]
    note: str = ""

    @model_validator(mode="after")
    def _ranges(self) -> CityVersion:
        if self.si_base_min > self.si_base_max or self.hf_base_min > self.hf_base_max:
            raise ValueError("base minimum exceeds maximum")
        if not (self.hf_rate_min <= self.hf_rate_default <= self.hf_rate_max):
            raise ValueError("hf_rate_default outside [hf_rate_min, hf_rate_max]")
        return self


class Labour(_Strict):
    annual_workdays: float
    probation_pay_floor: float
    probation_max_months: dict[str, float]
    noncompete_max_months: float
    noncompete_default_compensation_ratio: float
    severance_cap_multiple: float
    severance_years_cap: float
    sources: list[str]
    note: str = ""


FALLBACK = "_national_fallback"


@dataclass
class RuleBook:
    iit: list[IITVersion] = field(default_factory=list)
    labour: Labour | None = None
    cities: dict[str, list[CityVersion]] = field(default_factory=dict)
    origins: dict[str, str] = field(default_factory=dict)

    def iit_for(self, year: int) -> tuple[IITVersion, str | None]:
        return _pick(self.iit, year, "individual income tax")

    def city_for(self, city: str, year: int) -> tuple[CityVersion, str | None]:
        """Rules for `city`; a city without its own pack falls back to national standard
        rates (with a note) rather than being dropped from the evaluation."""
        if city not in self.cities:
            if FALLBACK in self.cities:
                v, _ = _pick(self.cities[FALLBACK], year, "social insurance (fallback)")
                return v, (f"{city}: no social insurance rule pack; contributions estimated with "
                           "national standard rates - to verify (payslip, city_overrides or a "
                           "rules file)")
            known = ", ".join(sorted(self.cities)) or "none"
            raise KeyError(
                f"no social insurance rules for city '{city}' (known: {known}); add a rules "
                "file with --rules or set social_insurance.city_overrides"
            )
        return _pick(self.cities[city], year, f"social insurance ({city})")


def _pick(versions: list[Any], year: int, what: str) -> tuple[Any, str | None]:
    """Version in force on 1 July of `year`; else the latest that started before it.

    The second element is None when a version is in force, otherwise a note template in which
    `{years}` stands for the affected years (callers merge notes across years)."""
    if not versions:
        raise KeyError(f"no rules loaded for {what}")
    probe = dt.date(year, 7, 1)
    for v in versions:
        if v.effective_from <= probe and (v.effective_to is None or probe <= v.effective_to):
            return v, None
    earlier = [v for v in versions if v.effective_from <= probe]
    if not earlier:
        first = min(versions, key=lambda v: v.effective_from)
        return first, (
            f"{what}: no version in force in {{years}}; used the earliest version "
            f"(from {first.effective_from})"
        )
    latest = max(earlier, key=lambda v: v.effective_from)
    return latest, (
        f"{what}: no published version is in force on 1 July of {{years}}; reused the version "
        f"effective "
        f"{latest.effective_from} to {latest.effective_to}"
    )


def year_span(years: list[int]) -> str:
    """[2027, 2028, 2029] -> '2027-2029'; [2027, 2029] -> '2027, 2029'."""
    ys = sorted(set(years))
    if len(ys) > 1 and ys[-1] - ys[0] == len(ys) - 1:
        return f"{ys[0]}-{ys[-1]}"
    return ", ".join(str(y) for y in ys)


def _read_yaml(path: Path | Any) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping at the top level")
    return data


def _merge(book: RuleBook, data: dict[str, Any], origin: str) -> None:
    kind = data.get("kind")
    if kind == "iit":
        book.iit = [IITVersion.model_validate(v) for v in data["versions"]]
        book.origins["iit"] = origin
    elif kind == "labour":
        book.labour = Labour.model_validate(data["rules"])
        book.origins["labour"] = origin
    elif kind == "cities":
        for city, versions in data["cities"].items():
            book.cities[city] = sorted(
                (CityVersion.model_validate(v) for v in versions), key=lambda v: v.effective_from
            )
            book.origins[f"city:{city}"] = origin
    else:
        raise ValueError(f"{origin}: unknown rules kind {kind!r}")


def load_rules(jurisdiction: str = "cn", extra_dirs: list[Path] | None = None) -> RuleBook:
    book = RuleBook()
    root = resources.files("offer_compass") / "data" / "rules" / jurisdiction
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.name.endswith(".yaml"):
            _merge(book, _read_yaml(entry), f"builtin:{jurisdiction}/{entry.name}")
    for d in extra_dirs or []:
        for p in sorted(Path(d).glob("*.yaml")):
            data = _read_yaml(p)
            if data.get("jurisdiction", jurisdiction) == jurisdiction:
                _merge(book, data, f"user:{p.name}")
    return book
