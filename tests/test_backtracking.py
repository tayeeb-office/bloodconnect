import random
from datetime import date

import pytest
from helpers import HOSPITAL, as_rows, donor, donor_row, most_units_possible, request, request_row

from engine.backtracking import NO_SOLUTION, SOLVED, STEP_LIMIT, solve
from engine.compatibility import BLOOD_GROUPS
from engine.constraints import INSIDE_GAP, SAME_DAY
from engine.loader import load_rows, to_donor, to_hospital, to_request
from engine.model import build_problem
from engine.validator import validate


def run(donors, requests, **kwargs):
    problem = build_problem(donors, [HOSPITAL], requests)
    return problem, solve(problem, **kwargs)


def test_goes_back_and_changes_an_earlier_choice():
    # The AB+ unit is critical, so it goes first and takes D1. Only D1 fits A-, so it must undo.
    donors = [donor("D1", "A-"), donor("D2", "B+")]
    _, result = run(donors, [request("R1", "AB+", urgency="critical"), request("R2", "A-")])
    assert result.status == SOLVED and result.backtracks == 1
    assert {v.name: d.donor_id for v, d in result.assignment.items()} == {"R1-U1": "D2", "R2-U1": "D1"}


def test_unit_without_any_donor_is_reported_and_the_rest_is_solved():
    _, result = run([donor("D1", "A+")], [request("R1", "O-", urgency="critical"), request("R2", "A+")])
    assert [v.name for v in result.assignment] == ["R2-U1"]
    assert [v.name for v in result.unmatched] == ["R1-U1"]
    assert "blood group" in list(result.unmatched.values())[0]


def test_too_few_donors_gives_no_solution_and_best_partial():
    _, result = run([donor("D1", "O+")], [request("R1", "O+", units=2)])
    assert result.status == NO_SOLUTION
    assert len(result.assignment) == 1 and len(result.unmatched) == 1


def test_step_limit_stops_the_search():
    donors = [donor(f"D{i}", "O+") for i in range(8)]
    _, result = run(donors, [request("R1", "O+", units=9)], max_steps=500)
    assert result.status == STEP_LIMIT and result.steps == 500


def test_blocked_rules_and_dead_ends_are_counted():
    # D1 is the only donor. R1 takes it, then R2 (same day) and R3 (3 days later) cannot have it.
    _, same_day = run([donor("D1", "O+")], [request("R1", "O+"), request("R2", "O+")])
    assert same_day.blocked == {SAME_DAY: 1}
    assert {v.name: n for v, n in same_day.dead_ends.items()} == {"R2-U1": 1, "R1-U1": 1}
    _, in_gap = run([donor("D1", "O+")], [request("R1", "O+"), request("R3", "O+", day=3)])
    assert in_gap.blocked == {INSIDE_GAP: 1}


def test_critical_requests_come_first():
    problem, _ = run([donor("D1", "O+")], [request("R1", "O+"), request("R2", "O+", urgency="critical")])
    assert problem.variables[0].request.request_id == "R2"


def test_random_small_cases_agree_with_a_different_algorithm():
    rng = random.Random(7)
    outcomes = set()
    for _ in range(300):
        donors = [donor(f"D{i}", rng.choice(BLOOD_GROUPS), rng.choice([None, 60, 200])) for i in range(6)]
        requests = [request(f"R{i}", rng.choice(BLOOD_GROUPS), day=rng.randrange(3)) for i in range(4)]
        problem, result = run(donors, requests)
        assert validate(as_rows(result.assignment), map(donor_row, donors), map(request_row, requests)) == []
        possible = sum(len(problem.domains[v]) > 0 for v in problem.variables)
        assert (result.status == SOLVED) == (most_units_possible(problem) == possible)
        outcomes.add(result.status)
    assert outcomes == {SOLVED, NO_SOLUTION}


# dataset: (status, matched, units, units with no possible donor, most units that can be matched)
TEST_CASES = {
    "low_backtrack":  (SOLVED, 12, 12, 0, 12),
    "high_backtrack": (SOLVED, 12, 12, 0, 12),
    "rare_blood":     (NO_SOLUTION, 11, 21, 0, 12),
    "critical_day":   (STEP_LIMIT, 27, 28, 0, 28),
    "recent_donors":  (NO_SOLUTION, 10, 14, 0, 10),
    "impossible":     (SOLVED, 17, 22, 5, 17),
}


@pytest.fixture(scope="module")
def solved():
    """name -> (problem, result, violations, donor rows, request rows), each solved once."""
    found = {}
    for name in TEST_CASES:
        donor_rows, hospital_rows, request_rows = load_rows(name)
        problem = build_problem([to_donor(r) for r in donor_rows], [to_hospital(r) for r in hospital_rows],
                                [to_request(r) for r in request_rows])
        result = solve(problem)
        found[name] = (problem, result, validate(as_rows(result.assignment), donor_rows, request_rows),
                       donor_rows, request_rows)
    return found


@pytest.mark.parametrize("name", TEST_CASES)
def test_monitoring_datasets_show_their_case(solved, name):
    problem, result, violations, _, _ = solved[name]
    empty = sum(len(problem.domains[v]) == 0 for v in problem.variables)
    assert (result.status, len(result.assignment), len(problem.variables), empty,
            most_units_possible(problem)) == TEST_CASES[name]
    assert violations == []
    # Every step either breaks a rule or places a donor. Placed donors are undone or still placed.
    assert 0 <= result.steps - result.blocked.total() - result.backtracks <= len(problem.variables)


def test_monitoring_datasets_are_what_their_names_say(solved):
    assert 0 < solved["low_backtrack"][1].backtracks < 100 < 10_000 < solved["high_backtrack"][1].backtracks
    rare = [r["blood_group"] for r in solved["rare_blood"][4]]
    assert sum(g.endswith("-") for g in rare) > len(rare) / 2
    assert {(r["urgency"], r["needed_date"]) for r in solved["critical_day"][4]} == {("critical", "2026-12-01")}
    recent = [r for r in solved["recent_donors"][3] if r["last_donation_date"]
              and (date(2026, 12, 1) - date.fromisoformat(r["last_donation_date"])).days < 120]
    assert len(recent) == 60
    assert {v.request.blood_group for v in solved["impossible"][1].unmatched} == {"O-"}


@pytest.mark.parametrize("size", ["small", "medium", "large", "tight"])
def test_datasets_have_zero_violations(size):
    donor_rows, hospital_rows, request_rows = load_rows(size)
    problem = build_problem([to_donor(r) for r in donor_rows], [to_hospital(r) for r in hospital_rows],
                            [to_request(r) for r in request_rows])
    result = solve(problem)
    assert validate(as_rows(result.assignment), donor_rows, request_rows) == []
    assert len(result.assignment) + len(result.unmatched) == len(problem.variables)
    if size == "tight":
        assert result.status == STEP_LIMIT
        assert most_units_possible(problem) == 27  # of 39 units, so a full match is impossible
        assert len(result.assignment) == 26
    else:
        assert result.status == SOLVED and not result.unmatched
