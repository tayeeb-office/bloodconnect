"""The demo command: every dataset can be run, and 'all' compares them."""
import csv
import sys

import pytest
import run_demo
import seed


def demo(monkeypatch, *arguments):
    monkeypatch.setattr(sys, "argv", ["run_demo.py", *arguments])
    return run_demo.main()


def test_demo_knows_every_generated_dataset():
    assert set(run_demo.DATASETS) == set(seed.SIZES)


def test_one_dataset_prints_the_summary(monkeypatch, capsys):
    assert demo(monkeypatch, "low_backtrack") == 0
    text = capsys.readouterr().out
    assert "28 backtracks" in text and "265 rule violations" in text and "Validator  : 0 violations" in text


def test_all_compares_every_dataset_and_saves_csv(monkeypatch, capsys, tmp_path):
    path = tmp_path / "results.csv"
    assert demo(monkeypatch, "all", "--max-steps", "2000", "--csv", str(path)) == 0
    text = capsys.readouterr().out
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["Dataset"] for r in rows] == run_demo.DATASETS
    assert all(r["Violations"] == "0" and r["Dataset"] in text for r in rows)


def test_exit_code_is_1_when_a_match_breaks_a_rule(monkeypatch):
    monkeypatch.setattr(run_demo, "validate", lambda *a: ["broken"])
    assert demo(monkeypatch, "small") == 1


def test_csv_needs_all(monkeypatch):
    with pytest.raises(SystemExit):
        demo(monkeypatch, "small", "--csv", "x.csv")
