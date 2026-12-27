"""Plain backtracking: fixed variable order, no look-ahead, no clever ordering.

This is the baseline that AC-3, MRV and forward checking will be compared with.
"""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from engine.constraints import shared_donor_conflict
from engine.model import Donor, Problem, Variable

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
    # Rule violations the search blocked: a donor was tried, but this rule said no.
    blocked: Counter[str] = field(default_factory=Counter)          # rule -> times
    # Units that ran out of donors, so the search had to go back.
    dead_ends: Counter[Variable] = field(default_factory=Counter)   # unit -> times
    seconds: float = 0.0


class _StepLimitReached(Exception):
    pass


def solve(problem: Problem, max_steps: int = 200_000) -> Result:
    started = time.perf_counter()
    result = Result(status=NO_SOLUTION, assignment={})

    # A unit with an empty domain can never be matched. Report it and solve the rest.
    to_assign = []
    for variable in problem.variables:
        if len(problem.domains[variable]) == 0:
            result.unmatched[variable] = _empty_domain_reason(problem, variable)
        else:
            to_assign.append(variable)

    current: dict[Variable, Donor] = {}

    def broken_rule(variable: Variable, donor: Donor) -> Optional[str]:
        for other, used in current.items():
            if used.donor_id == donor.donor_id:
                rule = shared_donor_conflict(variable, other, problem.rules)
                if rule is not None:
                    return rule
        return None

    def backtrack(index: int) -> bool:
        if len(current) > len(result.assignment):
            result.assignment = dict(current)
        if index == len(to_assign):
            return True
        variable = to_assign[index]
        for donor in problem.domains[variable]:
            if result.steps >= max_steps:
                raise _StepLimitReached
            result.steps += 1
            rule = broken_rule(variable, donor)
            if rule is not None:
                result.blocked[rule] += 1
                continue
            current[variable] = donor
            if backtrack(index + 1):
                return True
            del current[variable]
            result.backtracks += 1
        result.dead_ends[variable] += 1
        return False

    try:
        if backtrack(0):
            result.status = SOLVED
    except _StepLimitReached:
        result.status = STEP_LIMIT

    for variable in to_assign:
        if variable not in result.assignment:
            result.unmatched[variable] = (
                "search stopped at the step limit" if result.status == STEP_LIMIT
                else "its possible donors are needed by other units"
            )
    result.seconds = time.perf_counter() - started
    return result


def _empty_domain_reason(problem: Problem, variable: Variable) -> str:
    removed = problem.domains[variable].removed_by
    if not removed:
        return "there are no donors"
    return "no possible donor (" + ", ".join(f"{n} {why}" for why, n in removed.items()) + ")"
