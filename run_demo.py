"""Match a dataset with plain backtracking and validate the result.

    python run_demo.py                  small dataset
    python run_demo.py rare_blood       any other dataset (python run_demo.py -h lists them)
    python run_demo.py all              one comparison table for every dataset
    python run_demo.py all --csv results.csv    also save that table for Excel
"""
import argparse
import csv
import sys
from collections import Counter

from engine.backtracking import NO_SOLUTION, SOLVED, STEP_LIMIT, solve
from engine.loader import load_rows, to_donor, to_hospital, to_request
from engine.model import build_problem
from engine.validator import validate

# Easy ones first, then the test cases.
DATASETS = ["small", "medium", "large", "tight", "low_backtrack", "high_backtrack",
            "rare_blood", "critical_day", "recent_donors", "impossible"]

STATUS_TEXT = {
    SOLVED: "SOLVED",
    NO_SOLUTION: "NO COMPLETE SOLUTION (searched everything), best partial match shown",
    STEP_LIMIT: "STOPPED AT STEP LIMIT, best partial match shown",
}
SHORT_STATUS = {SOLVED: "solved", NO_SOLUTION: "no full match", STEP_LIMIT: "step limit"}


def run(name, max_steps):
    """Solve and validate one dataset."""
    donor_rows, hospital_rows, request_rows = load_rows(name)
    problem = build_problem([to_donor(r) for r in donor_rows], [to_hospital(r) for r in hospital_rows],
                            [to_request(r) for r in request_rows])
    result = solve(problem, max_steps)
    violations = validate(
        [(v.request.request_id, v.unit_no, d.donor_id) for v, d in result.assignment.items()],
        donor_rows, request_rows)
    return problem, result, violations, len(donor_rows), len(request_rows)


def impossible_units(problem):
    return sum(len(domain) == 0 for domain in problem.domains.values())


def print_one(name, max_steps):
    problem, result, violations, donor_count, request_count = run(name, max_steps)
    units = len(problem.variables)

    print(f"BloodConnect | dataset: {name} | algorithm: plain backtracking")
    print(f"{donor_count} donors, {request_count} requests, {units} units\n")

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

    ruled_out = sum((Counter(domain.removed_by) for domain in problem.domains.values()), Counter())
    print("\nDonors ruled out before the search (added up over all units):")
    for rule, times in ruled_out.most_common():
        print(f"  {rule}: {times}")
    print("Rule violations blocked during the search:")
    for rule, times in result.blocked.most_common():
        print(f"  {rule}: {times}")
    if not result.blocked:
        print("  none")
    if result.dead_ends:
        print("Units where the search got stuck most often:")
        for variable, times in result.dead_ends.most_common(3):
            print(f"  {variable.name} ({variable.request.blood_group}): {times} times")

    status = STATUS_TEXT[result.status]
    if result.status == SOLVED and result.unmatched:
        status = "SOLVED, except units that have no possible donor"
    print(f"\nStatus     : {status}")
    print(f"Matched    : {len(result.assignment)} of {units} units")
    print(f"Impossible : {impossible_units(problem)} units with no possible donor")
    print(f"Search     : {result.steps} steps, {result.backtracks} backtracks, {result.seconds * 1000:.1f} ms")
    print(f"Blocked    : {result.blocked.total()} rule violations stopped during the search")
    print(f"Validator  : {len(violations)} violations")
    for line in violations:
        print(f"  {line}")
    return len(violations)


def print_all(max_steps, csv_path=None):
    rows = []
    for name in DATASETS:
        problem, result, violations, donor_count, _ = run(name, max_steps)
        rows.append({
            "Dataset": name, "Donors": donor_count, "Units": len(problem.variables),
            "Matched": len(result.assignment), "Impossible": impossible_units(problem),
            "Steps": result.steps, "Backtracks": result.backtracks, "Blocked": result.blocked.total(),
            "Violations": len(violations), "Status": SHORT_STATUS[result.status],
        })

    print("BloodConnect | all datasets | algorithm: plain backtracking\n")
    print("".join(f"{column:<16}" if column == "Dataset" else f"{column:>11}" for column in list(rows[0])[:-1])
          + "  Status")
    for row in rows:
        *cells, status = row.values()
        print(f"{cells[0]:<16}" + "".join(f"{cell:>11}" for cell in cells[1:]) + f"  {status}")
    print(f"""
Impossible : units with no possible donor, known before the search starts
Steps      : donors tried
Backtracks : choices undone
Blocked    : rule violations stopped during the search (same donor twice on a day or within 120 days)
Violations : broken rules in the final match, counted by the separate validator. Must be 0
Status     : solved = every possible unit is matched
             no full match = searched everything, the units cannot all be matched together
             step limit = stopped after {max_steps} steps, so a better match may exist""")

    if csv_path:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nSaved: {csv_path}")
    return sum(row["Violations"] for row in rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="BloodConnect: plain backtracking demo")
    parser.add_argument("dataset", nargs="?", default="small", choices=DATASETS + ["all"])
    parser.add_argument("--max-steps", type=int, default=200_000)
    parser.add_argument("--csv", help="with 'all': save the comparison table to this file")
    args = parser.parse_args()
    if args.csv and args.dataset != "all":
        parser.error("--csv works only with 'all'")

    violations = print_all(args.max_steps, args.csv) if args.dataset == "all" else print_one(args.dataset, args.max_steps)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
