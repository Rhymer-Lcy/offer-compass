"""Reading YAML inputs with error messages that point at the offending field."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel, ValidationError

from .models import Offer, Profile

M = TypeVar("M", bound=BaseModel)


class InputError(ValueError):
    pass


def _format(err: ValidationError, path: Path) -> str:
    lines = [f"{path}: {err.error_count()} problem(s)"]
    for e in err.errors():
        loc = ".".join(str(x) for x in e["loc"]) or "(top level)"
        lines.append(f"  - {loc}: {e['msg']}")
    return "\n".join(lines)


def load_model(path: Path, model: type[M]) -> M:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise InputError(f"{path}: not valid YAML ({e})") from None
    except OSError as e:
        raise InputError(f"{path}: cannot read ({e.strerror})") from None
    if not isinstance(data, dict):
        raise InputError(f"{path}: expected a mapping at the top level")
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise InputError(_format(e, path)) from None


def load_profile(path: Path) -> Profile:
    return load_model(path, Profile)


def offer_paths(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            out.extend(sorted(x for x in p.iterdir() if x.suffix in (".yaml", ".yml")))
        else:
            out.append(p)
    if not out:
        raise InputError("no offer files found")
    return out


def load_offers(paths: list[Path]) -> list[Offer]:
    errors, offers = [], []
    for p in offer_paths(paths):
        try:
            offers.append(load_model(p, Offer))
        except InputError as e:
            errors.append(str(e))
    if errors:
        raise InputError("\n".join(errors))
    return offers


def digest(paths: list[Path]) -> dict[str, str]:
    """Short content hashes of the inputs, recorded in reports for reproducibility."""
    return {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12] for p in paths}
