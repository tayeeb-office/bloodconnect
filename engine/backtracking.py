"""Backtracking search with four selectable algorithms.

    backtracking       fixed unit order, no look-ahead: the baseline
    forward_checking   after each choice, remove that donor from the other units
    ac3                like forward checking, but follows the consequences further (AC-3)
    ac3_mrv            ac3, and always continue with the unit that has the fewest donors left (MRV)

solve() looks for a donor for EVERY unit it is given. engine/matcher.py builds on it and
leaves a unit empty when there are too few donors.
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

from engine.constraints import shared_donor_conflict
from engine.model import Donor, Problem, Variable
from engine.propagation import LiveDomains, hardest_unit

ALGORITHMS = {
    "backtracking": "plain backtracking",
    "forward_checking": "forward checking",
    "ac3": "backtracking + AC-3",
    "ac3_mrv": "backtracking + AC-3 + MRV",
}

SOLVED = "solved"              # every unit that has at least one donor got one
NO_SOLUTION = "no_solution"    # searched everything: these units cannot all be matched together
STEP_LIMIT = "step_limit"      # stopped early: we do not know whether a solution exists


@dataclass
class Result:
    status: str
    assignment: dict[Variable, Donor]           # full solution, or best partial one found
    unmatched: dict[Variable, str] = field(default_factory=dict)   # unit -> reason
    steps: int = 0                              # donors tried
    backtracks: int = 0                         # assignments undone
    pruned: int = 0                             # donors removed ahead of time (not in plain backtracking)
    # Rule violations the search blocked: a donor was tried, but this rule said no.
    blocked: Counter[str] = field(default_factory=Counter)          # rule -> times
    # Units that ran out of donors, so the search had to go back.
    dead_ends: Counter[Variable] = field(default_factory=Counter)   # unit -> times
    seconds: float = 0.0


class _StepLimitReached(Exception):
    pass


def solve(problem: Problem, max_steps: int = 200_000, algorithm: str = "backtracking",
          units: Optional[list[Variable]] = None) -> Result:
    """Find one donor for every unit. `units` limits the search to some of the problem's units."""
    if algorithm not in ALGORITHMS:
        raise ValueError(f"unknown algorithm: {algorithm}")
    started = time.perf_counter()
    result = Result(status=NO_SOLUTION, assignment={})

    # A unit with an empty domain can never be matched. Report it and solve the rest.
    to_assign = []
    for variable in problem.variables if units is None else units:
        if len(problem.domains[variable]) == 0:
            result.unmatched[variable] = empty_domain_reason(problem, variable)
        else:
            to_assign.append(variable)

    live = LiveDomains(problem, to_assign)
    current: dict[Variable, Donor] = {}
    units_of = defaultdict(list)        # donor id -> units this donor has right now

    def broken_rule(variable: Variable, donor: Donor) -> Optional[str]:
        for other in units_of[donor.donor_id]:
            rule = shared_donor_conflict(variable, other, problem.rules)
            if rule is not None:
                return rule
        return None

    def look_ahead(variable: Variable, donor: Donor) -> Optional[Variable]:
        if algorithm == "backtracking":
            return None
        if algorithm == "forward_checking":
            return live.forward_check(variable, donor)
        return live.ac3((variable, donor))

    def backtrack() -> bool:
        if len(current) > len(result.assignment):
            result.assignment = dict(current)
        if len(current) == len(to_assign):
            return True
        if algorithm == "ac3_mrv":
            variable = hardest_unit([v for v in to_assign if v not in current], live)
        else:
            variable = to_assign[len(current)]
        for donor in live.possible(variable):
            if result.steps >= max_steps:
                raise _StepLimitReached
            result.steps += 1
            rule = broken_rule(variable, donor)
            if rule is not None:
                result.blocked[rule] += 1
                continue
            mark = len(live.trail)
            current[variable] = donor
            units_of[donor.donor_id].append(variable)
            live.assigned.add(variable)
            stuck = look_ahead(variable, donor)
            if stuck is None:
                if backtrack():
                    return True
            else:
                result.dead_ends[stuck] += 1
            live.undo(mark)
            live.assigned.remove(variable)
            units_of[donor.donor_id].pop()
            del current[variable]
            result.backtracks += 1
        if algorithm == "backtracking":
            result.dead_ends[variable] += 1
        return False

    try:
        # AC-3 also runs once before the search starts.
        stuck = live.ac3() if algorithm in ("ac3", "ac3_mrv") else None
        if stuck is not None:
            result.dead_ends[stuck] += 1
        elif backtrack():
            result.status = SOLVED
    except _StepLimitReached:
        result.status = STEP_LIMIT

    for variable in to_assign:
        if variable not in result.assignment:
            result.unmatched[variable] = (
                "search stopped at the step limit" if result.status == STEP_LIMIT
                else "its possible donors are needed by other units"
            )
    result.pruned = live.total_removed
    result.seconds = time.perf_counter() - started
    return result


def empty_domain_reason(problem: Problem, variable: Variable) -> str:
    removed = problem.domains[variable].removed_by
    if not removed:
        return "there are no donors"
    return "no possible donor (" + ", ".join(f"{n} {why}" for why, n in removed.items()) + ")"
