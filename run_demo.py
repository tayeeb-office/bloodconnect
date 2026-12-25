"""Match one dataset with plain backtracking and validate the result.

    python run_demo.py              small dataset
    python run_demo.py medium       medium, large or tight
"""
import argparse
import sys

from engine.backtracking import NO_SOLUTION, SOLVED, STEP_LIMIT, solve
from engine.loader import load_rows, to_donor, to_hospital, to_request
from engine.model import build_problem
from engine.validator import validate

STATUS_TEXT = {
    SOLVED: "SOLVED",
    NO_SOLUTION: "NO COMPLETE SOLUTION (searched everything), best partial match shown",
    STEP_LIMIT: "STOPPED AT STEP LIMIT, best partial match shown",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="BloodConnect: plain backtracking demo")
    parser.add_argument("size", nargs="?", default="small", choices=["small", "medium", "large", "tight"])
    parser.add_argument("--max-steps", type=int, default=200_000)
    args = parser.parse_args()

    donor_rows, hospital_rows, request_rows = load_rows(args.size)
    donors = [to_donor(r) for r in donor_rows]
    hospitals = [to_hospital(r) for r in hospital_rows]
    problem = build_problem(donors, hospitals, [to_request(r) for r in request_rows])
    result = solve(problem, args.max_steps)

    print(f"BloodConnect | dataset: {args.size} | algorithm: plain backtracking")
    print(f"{len(donors)} donors, {len(request_rows)} requests, {len(problem.variables)} units\n")

    print(f"{'Unit':<9}{'Needs':<7}{'Urgency':<10}{'Date':<12}{'Options':<9}Donor")
    for variable in problem.variables:
        request = variable.request
        donor = result.assignment.get(variable)
        who = f"{donor.donor_id} {donor.name} ({donor.blood_group}, {donor.area})" if donor else "-- UNMATCHED --"
        print(f"{variable.name:<9}{request.blood_group:<7}{request.urgency:<10}"
              f"{request.needed_date.isoformat():<12}{len(problem.domains[variable]):<9}{who}")

    if result.unmatched:
        print("\nUnmatched units:")
        for variable, reason in result.unmatched.items():
            print(f"  {variable.name}: {reason}")

    violations = validate(
        [(v.request.request_id, v.unit_no, d.donor_id) for v, d in result.assignment.items()],
        donor_rows, request_rows)
    print(f"\nStatus     : {STATUS_TEXT[result.status]}")
    print(f"Matched    : {len(result.assignment)} of {len(problem.variables)} units")
    print(f"Search     : {result.steps} steps, {result.backtracks} backtracks, {result.seconds * 1000:.1f} ms")
    print(f"Validator  : {len(violations)} violations")
    for line in violations:
        print(f"  {line}")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
