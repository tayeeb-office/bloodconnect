"""The ML training data must be large, balanced, possible and split without overlap."""
import csv
from collections import Counter
from datetime import date

import make_training_data as maker
import pytest


@pytest.fixture(scope="module")
def splits():
    return maker.build()


@pytest.fixture(scope="module")
def donors(splits):
    return [row for rows in splits.values() for row in rows]


def yes_share(rows):
    return sum(row["will_donate"] for row in rows) / len(rows)


def test_script_gives_the_files_in_the_repo(splits):
    for name, rows in splits.items():
        assert maker.to_csv(rows) == (maker.OUT / f"{name}.csv").read_bytes()


def test_groups_genders_and_areas_are_spread_evenly(donors):
    assert len(donors) == 20_000
    assert set(Counter((d["blood_group"], d["gender"]) for d in donors).values()) == {1250}
    areas = Counter(d["node_id"] for d in donors)
    assert len(areas) == len(maker.load_nodes()) and max(areas.values()) - min(areas.values()) <= 1


def test_label_does_not_depend_on_group_gender_or_age(splits, donors):
    assert all(abs(yes_share(rows) - 0.5) < 0.02 for rows in splits.values())
    kinds = {"blood_group": lambda d: d["blood_group"], "gender": lambda d: d["gender"],
             "age": lambda d: (d["age"] - 18) // 9}
    for kind in kinds.values():
        for value in {kind(d) for d in donors}:
            assert abs(yes_share([d for d in donors if kind(d) == value]) - 0.5) < 0.05, value


def test_split_is_70_15_15_without_overlap(splits, donors):
    assert [round(len(rows) / len(donors), 2) for rows in splits.values()] == [0.70, 0.15, 0.15]
    assert len({d["donor_id"] for d in donors}) == len(donors)
    for rows in splits.values():
        assert all(abs(n / len(rows) - 1 / 8) < 0.005 for n in Counter(d["blood_group"] for d in rows).values())


def test_every_donor_is_possible_and_eligible(donors):
    for d in donors:
        assert 18 <= d["age"] <= 60 and d["weight_kg"] >= 50 and d["past_accepted"] <= d["past_requests"]
        if d["total_donations"] == 0:
            assert d["last_donation_date"] == "" and d["days_since_last_donation"] == -1
            continue
        days = (maker.SNAPSHOT - date.fromisoformat(d["last_donation_date"])).days
        assert days == d["days_since_last_donation"] >= maker.GAP_DAYS
        # First donation after turning 18, and at least 4 months between donations.
        assert d["months_since_first_donation"] <= (d["age"] - 18 + 1) * 12
        assert d["months_since_first_donation"] >= days / maker.MONTH_DAYS + (d["total_donations"] - 1) * 4 - 1


def test_training_files_have_no_personal_columns():
    with open(maker.OUT / "train.csv", newline="", encoding="utf-8") as f:
        assert not {"name", "phone_1", "phone_2"} & set(next(csv.reader(f)))
