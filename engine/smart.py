"""Connect the three AI parts: A* travel time and the ML willingness score go into the CSP.

Hard rule        travel time must be under the limit (Rules.max_travel_minutes)
Soft preference  donors with a high willingness score and a short trip are tried first
"""
from __future__ import annotations

from astar.route import minutes_between, travel_minutes
from engine.model import Donor, Hospital, Rules

MAX_TRAVEL_MINUTES = 60
WILLINGNESS_SHARE = 0.7      # the rest of the preference is a short trip


def smart_rules(max_travel_minutes: float = MAX_TRAVEL_MINUTES, gap_days: int = 120) -> Rules:
    return Rules(gap_days=gap_days, max_travel_minutes=max_travel_minutes, travel_minutes=travel_minutes)


def preference(donor: Donor, hospital: Hospital, rules: Rules) -> float:
    """0 (try last) to 1 (try first)."""
    willing = 0.5 if donor.willingness is None else donor.willingness
    minutes = travel_minutes(donor, hospital)
    limit = rules.max_travel_minutes or MAX_TRAVEL_MINUTES
    near = 0.0 if minutes is None else max(0.0, 1 - minutes / limit)
    return WILLINGNESS_SHARE * willing + (1 - WILLINGNESS_SHARE) * near


def row_travel_minutes(hospital_rows):
    """The same travel time for the validator, which works on raw rows."""
    node_of = {row["hospital_id"]: row["node_id"] for row in hospital_rows}

    def minutes(donor_row, request_row):
        if not donor_row["node_id"]:
            return None
        return minutes_between(donor_row["node_id"], node_of[request_row["hospital_id"]])
    return minutes
