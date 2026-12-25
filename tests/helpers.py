"""Small builders so each test shows only what matters."""
from datetime import date, timedelta

from engine.model import Donor, Hospital, Request

DAY = date(2026, 12, 1)  # a Tuesday
HOSPITAL = Hospital("H1", "Test Hospital", "N30")


def donor(donor_id, group, last_days_ago=None, healthy=True, available="any_day"):
    last = None if last_days_ago is None else DAY - timedelta(days=last_days_ago)
    return Donor(donor_id, donor_id, group, healthy, last, available)


def request(request_id, group, units=1, urgency="normal", day=0):
    return Request(request_id, "H1", group, units, urgency, DAY + timedelta(days=day))


def donor_row(d):
    return {"donor_id": d.donor_id, "blood_group": d.blood_group, "age": "30", "weight_kg": "60",
            "health_issue": "none" if d.health_eligible else "recent_illness",
            "last_donation_date": d.last_donation_date.isoformat() if d.last_donation_date else "",
            "available_days": d.available_days}


def request_row(r):
    return {"request_id": r.request_id, "blood_group": r.blood_group, "units": str(r.units),
            "needed_date": r.needed_date.isoformat()}


def as_rows(assignment):
    return [(v.request.request_id, v.unit_no, d.donor_id) for v, d in assignment.items()]


def most_units_possible(problem):
    """Largest number of units that can be matched (augmenting paths).

    A separate algorithm used to check the CSP. Valid when all needed dates are within
    the gap, because then every donor can be used at most once.
    """
    used_by = {}

    def place(variable, tried):
        for d in problem.domains[variable]:
            if d.donor_id not in tried:
                tried.add(d.donor_id)
                if d.donor_id not in used_by or place(used_by[d.donor_id], tried):
                    used_by[d.donor_id] = variable
                    return True
        return False

    return sum(place(v, set()) for v in problem.variables)
