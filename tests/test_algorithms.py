"""The four algorithms, the matcher that leaves units empty, and the smart (A* + ML) rules."""
import random
from collections import Counter
from dataclasses import replace
from datetime import timedelta

import pytest
from helpers import DAY, HOSPITAL, as_rows, donor, donor_row, most_units_possible, request, request_row

from engine.backtracking import ALGORITHMS, SOLVED, STEP_LIMIT, solve
from engine.compatibility import BLOOD_GROUPS
from engine.constraints import first_failed_unary
from engine.loader import load_rows, to_donor, to_hospital, to_request
from engine.matcher import PARTIAL, match
from engine.model import Rules, build_problem
from engine.smart import MAX_TRAVEL_MINUTES, preference, row_travel_minutes, smart_rules
from engine.validator import validate


def load(name, **kwargs):
    donor_rows, hospital_rows, request_rows = load_rows(name)
    return build_problem([to_donor(r) for r in donor_rows], [to_hospital(r) for r in hospital_rows],
                         [to_request(r) for r in request_rows], **kwargs), donor_rows, hospital_rows, request_rows


def random_case(rng):
    donors = [donor(f"D{i}", rng.choice(BLOOD_GROUPS), rng.choice([None, 60, 200])) for i in range(6)]
    requests = [request(f"R{i}", rng.choice(BLOOD_GROUPS), rng.choice([1, 1, 2]),
                        rng.choice(["critical", "urgent", "normal"]), rng.randrange(3)) for i in range(4)]
    return donors, requests


def test_all_algorithms_give_the_same_answer():
    rng = random.Random(11)
    answers = Counter()
    for _ in range(300):
        donors, requests = random_case(rng)
        problem = build_problem(donors, [HOSPITAL], requests)
        results = {a: solve(problem, algorithm=a) for a in ALGORITHMS}
        possible = sum(len(problem.domains[v]) > 0 for v in problem.variables)
        assert {r.status == SOLVED for r in results.values()} == {most_units_possible(problem) == possible}
        for result in results.values():
            assert validate(as_rows(result.assignment), map(donor_row, donors), map(request_row, requests)) == []
        assert results["forward_checking"].steps <= results["backtracking"].steps
        assert results["ac3"].steps <= results["forward_checking"].steps
        answers[results["ac3"].status] += 1
    assert min(answers.values()) > 30 and len(answers) == 2


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_matcher_leaves_the_right_units_empty(algorithm):
    rng = random.Random(5)
    seen = Counter()
    for _ in range(200):
        donors, requests = random_case(rng)
        problem = build_problem(donors, [HOSPITAL], requests)
        result = match(problem, algorithm)
        assert validate(as_rows(result.assignment), map(donor_row, donors), map(request_row, requests)) == []
        assert set(result.assignment) | set(result.unmatched) == set(problem.variables)
        # As many units as possible, and as many critical ones as if nobody else had asked.
        assert len(result.assignment) == most_units_possible(problem)
        critical = build_problem(donors, [HOSPITAL], [r for r in requests if r.urgency == "critical"])
        assert sum(v.request.urgency == "critical" for v in result.assignment) == most_units_possible(critical)
        seen[result.status] += 1
    assert set(seen) == {SOLVED, PARTIAL}


def test_a_step_limit_is_reported():
    donors = [donor(f"D{i}", "O+") for i in range(8)]
    result = match(build_problem(donors, [HOSPITAL], [request("R1", "O+", 9)]), "backtracking", 500, 100)
    assert result.status == STEP_LIMIT and len(result.assignment) == 8


def test_unknown_algorithm_is_refused():
    with pytest.raises(ValueError):
        solve(build_problem([donor("D1", "O+")], [HOSPITAL], [request("R1", "O+")]), algorithm="magic")


def test_mrv_solves_the_cases_that_stop_plain_backtracking():
    for name, units in (("high_backtrack", 12), ("critical_day", 28)):
        result = solve(load(name)[0], 1000, "ac3_mrv")
        assert (result.status, len(result.assignment), result.backtracks) == (SOLVED, units, 0)


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("name", ["small", "medium", "large", "rare_blood", "recent_donors", "impossible"])
def test_smart_matching_has_zero_violations(name, algorithm):
    problem, donor_rows, hospital_rows, request_rows = load(name, rules=smart_rules(), preference=preference)
    result = match(problem, algorithm, 2000, 100)
    assert result.assignment
    assert validate(as_rows(result.assignment), donor_rows, request_rows,
                    travel_minutes=row_travel_minutes(hospital_rows), max_travel_minutes=MAX_TRAVEL_MINUTES) == []


def test_willing_and_near_donors_come_first():
    far, near = replace(donor("D1", "O+"), node_id="N57"), replace(donor("D2", "O+"), node_id=HOSPITAL.node_id)
    willing = replace(near, donor_id="D3", willingness=0.9)
    problem = build_problem([far, near, willing], [HOSPITAL], [request("R1", "O+")], Rules(), preference)
    assert [d.donor_id for d in problem.domains[problem.variables[0]]] == ["D3", "D2", "D1"]


@pytest.mark.parametrize("days, ok", [(0, False), (119, False), (120, True), (-119, False), (-120, True)])
def test_booked_donor_is_blocked_for_the_gap(days, ok):
    booked = replace(donor("D1", "O+"), booked_days=(DAY + timedelta(days=days),))
    failed = first_failed_unary(booked, request("R1", "O+"), HOSPITAL, Rules())
    assert failed == (None if ok else "already matched to another request")
