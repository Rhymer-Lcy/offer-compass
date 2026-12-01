"""Tax and contribution arithmetic.

Pure functions over amounts; no I/O. The China model computes the annual reconciliation
(年度汇算) result for a job year treated as one tax year: the cumulative monthly withholding
sums to the same annual figure for a full year with one employer.
"""

from __future__ import annotations

from collections.abc import Sequence

from .rules import Bracket


def progressive(amount: float, brackets: Sequence[Bracket]) -> float:
    """Tax on `amount` under a marginal-rate table (bracket by bracket)."""
    if amount <= 0:
        return 0.0
    tax = 0.0
    lower = 0.0
    for b in brackets:
        upper = float("inf") if b.upto is None else b.upto
        if amount > lower:
            tax += (min(amount, upper) - lower) * b.rate
        if amount <= upper:
            break
        lower = upper
    return tax


def quick_deduction_tax(amount: float, brackets: Sequence[Bracket]) -> float:
    """Tax as amount x rate - quick deduction, the rate chosen by `amount` itself."""
    if amount <= 0:
        return 0.0
    for b in brackets:
        if b.upto is None or amount <= b.upto:
            return amount * b.rate - b.quick_deduction
    raise AssertionError("unreachable: last bracket is open-ended")


def bonus_separate_tax(bonus: float, monthly_brackets: Sequence[Bracket]) -> float:
    """China annual one-off bonus taxed separately: rate chosen by bonus / 12.

    This is not a marginal schedule, so it has notches: one yuan over a threshold can raise
    the tax by thousands. The engine reports such notches as warnings.
    """
    if bonus <= 0:
        return 0.0
    monthly = bonus / 12.0
    for b in monthly_brackets:
        if b.upto is None or monthly <= b.upto:
            return bonus * b.rate - b.quick_deduction
    raise AssertionError("unreachable: last bracket is open-ended")


def bonus_notch(bonus: float, monthly_brackets: Sequence[Bracket]) -> tuple[float, float] | None:
    """If `bonus` sits just above a separate-taxation threshold, return (threshold, excess tax).

    "Just above" means the extra tax caused by crossing the threshold exceeds the extra bonus,
    so the net bonus is lower than at the threshold itself.
    """
    for b in monthly_brackets[:-1]:
        assert b.upto is not None
        threshold = b.upto * 12.0
        if bonus > threshold:
            net_here = bonus - bonus_separate_tax(bonus, monthly_brackets)
            net_at = threshold - bonus_separate_tax(threshold, monthly_brackets)
            if net_here < net_at:
                return threshold, net_at - net_here
    return None


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def severance_months(tenure_months: int) -> float:
    """Statutory N: one month per full year; six months or more count as a year, less as half."""
    years, rem = divmod(tenure_months, 12)
    if rem == 0:
        return float(years)
    return years + (1.0 if rem >= 6 else 0.5)
