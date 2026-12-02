# Maintenance backlog

Deferred items, ordered by expected value for real evaluations. Each says why it is deferred.
Items are generic: no real offer, employer or person is referenced.

## P1 - worth doing when the need arises

1. **Calendar-year equity taxation.** Equity tax is computed per job year. It matters for
   listed RSUs vesting across a calendar-year boundary under the separate-taxation policy (to
   2027-12-31). Deferred: no current use involves equity.
2. **Contribution bases per calendar month.** One city rule version applies to a whole job
   year, while some bases follow the calendar year. The effect is a few hundred CNY a year at
   the caps. Deferred until a verified mid-year base change makes it material.
3. **Cash received per calendar year.** Disposable cash is attributed to the job year that
   earned it. A cash-flow view by receipt date would help with liquidity planning. Deferred:
   it changes no ranking.
4. **Verified city data.** Every city rule pack is `partial`. Upgrade a city to `verified`
   when an evaluation depends on it and the official notices can be read.

## P2 - known limitations, documented, low decision value now

5. **Joint scenario extremes.** The scenario ends are exact over the variable-bonus range only.
   A guaranteed extra month crossing a separate-taxation threshold as the salary varies is not
   searched. Deferred: a narrow case, documented in methodology section 2.
6. **Joint exchange-rate optimisation.** The direction is measured per scenario, one input at a
   time, not jointly with every other ranged input. Deferred: foreign-currency offers are rare
   and the residual case is narrow.
7. **Within-offer correlation in the Monte Carlo.** A bonus pool, raises and equity value may
   move together. Deferred: the coherent pessimistic and optimistic scenarios already bracket
   the fully correlated case.
8. **Foreign tax credits** for China residents paid by foreign payers. Deferred: no current use.

## P3 - convenience

9. A command that lists every input of an offer with its source tag, to speed up evidence
   review.
10. A short worked example in the README that shows the decision frontier and readiness
    sections.

## Not planned

- A general-purpose data-loss-prevention scanner. The privacy check enforces a bounded
  publication policy instead (UTF-8 text only; see `docs/privacy.md`).
- A graphical interface or a hosted service. Local, file-based use is the design.
