"""The saved willingness model."""
import csv

import pytest
import seed

from ml.score import FEATURES, features, willingness

ROW = {"total_donations": 3, "days_since_last_donation": 150, "available_days": "any_day", "max_travel_km": 10,
       "reported_unreachable": 0, "has_second_phone": 1, "past_requests": 4, "past_accepted": 3}


def test_score_moves_the_right_way():
    base = willingness(ROW)
    assert 0 < base < 1
    assert willingness(ROW | {"past_accepted": 0}) < base
    assert willingness(ROW | {"reported_unreachable": 1}) < base
    assert willingness(ROW | {"total_donations": 6}) > base


def test_new_donor_without_history_gets_a_score():
    new = ROW | {"total_donations": 0, "days_since_last_donation": -1, "past_requests": 0, "past_accepted": 0}
    assert dict(zip(FEATURES, features(new)))["response_rate"] == 0.5
    assert 0 < willingness(new) < 1


def test_saved_model_ranks_the_test_donors_well():
    with open(seed.ROOT / "data" / "training" / "test.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    ranked = sorted((willingness(r), int(r["will_donate"])) for r in rows)
    yes = sum(label for _, label in ranked)
    positions = sum(i for i, (_, label) in enumerate(ranked, 1) if label)
    auc = (positions - yes * (yes + 1) / 2) / (yes * (len(ranked) - yes))
    assert auc == pytest.approx(0.757, abs=0.005)


def test_training_again_gives_the_saved_model():
    pytest.importorskip("sklearn")
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from ml.train import read
    x, y = read(seed.ROOT / "data" / "training" / "train.csv")
    model = make_pipeline(StandardScaler(), LogisticRegression()).fit(x, y)
    assert model.predict_proba([features(ROW)])[0, 1] == pytest.approx(willingness(ROW), abs=0.001)
