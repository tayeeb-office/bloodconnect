"""The validator must catch every kind of broken match."""
import pytest
from helpers import donor, donor_row, request, request_row

from engine.validator import validate

DONORS = [donor("D1", "O+"), donor("A", "A+"), donor("RECENT", "O+", 50),
          donor("ILL", "O+", healthy=False), donor("WEEKEND", "O+", available="weekends")]
REQUESTS = [request("R1", "O+", units=2), request("R2", "O+", day=3)]


def check(assignment, **kwargs):
    return validate(assignment, [donor_row(d) for d in DONORS], [request_row(r) for r in REQUESTS], **kwargs)


def test_good_match_passes():
    assert check([("R1", 1, "D1")]) == []


@pytest.mark.parametrize("assignment, message", [
    ([("R1", 1, "A")], "cannot be given"),
    ([("R1", 1, "RECENT")], "only 50 days"),
    ([("R1", 1, "ILL")], "not healthy"),
    ([("R1", 1, "WEEKEND")], "not available"),
    ([("R1", 1, "D1"), ("R1", 2, "D1")], "used twice"),
    ([("R1", 1, "D1"), ("R2", 1, "D1")], "and again on"),
    ([("R1", 1, "D1"), ("R1", 1, "WEEKEND")], "two donors"),
    ([("R1", 3, "D1")], "no such unit"),
    ([("R1", 1, "GHOST")], "unknown"),
])
def test_bad_match_is_caught(assignment, message):
    assert any(message in problem for problem in check(assignment))


def test_travel_limit_is_checked_when_given():
    assert check([("R1", 1, "D1")], travel_minutes=lambda d, r: 45, max_travel_minutes=30)
    assert not check([("R1", 1, "D1")], travel_minutes=lambda d, r: 20, max_travel_minutes=30)
