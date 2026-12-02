"""Markdown and JSON reports. Deterministic: same inputs, same bytes (no timestamps)."""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from importlib import resources
from typing import Any

import yaml
from pydantic import BaseModel

from . import __version__
from .evaluate import Evaluation
from .quantity import Q

MODEL_ASSUMPTIONS = [
    "China income tax is the annual reconciliation result per calendar year, attributed to job "
    "years (a mid-year start splits a job year; tax.other_income shares the year's deductions); "
    "monthly withholding is not modelled. Bonuses are paid in the last month of a job year.",
    "Social insurance and housing fund bases follow the contractual monthly wage; real employers "
    "may use the previous year's average wage or a lower declared base (set social_insurance.base).",
    "Employer pension and medical contributions go to pooled funds and are not counted as your "
    "assets; only personal-account parts are, at your valuation factors.",
    "Equity: vested value per year x (1 - tax rate) x realization factor; no refresh grants, no "
    "price growth beyond the stated range.",
    "Stress test: the job ends after the stated tenure, the variable bonus of the final year is "
    "forfeited, sign-on inside the clawback window is repaid, statutory severance is paid (wage "
    "cap approximated by the city's contribution ceiling), then a job-search gap with living costs.",
    "Pessimistic/optimistic scenarios move every input to the same end of its range at once (the "
    "widest band the stated ranges allow); the Monte Carlo samples inputs independently.",
]


