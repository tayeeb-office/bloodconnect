"""Hard constraints.

Unary constraints look at one donor and one request. They build the domains.
Binary constraints look at two units that want the same donor. Search checks them.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from engine.compatibility import is_compatible
from engine.model import Donor, Hospital, Request, Rules, Variable

WEEKEND = {4, 5}  # Bangladesh weekend: Friday, Saturday (Monday = 0)


# --- unary: donor vs request ----------------------------------------------
def approved_by_admin(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    """A new volunteer is not used until an admin approves the registration."""
    return donor.approved


def blood_compatible(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    return is_compatible(donor.blood_group, request.blood_group)


def healthy(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    return donor.health_eligible


def donation_gap(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    """At least gap_days between the last donation and the day blood is needed.

    On the snapshot day, `healthy` + `donation_gap` is the same as the CSV column
    eligible_now. We use the needed date because requests can be a few days later.
    """
    if donor.last_donation_date is None:
        return True
    return (request.needed_date - donor.last_donation_date).days >= rules.gap_days


def not_booked(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    """The donor has no saved match on that day or within gap_days of it."""
    return all(one_assignment_per_day(day, request.needed_date)
               and gap_between_assignments(day, request.needed_date, rules) for day in donor.booked_days)


def available_on_day(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    if not rules.check_available_days or donor.available_days == "any_day":
        return True
    is_weekend = request.needed_date.weekday() in WEEKEND
    return is_weekend == (donor.available_days == "weekends")


def within_travel_time(donor: Donor, request: Request, hospital: Hospital, rules: Rules) -> bool:
    """A* travel time limit. Always passes when Rules has no travel function or no limit."""
    if rules.travel_minutes is None or rules.max_travel_minutes is None:
        return True
    minutes = rules.travel_minutes(donor, hospital)
    return minutes is not None and minutes <= rules.max_travel_minutes


UNARY_CONSTRAINTS = (
    ("not approved by admin", approved_by_admin),
    ("blood group not compatible", blood_compatible),
    ("not healthy enough to donate", healthy),
    ("donated too recently", donation_gap),
    ("already matched to another request", not_booked),
    ("not available that day", available_on_day),
    ("too far or location unknown", within_travel_time),
)


def first_failed_unary(donor, request, hospital, rules) -> Optional[str]:
    """Name of the first rule this donor breaks for this request, or None."""
    for name, check in UNARY_CONSTRAINTS:
        if not check(donor, request, hospital, rules):
            return name
    return None


# --- binary: same donor on two units ----------------------------------------
SAME_DAY = "donor already used that day"
INSIDE_GAP = "donor already used within the gap"


def one_assignment_per_day(day_a: date, day_b: date) -> bool:
    return day_a != day_b


def gap_between_assignments(day_a: date, day_b: date, rules: Rules) -> bool:
    """A donor matched on Monday cannot also be matched on Thursday."""
    return abs((day_a - day_b).days) >= rules.gap_days


def shared_donor_conflict(a: Variable, b: Variable, rules: Rules) -> Optional[str]:
    """Name of the rule that stops one donor from serving units a and b, or None."""
    day_a, day_b = a.request.needed_date, b.request.needed_date
    if not one_assignment_per_day(day_a, day_b):
        return SAME_DAY
    if not gap_between_assignments(day_a, day_b, rules):
        return INSIDE_GAP
    return None


def can_share_donor(a: Variable, b: Variable, rules: Rules) -> bool:
    """May units a and b both be given to one donor?"""
    return shared_donor_conflict(a, b, rules) is None
