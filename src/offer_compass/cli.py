"""Command-line interface.

    offer-compass init                 create a private workspace (git-ignored) from templates
    offer-compass questionnaire        print the preference questionnaire (--lang zh|en)
    offer-compass validate FILE...     check profile/offer files against the schema
    offer-compass profile              show weights, risk coefficient and implied trade-offs
    offer-compass evaluate             score offers and write Markdown + JSON reports
    offer-compass rules                list the rule versions and their sources

Paths default to the workspace in $OFFER_COMPASS_HOME (default: ./private).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from importlib import resources
from pathlib import Path

import yaml

from . import __version__
from .evaluate import Anchor, evaluate
from .loader import InputError, digest, load_model, load_offers, load_profile, offer_paths
from .models import Offer, Profile
from .report import to_json, to_markdown
from .robustness import implied_tradeoffs, swing_values
from .rules import load_rules

PRIVATE_GITIGNORE = "# Everything in this workspace is private.\n*\n"


def home() -> Path:
    return Path(os.environ.get("OFFER_COMPASS_HOME", "private"))


def _data(name: str) -> str:
    return (resources.files("offer_compass") / "data" / name).read_text("utf-8")


def cmd_init(a: argparse.Namespace) -> int:
    root = Path(a.dir) if a.dir else home()
    (root / "offers").mkdir(parents=True, exist_ok=True)
    (root / "reports").mkdir(exist_ok=True)
    files = {
        root / ".gitignore": PRIVATE_GITIGNORE,
        root / "profile.yaml": _data("profile.template.yaml"),
        root / "offers" / "offer-a.yaml": _data("offer.template.yaml"),
    }
    for path, text in files.items():
        if path.exists():
            print(f"kept existing {path}")
            continue
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path}")
    print(f"\nWorkspace ready at {root}. Fill in profile.yaml (see `offer-compass questionnaire`) "
          "and one YAML file per offer under offers/, then run `offer-compass evaluate`.")
    return 0


def cmd_questionnaire(a: argparse.Namespace) -> int:
    print(_data(f"questionnaire.{a.lang}.md"))
    return 0


FX_MAX_AGE_DAYS = 90


def fx_warnings(profile: Profile, today: date) -> list[str]:
    """Exchange rates without a date or source, or older than FX_MAX_AGE_DAYS."""
    out = []
    for cur, fx in sorted(profile.fx.items()):
        if cur == profile.base_currency:
            continue
        if fx.as_of is None:
            out.append(f"exchange rate {cur} has no as_of date")
        elif (today - fx.as_of).days > FX_MAX_AGE_DAYS:
            out.append(f"exchange rate {cur} is dated {fx.as_of.isoformat()}, more than "
                       f"{FX_MAX_AGE_DAYS} days ago; update it before relying on the result")
        if not fx.source:
            out.append(f"exchange rate {cur} has no source")
    return out


def cmd_validate(a: argparse.Namespace) -> int:
    bad = 0
    for p in a.files:
        p = Path(p)
        try:
            raw = yaml.safe_load(p.read_text(encoding="utf-8"))
            model = Profile if isinstance(raw, dict) and "criteria" in raw else Offer
            m = load_model(p, model)
            print(f"ok   {p} ({model.__name__.lower()})")
            if isinstance(m, Profile):
                for warning in fx_warnings(m, date.today()):
                    print(f"warn {p}: {warning}")
        except (InputError, OSError, yaml.YAMLError) as e:
            bad += 1
            print(f"FAIL {e}", file=sys.stderr)
    return 1 if bad else 0


def cmd_profile(a: argparse.Namespace) -> int:
    profile = load_profile(Path(a.profile) if a.profile else home() / "profile.yaml")
    weights = profile.weights()
    pessimism = profile.risk_attitude.coefficient()
    anchors = {k: Anchor(c.worst, c.best, False, c.shape) for k, c in profile.criteria.items()
               if c.metric is not None and c.worst is not None and c.best is not None}
    print(f"Profile '{profile.name}'{' (synthetic)' if profile.synthetic else ''}")
    print(f"Pessimism coefficient: {pessimism:.2f} (0 = base case, 1 = pessimistic end)")
    print("Weights (swing points normalised):")
    for k, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        c = profile.criteria[k]
        detail = f"metric {c.metric}" if c.metric else "sub: " + ", ".join(
            f"{s} {v / sum(c.sub.values()):.0%}" for s, v in c.sub.items())
        print(f"  {k:<14} {w:6.1%}   {detail}")
    to = implied_tradeoffs(profile, weights, anchors)
    if to.get("per_weekly_hour_per_year"):
        print(f"Implied: one fewer weekly hour is worth ~{to['per_weekly_hour_per_year']:,.0f} "
              "per year.")
        if "ratio" in to:
            flag = "consistent" if to["consistent"] else "INCONSISTENT - revisit swings"
            print(f"Stated: {to['stated_per_year']:,.0f} per year; implied/stated "
                  f"{to['ratio']:.2f} ({flag}). Anchor spans that match it: financial "
                  f"{to['calibrated_financial_span']:,.0f}, or workload "
                  f"{to['calibrated_workload_span']:,.1f}.")
    sv = swing_values(profile, weights, anchors)
    if sv:
        print("Money equivalent per year of each criterion's full swing (worst to best):")
        for k, v in sorted(sv.items(), key=lambda kv: -kv[1]):
            print(f"  {k:<14} {v:12,.0f}")
    else:
        print("Implied trade-offs need worst/best anchors on both financial and workload; "
              "otherwise they are reported per evaluation.")
    return 0


def cmd_evaluate(a: argparse.Namespace) -> int:
    profile_path = Path(a.profile) if a.profile else home() / "profile.yaml"
    offer_args = [Path(x) for x in a.offers] if a.offers else [home() / "offers"]
    out = Path(a.out) if a.out else home() / "reports"
    profile = load_profile(profile_path)
    if a.samples is not None:
        profile.robustness.samples = a.samples
    offers = load_offers(offer_args)
    rules = load_rules("cn", [Path(d) for d in a.rules or []])
    result = evaluate(profile, offers, rules, robustness=not a.no_robustness)
    meta = {"inputs": digest([profile_path, *offer_paths(offer_args)])}
    out.mkdir(parents=True, exist_ok=True)
    md = to_markdown(result, meta)
    (out / "report.md").write_text(md, encoding="utf-8", newline="\n")
    (out / "report.json").write_text(
        json.dumps(to_json(result, meta), indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8", newline="\n")
    for r in result.results:
        tag = "excluded" if r.excluded else f"#{r.rank}"
        print(f"{tag:>9}  {r.point:5.1f}  [{r.lo:5.1f} - {r.hi:5.1f}]  {r.offer_id}  {r.name}")
    print(f"\nReport: {out / 'report.md'}")
    return 0


def cmd_rules(a: argparse.Namespace) -> int:
    book = load_rules("cn", [Path(d) for d in a.rules or []])
    for v in book.iit:
        print(f"iit          {v.effective_from}..{v.effective_to or 'open'}  "
              f"sources {len(v.sources)}  [{book.origins['iit']}]")
        for name, pol in v.policies.items():
            print(f"  policy {name:<26} until {pol.effective_to or 'open'}")
    for city, versions in sorted(book.cities.items()):
        for v in versions:
            print(f"{city:<12} {v.effective_from}..{v.effective_to or 'open'}  {v.status:<10} "
                  f"SI base {v.si_base_min:,.0f}-{v.si_base_max:,.0f}  "
                  f"HF base {v.hf_base_min:,.0f}-{v.hf_base_max:,.0f}  "
                  f"[{book.origins['city:' + city]}]")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="offer-compass", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"offer-compass {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create a private workspace")
    p.add_argument("--dir")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("questionnaire", help="print the preference questionnaire")
    p.add_argument("--lang", choices=["zh", "en"], default="zh")
    p.set_defaults(fn=cmd_questionnaire)

    p = sub.add_parser("validate", help="validate profile/offer YAML files")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("profile", help="show derived weights and trade-offs")
    p.add_argument("--profile")
    p.set_defaults(fn=cmd_profile)

    p = sub.add_parser("evaluate", help="evaluate offers and write reports")
    p.add_argument("--profile")
    p.add_argument("--offers", nargs="+", help="offer files or directories")
    p.add_argument("--rules", action="append", help="extra rules directory (repeatable)")
    p.add_argument("--out", help="report directory")
    p.add_argument("--samples", type=int, help="override Monte Carlo samples")
    p.add_argument("--no-robustness", action="store_true")
    p.set_defaults(fn=cmd_evaluate)

    p = sub.add_parser("rules", help="list rule versions")
    p.add_argument("--rules", action="append")
    p.set_defaults(fn=cmd_rules)
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (InputError, KeyError, ValueError) as e:
        msg = e.args[0] if isinstance(e, KeyError) and e.args else str(e)
        print(f"error: {msg}", file=sys.stderr)
        return 2