@lru_cache(maxsize=1)
def catalog() -> dict:
    text = (resources.files("offer_compass") / "data" / "criteria.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def label(group: str, sub: str | None = None) -> str:
    cat = catalog().get(group, {})
    if sub is None:
        return cat.get("label", {}).get("en", group)
    return cat.get("sub", {}).get(sub, {}).get("label", {}).get("en", sub)


STATUS_TEXT = {"uncertain": "to verify (range)", "unknown": "to verify (missing)",
               "review": "review (violated, not excluding)"}


def money(x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{x:,.0f}"


def band(lo: float, hi: float, fmt=money) -> str:
    return fmt(lo) if abs(hi - lo) < 1e-9 else f"{fmt(lo)} to {fmt(hi)}"


def score(x: float) -> str:
    return f"{x:.1f}"


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def input_sources(model: BaseModel, prefix: str = "") -> dict[str, str]:
    """Provenance tag of every quantity in an offer, by dotted path."""
    out: dict[str, str] = {}
    for name in type(model).model_fields:
        val = getattr(model, name)
        path = f"{prefix}{name}"
        if isinstance(val, Q):
            out[path] = val.source.value
        elif isinstance(val, BaseModel):
            out.update(input_sources(val, path + "."))
        elif isinstance(val, dict):
            for k, v in val.items():
                if isinstance(v, dict):
                    for k2, v2 in v.items():
                        out[f"{path}.{k}.{k2}"] = v2.source.value if isinstance(v2, Q) else "unknown"
    return out


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return lines


def to_markdown(ev: Evaluation, meta: dict[str, Any]) -> str:
    p = ev.profile
    ids = [r.offer_id for r in ev.results]
    L: list[str] = []
    L.append("# Offer evaluation report")
    L.append("")
    if p.synthetic:
        L.append("> Synthetic example profile - not a real person's preferences.")
        L.append("")
    domains = ", ".join(f"{k} {v:.2f}" for k, v in sorted(p.risk_attitude.by_domain.items()))
    L.append(f"offer-compass {__version__}. Profile `{p.name}`: start {p.start_year}-{p.start_month:02d}, "
             f"horizon {p.horizon_years} years, discount rate {p.discount_rate:.1%}, pessimism "
             f"coefficient {ev.pessimism:.2f}" + (f" (by risk domain: {domains})" if domains else "")
             + f", currency {p.base_currency}.")
    L.append("")
    if meta.get("inputs"):
        L.append("Inputs: " + ", ".join(f"`{k}` {v}" for k, v in sorted(meta["inputs"].items()))
                 + " (SHA-256 prefixes).")
        L.append("")

    # 1. ranking
    mc = ev.robustness.get("monte_carlo", {}).get("modes", {})
    L.append("## 1. Ranking")
    L.append("")
    L.append("The score is 0-100 (100 = best on every criterion at the anchors). The band runs "
             "from the pessimistic to the optimistic scenario; the point score sits inside it "
             "according to the pessimism coefficient.")
    L.append("")
    rows = []
    for r in ev.results:
        status = "excluded" if r.excluded else (
            "review" if any(c.status == "review" for c in r.constraints) else
            "to verify" if any(c.status in ("uncertain", "unknown") for c in r.constraints)
            else "ok")
        first = " / ".join(pct(mc[m].get(r.offer_id, 0.0)) for m in ("inputs", "weights", "both")
                           ) if mc and not r.excluded else "-"
        rows.append([str(r.rank) if r.rank else "-", f"{r.name} (`{r.offer_id}`)", score(r.point),
                     band(r.lo, r.hi, score), first, status])
    L += _table(["Rank", "Offer", "Score", "Band", "First in samples (inputs / weights / both)",
                 "Constraints"], rows)
    L.append("")
    L.append("Constraints: ok = every applicable hard constraint holds even in the pessimistic "
             "case; to verify = at least one depends on missing or uncertain information (see "
             "section 2); review = a provisional limit (on_fail: review) is violated and needs "
             "your decision; excluded = at least one is violated even in the optimistic case.")
    L.append("")
    L.append("Decision readiness: an offer is decision-ready only when no material information "
             "is missing and no material input is still a placeholder; otherwise its result is a "
             "preliminary comparison. Advisories do not block on their own.")
    L.append("")
    L += _table(["Offer", "Readiness", "Missing or unresolved", "Provisional inputs", "Advisories"],
                [[f"`{r.offer_id}`", "decision-ready" if r.ready else "preliminary",
                  "; ".join(r.gaps) or "-", "; ".join(r.provisional) or "-",
                  "; ".join(r.advisories) or "-"] for r in ev.results])
    L.append("")

    # 2. constraints
    if p.constraints:
        L.append("## 2. Hard constraints")
        L.append("")
        L.append("pass = holds even in the pessimistic case; fail = violated even in the "
                 "optimistic case; to verify (range) = depends on where the truth falls in the "
                 "stated range; to verify (missing) = the information is not available yet; "
                 "n/a = the constraint does not apply to this offer; review = a provisional "
                 "limit is violated, flagged for your decision rather than excluding the offer. "
                 "Insufficient information is never treated as a pass or a fail.")
        L.append("")
        header = ["Constraint"] + [f"`{i}`" for i in ids]
        rows = []
        for j in range(len(p.constraints)):
            first = ev.results[0].constraints[j]
            row = [first.label]
            for r in ev.results:
                cr = r.constraints[j]
                row.append(f"{STATUS_TEXT.get(cr.status, cr.status)} ({cr.detail})")
            rows.append(row)
        L += _table(header, rows)
        L.append("")

    # 3. money
    L.append(f"## 3. Money (base scenario, {p.base_currency})")
    L.append("")
    year_rows = [
        ("Gross cash", "gross_cash"), ("Income tax", "income_tax"),
        ("Employee social insurance + housing fund + annuity", "employee_contributions"),
        ("Disposable cash", "disposable_cash"), ("Restricted assets, nominal", "restricted_nominal"),
        ("Restricted assets, valued", "restricted_valued"), ("In-kind benefits, valued",
                                                             "in_kind_valued"),
        ("Equity vesting, paper value", "equity_vest_value"), ("Equity, valued", "equity_valued"),
        ("Living costs", "living_costs"), ("One-off costs (relocation)", "one_off_costs"),
        ("Cash savings", "cash_savings"), ("Net economic value", "net_value"),
        ("Employer's total cost", "employer_cost"),
    ]
    L.append("### Year 1")
    L.append("")
    rows = []
    for title, f in year_rows:
        rows.append([title] + [money(ev.offers[i].numbers[f"year1.{f}"][1]) for i in ids])
    methods = [ev.offers[i].projections["base"].years[0].bonus_method for i in ids]
    rows.append(["Annual bonus taxed"] + methods)
    rows.append(["Floor: disposable cash without non-guaranteed bonuses"]
                + [money(ev.offers[i].numbers["floor.year1.disposable_cash"][1]) for i in ids])
    basis = []
    for i in ids:
        share = ev.offers[i].numbers["evidence.floor_written_share"][1]
        basis.append("contractual (in writing)" if share >= 0.999 else
                     f"provisional: {pct(1 - share)} not in writing")
    rows.append(["Floor basis"] + basis)
    L += _table(["Item"] + [f"`{i}`" for i in ids], rows)
    L.append("")
    L.append(f"### Whole horizon ({p.horizon_years} years)")
    L.append("")
    hz = [
        ("Present value of net economic value", "pv.net_value", money),
        ("Present value of cash savings", "pv.cash_savings", money),
        ("Total disposable cash (undiscounted)", "total.disposable_cash", money),
        ("Floor: present value of net economic value", "floor.pv.net_value", money),
        ("Equity share of net value", "equity.share_of_net_value", pct),
        (f"Stress: net value if the job ends at month {p.stress.tenure_months} "
         f"+ {p.stress.gap_months} months gap", "stress.net_value", money),
        ("Weekly time incl. commute (h)", "workload.weekly_time", lambda x: f"{x:.1f}"),
        ("Year-1 disposable cash per hour of job time", "workload.effective_hourly",
         lambda x: f"{x:,.1f}"),
    ]
    rows = []
    for title, key, fmt in hz:
        row = [title]
        for i in ids:
            pess, base, opt = ev.offers[i].numbers[key]
            lo, hi = min(pess, opt), max(pess, opt)
            row.append(f"{fmt(base)} ({band(lo, hi, fmt)})" if hi - lo > 1e-9 else fmt(base))
        rows.append(row)
    L += _table(["Metric: base (pessimistic to optimistic)"] + [f"`{i}`" for i in ids], rows)
    L.append("")

    # 4. scores
    L.append("## 4. Criterion scores and contributions")
    L.append("")
    L.append("Each cell: value 0-100 at the point estimate, band, and contribution to the total "
             "(weight x value). Each criterion's point estimate uses the pessimism coefficient "
             "of its risk domain.")
    L.append("")
    rows = []
    for key, w in ev.weights.items():
        dom = p.criteria[key].risk_domain or "general"
        lam = ev.lambdas.get(key, ev.pessimism)
        row = [f"{p.criteria[key].label or label(key)} (`{key}`)", pct(w), f"{dom} {lam:.2f}"]
        for i in ids:
            r = next(x for x in ev.results if x.offer_id == i)
            c = r.criteria[key]
            row.append(f"{score(c.point)} [{band(c.lo, c.hi, score)}] -> {score(w * c.point)}")
        rows.append(row)
    L += _table(["Criterion", "Weight", "Risk domain"] + [f"`{i}`" for i in ids], rows)
    L.append("")
    for key, a in ev.anchors.items():
        kind = "local scale from these offers" if a.local else "anchors from the profile"
        L.append(f"- `{key}` value function: 0 at {money(a.worst)}, 100 at {money(a.best)} "
                 f"({kind}; shape {a.shape:g}), metric `{p.criteria[key].metric}`.")
    L.append("")
    sub_rows = []
    for key, c in p.criteria.items():
        if c.metric is not None:
            continue
        for sub in c.sub:
            row = [f"{label(key)} / {label(key, sub)}"]
            for i in ids:
                d = ev.offers[i]
                r = d.numbers[f"rating.{key}.{sub}"]
                src = d.rating_sources[f"{key}.{sub}"]
                row.append(f"{band(min(r), max(r), lambda x: f'{x:g}')} ({src.value})")
            sub_rows.append(row)
    if sub_rows:
        L.append("Ratings (1-5) and their provenance:")
        L.append("")
        L += _table(["Sub-criterion"] + [f"`{i}`" for i in ids], sub_rows)
        L.append("")

    # 5. robustness
    rb = ev.robustness
    L.append("## 5. Robustness")
    L.append("")
    if mc:
        L.append(f"Monte Carlo: {rb['monte_carlo']['samples']} samples per mode, seed "
                 f"{rb['monte_carlo']['seed']}. Shares are stability under the stated ranges and "
                 "weight perturbation, not probabilities that an offer is truly best. Samples are "
                 "ranked on sampled values without the pessimism adjustment, so an offer with more "
                 "upside can win more samples than the leader by point score; a split like that "
                 "means the choice turns on your risk attitude. The three shares in section 1 "
                 "rank the full weighted score (unrated sub-criteria are sampled across 1-5 too).")
        L.append("")
        fo = rb["monte_carlo"].get("financial_only")
        if fo:
            L.append("First on the financial criterion alone, inputs sampled: "
                     + ", ".join(f"`{i}` {pct(v)}" for i, v in fo.items()) + ".")
            L.append("")
        for row in rb["monte_carlo"].get("variants", {}).values():
            L.append(f"Package variant `{row['variant']}` against `{row['original']}` (same "
                     "employer; identical inputs and unrated sub-criteria share each draw): "
                     f"ahead in {pct(row['inputs'])} of input samples, {pct(row['both'])} with "
                     f"weights perturbed too, {pct(row['financial_only'])} on the financial "
                     "criterion alone.")
            L.append("")
    wb = rb.get("weight_breakeven")
    leader = next((r for r in ev.results if r.rank == 1), None)
    if wb and leader:
        L.append(f"Weight break-even for the leader `{leader.offer_id}` (other weights rescaled "
                 "proportionally):")
        L.append("")
        for row in wb:
            if row["flip_weight"] is None:
                L.append(f"- `{row['criterion']}` (weight {pct(row['weight'])}): no weight in "
                         "0-100% changes the leader.")
            else:
                direction = "rises above" if row["flip_weight"] > row["weight"] else "falls below"
                L.append(f"- `{row['criterion']}` (weight {pct(row['weight'])}): `"
                         f"{row['challenger']}` leads if this weight {direction} "
                         f"{pct(row['flip_weight'])}.")
        L.append("")
    cb = rb.get("cash_breakeven")
    if cb and leader:
        L.append("Cash break-even (extra disposable cash per year, every year of the horizon, "
                 "that would tie the leader):")
        L.append("")
        for row in cb:
            x = row["extra_annual_cash"]
            text = ("cannot be closed by cash alone (other criteria dominate or the financial "
                    "value is capped)") if x is None else f"{money(x)} per year"
            L.append(f"- `{row['offer']}`: {text}")
        L.append("")
    hz_rb = rb.get("horizons")
    if hz_rb:
        hs = list(hz_rb["by_horizon"])
        L.append(f"Horizon sensitivity (base {hz_rb['base']} years; local scales re-derived for "
                 "each horizon, so compare ranks rather than scores across columns):")
        L.append("")
        rows = []
        for i in ids:
            row = [f"`{i}`"]
            for h in hs:
                cell = hz_rb["by_horizon"][h].get(i, {})
                rank = cell.get("rank")
                row.append(f"#{rank} ({score(cell['score'])})" if rank else
                           f"excluded ({score(cell['score'])})")
            rows.append(row)
        L += _table(["Offer"] + [f"{h} y" for h in hs], rows)
        L.append("")
        L.append("The leader is the same at every horizon." if hz_rb["stable"] else
                 "The leader changes with the horizon: the decision depends on how long you "
                 "expect to stay.")
        L.append("")
    fr = rb.get("frontier")
    if fr:
        lead, run = fr["leader"], fr["runner_up"]
        L.append(f"Decision frontier: `{lead}` leads `{run}`, the best offer from another "
                 f"employer, by {score(fr['gap'])} points. It would tie if:")
        L.append("")
        reach = fr.get("rating_reach", {})
        for key, shift in sorted(fr["rating_shift"].items(), key=lambda kv: kv[1]):
            name = p.criteria[key].label or label(key)
            r = reach.get(key)
            L.append(f"- {name}: `{run}` were rated {shift:.2f} points higher on average than "
                     f"`{lead}` on every sub-criterion"
                     + (f" (out of reach: the 1-5 scale allows at most {r:.2f} from the "
                        "current ratings)" if r is not None and shift > r else ""))
        L.append("- workload: " + (f"the job at `{lead}` took {fr['extra_hours']:.1f} more hours a "
                                   "normal week" if fr["extra_hours"] is not None else
                                   "not even 40 more hours a week at `" + lead + "` would do it"))
        nb = fr["gap_without_bonus"]
        L.append(f"- with no variable bonus at either, `{lead}` "
                 + (f"still leads by {score(nb)} points" if nb > 0 else
                    f"falls behind by {score(-nb)} points"))
        L.append("")
    mi = rb.get("missing_information")
    if mi:
        L.append("Missing information: each offer's unrated sub-criteria set to 1 (worst) and to "
                 "5 (best), everything else unchanged:")
        L.append("")
        L += _table(["Offer", "Unrated sub-criteria", "Score", "Unknowns at worst",
                     "Unknowns at best"],
                    [[f"`{i}`", str(v["unrated"]), score(v["score"]), score(v["worst"]),
                      score(v["best"])] for i, v in mi["by_offer"].items()])
        L.append("")
        L.append(f"`{mi['leader']}` stays first even with its unknowns at worst and those of "
                 "every other employer's offers at best." if mi["robust"] else
                 f"The lead of `{mi['leader']}` depends on missing information: with its unknowns "
                 "at worst and another employer's at best, it would not be first. Rate the "
                 "unknown sub-criteria before deciding.")
        L.append("")
    ws = rb.get("weight_sets")
    if ws:
        names = list(ws["by_set"])
        L.append("Alternative weight sets (swing points from `robustness.weight_sets`; "
                 "everything else unchanged):")
        L.append("")
        rows = []
        for i in ids:
            row = [f"`{i}`"]
            for n in names:
                cell = ws["by_set"][n].get(i, {})
                row.append(f"#{cell['rank']} ({score(cell['score'])})" if cell.get("rank") else
                           f"excluded ({score(cell['score'])})")
            rows.append(row)
        L += _table(["Offer"] + names, rows)
        L.append("")
        L.append("The leader is the same under every weight set." if ws["stable"] else
                 "The leader depends on the weight set: settle the weights before deciding.")
        L.append("")
    rr = rb.get("rank_reversal")
    if rr is not None:
        scales = ", ".join(rr["local"])
        if rr["flips"]:
            L.append(f"Rank reversal check (local scales: {scales}): removing one offer reorders "
                     "others: " + "; ".join(
                         f"without `{f['removed']}`, `{f['pair'][1]}` moves ahead of "
                         f"`{f['pair'][0]}`" for f in rr["flips"])
                     + ". Fixed anchors in the profile remove this dependence.")
        else:
            L.append(f"Rank reversal check (local scales: {scales}): removing any single offer "
                     "leaves the order of the others unchanged.")
        L.append("")
    to = rb.get("tradeoffs") or {}
    if to.get("per_weekly_hour_per_year"):
        L.append(f"Implied trade-off: under these weights and scales, one fewer hour per week is "
                 f"worth about {money(to['per_weekly_hour_per_year'])} per year"
                 + (" (linear approximation; a value function is curved)" if to["nonlinear"]
                    else "") + ".")
        if "stated_per_year" in to:
            verdict = ("consistent (within a factor of two)" if to["consistent"] else
                       "INCONSISTENT: revisit the swing weights or the stated trade-off")
            L.append(f"You stated {money(to['stated_per_year'])}; the implied value is "
                     f"{to['ratio']:.2f} times that, {verdict}.")
            if abs(to["ratio"] - 1.0) > 0.01:
                L.append(f"To match the stated value exactly, the financial anchors would span "
                         f"{money(to['calibrated_financial_span'])} (now "
                         f"{money(to['calibrated_financial_span'] * to['ratio'])}), or the "
                         f"workload anchors {to['calibrated_workload_span']:,.1f} burden hours "
                         f"(now {to['calibrated_workload_span'] / to['ratio']:,.1f}). Nothing is "
                         "changed automatically.")
        L.append("")
    sv = rb.get("swing_values") or {}
    if sv:
        L.append("Money equivalent of each criterion's full swing (worst to best anchor, or "
                 "rating 1 to 5 on every sub-criterion), per year, implied by the weights and "
                 "the financial scale" + (" (a local scale: it changes with the offers)"
                                          if ev.anchors["financial"].local else "") + ":")
        L.append("")
        L += _table(["Criterion", "Per year"],
                    [[p.criteria[k].label or label(k), money(v)]
                     for k, v in sorted(sv.items(), key=lambda kv: -kv[1])])
        L.append("")

    # 6. data quality
    L.append("## 6. Data quality")
    L.append("")
    L.append("How much of each offer rests on documents versus estimates and placeholders. "
             "Year-1 gross cash is split by the tag of the input each amount comes from "
             "(verified = in writing) and by certainty (guaranteed, target, discretionary, "
             "unknown): written is not the same as guaranteed. `evidence.year1_written_share` "
             "and `evidence.year1_guaranteed_share` can be used in a constraint. Weight shares "
             "count rating criteria only; the money inputs are listed by tag.")
    L.append("")
    rows = []
    for i in ids:
        d = ev.offers[i]
        share: Counter = Counter()
        for key, c in p.criteria.items():
            if c.metric is not None:
                continue
            tot = sum(c.sub.values())
            for sub, sw in c.sub.items():
                share[d.rating_sources[f"{key}.{sub}"].value] += ev.weights[key] * sw / tot
        tags = Counter(input_sources(d.offer.compensation, "compensation.").values())
        for part in ("benefits", "equity", "workload", "living_costs"):
            sub = getattr(d.offer, part)
            if sub is not None:
                tags.update(input_sources(sub, part + ".").values())
        rating_txt = ", ".join(f"{k} {pct(v)}" for k, v in sorted(share.items())) or "-"
        money_txt = ", ".join(f"{k} {v}" for k, v in sorted(tags.items())) or "-"
        texts = []
        for split in (d.projections["base"].evidence, d.projections["base"].certainty):
            tot = sum(split.values())
            texts.append(", ".join(f"{k} {pct(v / tot)}" for k, v in sorted(split.items()))
                         if tot > 0 else "-")
        rows.append([f"`{i}`", texts[0], texts[1], rating_txt, money_txt])
    L += _table(["Offer", "Year-1 gross cash by source", "Year-1 gross cash by certainty",
                 "Rating weight by source", "Money/time inputs by source"], rows)
    L.append("")

    # 7. notes
    L.append("## 7. Notes, assumptions and rules")
    L.append("")
    seen: set[str] = set()
    for n in ev.notes + [n for i in ids for n in ev.offers[i].notes]:
        if n not in seen:
            seen.add(n)
            L.append(f"- {n}")
    wm = p.workload_model
    if wm.low_value_weight != 1.0 or wm.overload_threshold is not None:
        L.append(f"- Workload burden: low-value hours count {wm.low_value_weight:g}x"
                 + (f"; weekly time above {wm.overload_threshold:g} h counts "
                    f"{wm.overload_multiplier:g}x" if wm.overload_threshold is not None else "")
                 + ".")
    used = sorted({u for i in ids for u in ev.offers[i].rules_used})
    if used:
        L.append("- Rules used: " + "; ".join(used) + ".")
    for a in MODEL_ASSUMPTIONS:
        L.append(f"- {a}")
    L.append("")
    L.append("This report is decision support, not financial, tax or legal advice. Verify tax "
             "and social-insurance figures against your payslip or the local authority before "
             "relying on them.")
    L.append("")
    return "\n".join(L)


def _rounded(x: Any) -> Any:
    """Round floats so the JSON is identical across Python versions (3.12 changed float
    summation, which moves the last bits of some sums)."""
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_rounded(v) for v in x]
    return x


def to_json(ev: Evaluation, meta: dict[str, Any]) -> dict[str, Any]:
    return _rounded({
        "tool": {"name": "offer-compass", "version": __version__},
        "inputs": meta.get("inputs", {}),
        "profile": {"name": ev.profile.name, "synthetic": ev.profile.synthetic,
                    "weights": ev.weights, "pessimism": ev.pessimism},
        "anchors": {k: vars(a) for k, a in ev.anchors.items()},
        "ranking": [
            {
                "offer": r.offer_id, "name": r.name, "rank": r.rank, "excluded": r.excluded,
                "score": {"point": r.point, "low": r.lo, "base": r.mid, "high": r.hi},
                "criteria": {k: {"weight": c.weight, "point": c.point, "low": c.lo,
                                 "base": c.mid, "high": c.hi} for k, c in r.criteria.items()},
                "constraints": [vars(c) for c in r.constraints],
                "readiness": {"ready": r.ready, "gaps": r.gaps,
                              "provisional": r.provisional, "advisories": r.advisories},
            }
            for r in ev.results
        ],
        "metrics": {i: {k: list(v) for k, v in sorted(d.numbers.items())}
                    for i, d in ev.offers.items()},
        "projections": {i: d.projections["base"].as_dict() for i, d in ev.offers.items()},
        "robustness": ev.robustness,
        "notes": ev.notes + [n for d in ev.offers.values() for n in d.notes],
        "risk": {"default": ev.pessimism, "by_criterion": ev.lambdas},
    })
