"""The benchmark command and its saved results."""
import csv
import sys

import benchmark
from run_demo import DATASETS

from engine.backtracking import ALGORITHMS


def test_benchmark_runs_all_four_algorithms(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "small"])
    assert benchmark.main() == 0
    text = capsys.readouterr().out
    assert all(name in text for name in ALGORITHMS) and "Saved" not in text


def test_saved_results_cover_everything_without_violations():
    for name in ("benchmark.csv", "benchmark_smart.csv"):
        with open(benchmark.RESULTS / name, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert [(r["Dataset"], r["Algorithm"]) for r in rows] == [(d, a) for d in DATASETS for a in ALGORITHMS]
        assert all(r["Violations"] == "0" for r in rows)
