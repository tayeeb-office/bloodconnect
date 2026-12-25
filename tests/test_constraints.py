import csv
from datetime import date

import pytest
from helpers import DAY, HOSPITAL, donor, request

from engine.compatibility import BLOOD_GROUPS, is_compatible
from engine.constraints import can_share_donor, first_failed_unary
from engine.loader import DATA_DIR, to_donor
from engine.model import Rules, Variable
from engine.validator import _antigens


def failed(d, r, rules=Rules()):
    return first_failed_unary(d, r, HOSPITAL, rules)


def test_compatibility_table_agrees_with_antigen_rule():
    for giver in BLOOD_GROUPS:
        for patient in BLOOD_GROUPS:
            assert is_compatible(giver, patient) == (_antigens(giver) <= _antigens(patient)), (giver, patient)


def test_universal_donor_and_recipient():
    assert all(is_compatible("O-", g) for g in BLOOD_GROUPS)
    assert all(is_compatible(g, "AB+") for g in BLOOD_GROUPS)
    assert [g for g in BLOOD_GROUPS if is_compatible(g, "O-")] == ["O-"]


@pytest.mark.parametrize("days_ago, ok", [(119, False), (120, True), (None, True)])
def test_gap_boundary(days_ago, ok):
    assert (failed(donor("D1", "O+", days_ago), request("R1", "O+")) is None) == ok


def test_gap_counts_to_the_needed_date():
    assert failed(donor("D1", "O+", 118), request("R1", "O+", day=2)) is None


def test_unhealthy_donor_is_removed():
    assert failed(donor("D1", "O+", healthy=False), request("R1", "O+")) == "not healthy enough to donate"


def test_weekend_is_friday_and_saturday():
    friday, sunday = request("R1", "O+", day=3), request("R2", "O+", day=5)
    weekend_donor = donor("D1", "O+", available="weekends")
    assert friday.needed_date.strftime("%a") == "Fri" and sunday.needed_date.strftime("%a") == "Sun"
    assert failed(weekend_donor, friday) is None
    assert failed(weekend_donor, sunday) == "not available that day"


def test_same_donor_cannot_be_used_twice_inside_the_gap():
    first, same_day = Variable(request("R1", "O+"), 1), Variable(request("R2", "O+"), 1)
    three_days, long_after = Variable(request("R3", "O+", day=3), 1), Variable(request("R4", "O+", day=120), 1)
    assert not can_share_donor(first, same_day, Rules())
    assert not can_share_donor(first, three_days, Rules())
    assert can_share_donor(first, long_after, Rules())


def test_same_day_is_never_allowed_even_with_zero_gap():
    a, b = Variable(request("R1", "O+"), 1), Variable(request("R2", "O+"), 1)
    assert not can_share_donor(a, b, Rules(gap_days=0))


@pytest.mark.parametrize("minutes, ok", [(30, True), (31, False), (None, False)])
def test_travel_time_hook(minutes, ok):
    rules = Rules(max_travel_minutes=30, travel_minutes=lambda d, h: minutes)
    assert (failed(donor("D1", "O+"), request("R1", "O+"), rules) is None) == ok


def test_gap_and_health_match_the_eligible_now_column():
    with open(DATA_DIR / "large" / "donors.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 911 and DAY == date(2026, 12, 1)
    rules = Rules(check_available_days=False)
    for row in rows:
        ok = failed(to_donor(row), request("R1", "AB+"), rules) is None
        assert ok == (row["eligible_now"] == "1"), row["donor_id"]
