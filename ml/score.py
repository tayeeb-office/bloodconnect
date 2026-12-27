"""Willingness score: the chance (0 to 1) that a donor says yes, from the trained model.

The model is a logistic regression saved as plain numbers in ml/model.json, so the engine and
the API do not need scikit-learn. ml/train.py makes that file.
Use the score to RANK donors. It learned from balanced synthetic data, so it is not a real-life chance.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

MODEL_FILE = Path(__file__).resolve().parent / "model.json"

# Blood group, gender, age, weight and area are left out on purpose, so the score cannot favour them.
FEATURES = ("total_donations", "never_donated", "days_since_last_donation", "available_any_day", "max_travel_km",
            "reported_unreachable", "has_second_phone", "past_requests", "past_accepted", "response_rate")


def features(row: dict) -> list[float]:
    """The model's numbers for one donor row (from a CSV file or the database)."""
    total, asked, accepted = (int(row[name]) for name in ("total_donations", "past_requests", "past_accepted"))
    second_phone = row["has_second_phone"] if "has_second_phone" in row else bool(row["phone_2"])
    return [
        total,
        int(total == 0),
        0 if total == 0 else int(row["days_since_last_donation"]),
        int(row["available_days"] == "any_day"),
        int(row["max_travel_km"]),
        int(row["reported_unreachable"]),
        int(second_phone),
        asked,
        accepted,
        accepted / asked if asked else 0.5,      # never asked = unknown, so in the middle
    ]


@lru_cache(maxsize=1)
def _model() -> dict:
    model = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    if tuple(model["features"]) != FEATURES:
        raise RuntimeError("ml/model.json is older than ml/score.py: run python ml/train.py")
    return model


def willingness(row: dict) -> float:
    model = _model()
    total = model["intercept"] + sum(
        weight * (value - mean) / scale
        for weight, value, mean, scale in zip(model["weights"], features(row), model["means"], model["scales"]))
    return round(1 / (1 + math.exp(-total)), 4)
