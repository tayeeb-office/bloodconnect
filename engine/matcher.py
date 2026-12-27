"""Match as many units as possible, and leave a unit empty when there are too few donors.

1. Try to find a donor for every unit (engine/backtracking.py).
2. If that is not possible, add the units one by one, most urgent first. A new unit stays only
   if the search finds a match for it together with all units kept so far. Units kept before
   it may change donor, but never lose one.

So a normal request can never push out a critical one.
"""
from __future__ import annotations

import time
from collections import Counter

from engine.backtracking import NO_SOLUTION, SOLVED, STEP_LIMIT, Result, empty_domain_reason, solve
from engine.model import URGENCY_ORDER, Problem

PARTIAL = "partial"          # some units stay empty, and the search proved that they do not fit
DEFAULT_MAX_STEPS = 200_000  # for the first try with every unit
STEPS_PER_UNIT = 2_000       # for each try when units are added one by one


def match(problem: Problem, algorithm: str = "ac3_mrv", max_steps: int = DEFAULT_MAX_STEPS,
          steps_per_unit: int = STEPS_PER_UNIT) -> Result:
    """Status: SOLVED (every possible unit), PARTIAL (the rest cannot be added), STEP_LIMIT (not sure)."""
    started = time.perf_counter()
    full = solve(problem, max_steps, algorithm)
    if full.status == SOLVED:
        return full

    total = Result(status=PARTIAL, assignment={}, steps=full.steps, backtracks=full.backtracks, pruned=full.pruned,
                   blocked=Counter(full.blocked), dead_ends=Counter(full.dead_ends))
    kept = []
    for variable in problem.variables:            # already sorted: critical first, then by date
        if len(problem.domains[variable]) == 0:
            total.unmatched[variable] = empty_domain_reason(problem, variable)
            continue
        attempt = solve(problem, steps_per_unit, algorithm, kept + [variable])
        total.steps += attempt.steps
        total.backtracks += attempt.backtracks
        total.pruned += attempt.pruned
        total.blocked += attempt.blocked
        total.dead_ends += attempt.dead_ends
        if attempt.status == SOLVED:
            kept.append(variable)
            total.assignment = attempt.assignment
        elif attempt.status == NO_SOLUTION:
            total.unmatched[variable] = "every possible donor is already used by a unit that comes first"
        else:
            total.unmatched[variable] = "no donor found within the step limit"
            total.status = STEP_LIMIT

    # Only possible when a try was cut off: the first search may have found something better.
    if total.status == STEP_LIMIT and _value(full) > _value(total):
        total.assignment, total.unmatched = full.assignment, full.unmatched
    total.seconds = time.perf_counter() - started
    return total


def _value(result: Result) -> tuple[int, ...]:
    """Matched critical units first, then urgent, then normal."""
    count = Counter(variable.request.urgency for variable in result.assignment)
    return tuple(count[urgency] for urgency in sorted(URGENCY_ORDER, key=URGENCY_ORDER.get))
