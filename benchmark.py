"""Run all four algorithms on every dataset and save the numbers.

    python benchmark.py                      all datasets, writes results/benchmark.csv
    python benchmark.py small tight          only these datasets, nothing is saved
    python benchmark.py --smart              with A* travel time and ML score, writes results/benchmark_smart.csv

The full run takes about one minute. The times depend on the laptop, the other numbers do not.
"""
import argparse
import csv
import statistics
import sys
from pathlib import Path

from engine.backtracking import ALGORITHMS
from engine.matcher import DEFAULT_MAX_STEPS
from run_demo import DATASETS, SHORT_STATUS, run

SMART_MAX_STEPS = 20_000        # with a travel limit "large" has too few donors, and long tries take minutes
RESULTS = Path(__file__).resolve().parent / "results"
COLUMNS = ["Dataset", "Algorithm", "Units", "Possible", "Matched", "Success", "Unmatched", "Steps", "Backtracks",
           "Runtime_ms", "Violations", "Status"]


def measure(dataset, algorithm, max_steps, smart):
    problem, result, violations, _, _ = run(dataset, max_steps, algorithm, smart)
    times = [result.seconds]
    while len(times) < 5 and sum(times) < 0.5:        # repeat fast runs, one time is too shaky
        times.append(run(dataset, max_steps, algorithm, smart)[1].seconds)
    units = len(problem.variables)
    possible = sum(len(problem.domains[v]) > 0 for v in problem.variables)
    matched = len(result.assignment)
    return dict(zip(COLUMNS, [
        dataset, algorithm, units, possible, matched, round(100 * matched / units, 1), units - matched,
        result.steps, result.backtracks, round(statistics.median(times) * 1000, 2), len(violations),
        SHORT_STATUS[result.status]]))


def main() -> int:
    parser = argparse.ArgumentParser(description="BloodConnect: compare the four algorithms")
    parser.add_argument("datasets", nargs="*", metavar="dataset", help="default: all of " + ", ".join(DATASETS))
    parser.add_argument("--max-steps", type=int, help=f"default {DEFAULT_MAX_STEPS}, or {SMART_MAX_STEPS} with --smart")
    parser.add_argument("--smart", action="store_true", help="use A* travel time and the ML willingness score")
    args = parser.parse_args()
    max_steps = args.max_steps or (SMART_MAX_STEPS if args.smart else DEFAULT_MAX_STEPS)
    for name in args.datasets:
        if name not in DATASETS:
            parser.error(f"unknown dataset: {name}")

    print(f"{'Dataset':<16}{'Algorithm':<18}{'Matched':>9}{'Steps':>9}{'Backtracks':>12}{'Runtime':>13}"
          f"{'Violations':>12}  Status")
    rows = []
    for dataset in args.datasets or DATASETS:
        for algorithm in ALGORITHMS:
            row = measure(dataset, algorithm, max_steps, args.smart)
            rows.append(row)
            matched = f"{row['Matched']}/{row['Units']}"
            print(f"{dataset:<16}{algorithm:<18}{matched:>9}{row['Steps']:>9}{row['Backtracks']:>12}"
                  f"{row['Runtime_ms']:>10.1f} ms{row['Violations']:>12}  {row['Status']}", flush=True)
        print()

    if not args.datasets:
        path = RESULTS / ("benchmark_smart.csv" if args.smart else "benchmark.csv")
        path.parent.mkdir(exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print(f"Saved: {path}")
    return 1 if any(row["Violations"] for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
