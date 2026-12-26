"""Independent validator: checks a finished match against the raw rows.

It does NOT import the engine's model, constraints or compatibility table. It
works from CSV rows and its own version of every rule, so a bug in the engine
cannot hide itself here.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date


def _antigens(group: str) -> set[str]:
    """'AB-' -> {'A', 'B'};  'O+' -> {'D'}."""
    found = {letter for letter in group[:-1] if letter in "AB"}
    if group.endswith("+"):
        found.add("D")
    return found


def validate(assignment, donor_rows, request_rows, gap_days=120, check_available_days=True,
             travel_minutes=None, max_travel_minutes=None) -> list[str]:
    """Return a list of broken rules (empty list = valid).

    assignment: list of (request_id, unit_no, donor_id)
    travel_minutes: optional function (donor_row, request_row) -> minutes or None
    """
    donors = {row["donor_id"]: row for row in donor_rows}
    requests = {row["request_id"]: row for row in request_rows}
    problems: list[str] = []
    seen_units = set()
    donor_days = defaultdict(list)

    for request_id, unit_no, donor_id in assignment:
        where = f"{request_id}-U{unit_no} <- {donor_id}"
        request, donor = requests.get(request_id), donors.get(donor_id)
        if request is None or donor is None:
            problems.append(f"{where}: unknown request or donor")
            continue
        if not 1 <= unit_no <= int(request["units"]):
            problems.append(f"{where}: this request has no such unit")
        if (request_id, unit_no) in seen_units:
            problems.append(f"{where}: unit was given two donors")
        seen_units.add((request_id, unit_no))

        if donor.get("approval_status", "approved") != "approved":
            problems.append(f"{where}: donor is not approved by admin")

        # Red cells are safe if the donor has no antigen that the patient lacks.
        if not _antigens(donor["blood_group"]) <= _antigens(request["blood_group"]):
            problems.append(f"{where}: {donor['blood_group']} cannot be given to {request['blood_group']}")

        if not (18 <= int(donor["age"]) <= 60 and int(donor["weight_kg"]) >= 50
                and donor["health_issue"] == "none"):
            problems.append(f"{where}: donor is not healthy enough")

        day = date.fromisoformat(request["needed_date"])
        if donor["last_donation_date"]:
            gap = (day - date.fromisoformat(donor["last_donation_date"])).days
            if gap < gap_days:
                problems.append(f"{where}: only {gap} days since last donation")

        if check_available_days:
            day_type = "weekends" if day.strftime("%a") in ("Fri", "Sat") else "weekdays"
            if donor["available_days"] not in ("any_day", day_type):
                problems.append(f"{where}: donor is not available on {day}")

        if travel_minutes is not None and max_travel_minutes is not None:
            minutes = travel_minutes(donor, request)
            if minutes is None or minutes > max_travel_minutes:
                problems.append(f"{where}: travel time {minutes} is over the limit")

        donor_days[donor_id].append(day)

    for donor_id, days in donor_days.items():
        days.sort()
        for earlier, later in zip(days, days[1:]):
            if earlier == later:
                problems.append(f"{donor_id}: used twice on {earlier}")
            elif (later - earlier).days < gap_days:
                problems.append(f"{donor_id}: used on {earlier} and again on {later}")
    return problems
