"""The CSP model: donors, requests, Variable, Domain and the problem itself.

Variable = one unit of blood in one request (a request for 3 units makes 3 variables)
Domain   = the donors that pass every one-donor rule for that unit
Solution = one donor per variable, with no donor used against the pair rules
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

# Lower number = matched first.
URGENCY_ORDER = {"critical": 0, "urgent": 1, "normal": 2}


@dataclass(frozen=True)
class Donor:
    donor_id: str
    name: str
    blood_group: str
    health_eligible: bool
    last_donation_date: Optional[date]   # None = never donated
    available_days: str                  # any_day | weekdays | weekends
    area: str = ""
    node_id: Optional[str] = None        # node in the Dhaka graph, None = location unknown
    approved: bool = True                # False until an admin accepts a new volunteer
    willingness: Optional[float] = None  # ML score 0 to 1, None = not known
    booked_days: tuple[date, ...] = ()   # days this donor already gives blood for a saved match


@dataclass(frozen=True)
class Hospital:
    hospital_id: str
    name: str
    node_id: str


@dataclass(frozen=True)
class Request:
    request_id: str
    hospital_id: str
    blood_group: str
    units: int
    urgency: str
    needed_date: date


@dataclass(frozen=True)
class Variable:
    """One blood unit that needs one donor."""
    request: Request
    unit_no: int

    @property
    def name(self) -> str:
        return f"{self.request.request_id}-U{self.unit_no}"


@dataclass
class Domain:
    """Donors still possible for one variable, plus why the others were removed."""
    donors: list[Donor]
    removed_by: dict[str, int] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.donors)

    def __iter__(self):
        return iter(self.donors)


# travel_minutes(donor, hospital) -> minutes, or None if the location is unknown.
TravelTime = Callable[[Donor, Hospital], Optional[float]]


@dataclass(frozen=True)
class Rules:
    """Settings that the admin will be able to change on the website."""
    gap_days: int = 120
    check_available_days: bool = True
    # Travel limit with A* times (see engine/smart.py). Off while either is None.
    max_travel_minutes: Optional[float] = None
    travel_minutes: Optional[TravelTime] = None


@dataclass
class Problem:
    variables: list[Variable]
    domains: dict[Variable, Domain]
    hospitals: dict[str, Hospital]
    rules: Rules


def build_problem(donors, hospitals, requests, rules: Rules = Rules(),
                  preference: Optional[Callable[[Donor, Hospital, Rules], float]] = None) -> Problem:
    """Turn requests into variables and filter donors into each variable's domain.

    preference: optional soft score. Donors with a higher score are tried first.
    """
    from engine.constraints import first_failed_unary

    hospital_by_id = {h.hospital_id: h for h in hospitals}
    # Urgent requests first: this is the fixed variable order of plain backtracking.
    ordered = sorted(requests, key=lambda r: (URGENCY_ORDER[r.urgency], r.needed_date, r.request_id))

    variables, domains = [], {}
    for request in ordered:
        keep, removed = [], {}
        for donor in donors:
            failed = first_failed_unary(donor, request, hospital_by_id[request.hospital_id], rules)
            if failed is None:
                keep.append(donor)
            else:
                removed[failed] = removed.get(failed, 0) + 1
        if preference is not None:
            hospital = hospital_by_id[request.hospital_id]
            keep.sort(key=lambda donor: preference(donor, hospital, rules), reverse=True)
        for unit_no in range(1, request.units + 1):
            variable = Variable(request, unit_no)
            variables.append(variable)
            domains[variable] = Domain(list(keep), dict(removed))
    return Problem(variables, domains, hospital_by_id, rules)
