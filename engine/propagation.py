"""Look-ahead: remove donors that can no longer work, before the search tries them.

Forward checking   after giving donor D to a unit, remove D from every open unit that cannot share D.
AC-3               the same, and then keep going: if that leaves another unit with only one donor,
                   that donor is as good as taken, so remove it from the other units too.
"""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Iterator, Optional

from engine.constraints import can_share_donor
from engine.model import Donor, Problem, Variable


class LiveDomains:
    """The donors still possible for each unit during the search, with undo."""

    def __init__(self, problem: Problem, variables: list[Variable]):
        self.rules = problem.rules
        self.donors = {v: problem.domains[v].donors for v in variables}
        self.left = {v: len(self.donors[v]) for v in variables}
        self.removed = {v: set() for v in variables}
        self.units_with = defaultdict(list)          # donor id -> units that could use this donor
        for v in variables:
            for donor in self.donors[v]:
                self.units_with[donor.donor_id].append(v)
        self.assigned: set[Variable] = set()
        self.trail: list[tuple[Variable, str]] = []  # every removal, so it can be undone
        self.total_removed = 0

    def possible(self, variable: Variable) -> Iterator[Donor]:
        for donor in self.donors[variable]:
            if donor.donor_id not in self.removed[variable]:
                yield donor

    def undo(self, mark: int) -> None:
        while len(self.trail) > mark:
            variable, donor_id = self.trail.pop()
            self.removed[variable].remove(donor_id)
            self.left[variable] += 1

    def _remove(self, variable: Variable, donor_id: str) -> None:
        self.removed[variable].add(donor_id)
        self.left[variable] -= 1
        self.trail.append((variable, donor_id))
        self.total_removed += 1

    def _revise(self, unit: Variable, other: Variable, donor_id: str) -> bool:
        """Remove donor_id from `unit` if `other` needs this same donor. True if it was removed."""
        if unit == other or unit in self.assigned or donor_id in self.removed[unit]:
            return False
        if can_share_donor(unit, other, self.rules):
            return False
        self._remove(unit, donor_id)
        return True

    def forward_check(self, variable: Variable, donor: Donor) -> Optional[Variable]:
        """Call after an assignment. Returns a unit that ran out of donors, or None."""
        for unit in self.units_with[donor.donor_id]:
            if self._revise(unit, variable, donor.donor_id) and self.left[unit] == 0:
                return unit
        return None

    def ac3(self, assigned: Optional[tuple[Variable, Donor]] = None) -> Optional[Variable]:
        """Make all open units arc consistent. Returns a unit that ran out of donors, or None.

        Normal AC-3 puts every arc in the queue. Here two units only conflict over the SAME donor,
        so a donor of unit X can lose its support in unit Y only when Y has one donor left.
        That is why the queue holds just the units with a single possible donor.
        """
        if assigned is not None:
            queue = deque([(assigned[0], assigned[1].donor_id)])
        else:
            queue = deque((v, self._only_donor(v)) for v in self.donors if self.left[v] == 1)
        while queue:
            other, donor_id = queue.popleft()
            for unit in self.units_with[donor_id]:
                if self._revise(unit, other, donor_id):
                    if self.left[unit] == 0:
                        return unit
                    if self.left[unit] == 1:
                        queue.append((unit, self._only_donor(unit)))
        return None

    def _only_donor(self, variable: Variable) -> str:
        return next(self.possible(variable)).donor_id


def hardest_unit(open_units: list[Variable], live: LiveDomains) -> Variable:
    """MRV: the unit with the fewest donors left. Ties keep the fixed order, so critical goes first."""
    return min(open_units, key=live.left.__getitem__)
