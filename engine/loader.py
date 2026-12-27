"""Read a generated dataset folder into raw rows and engine objects."""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from engine.model import Donor, Hospital, Request
from ml.score import willingness

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "generated"


def read_rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_rows(size: str) -> tuple[list[dict], list[dict], list[dict]]:
    folder = DATA_DIR / size
    return tuple(read_rows(folder / f"{name}.csv") for name in ("donors", "hospitals", "requests"))


def to_donor(row: dict) -> Donor:
    last = row["last_donation_date"]
    return Donor(
        donor_id=row["donor_id"], name=row["name"], blood_group=row["blood_group"],
        health_eligible=row["health_eligible"] == "1",
        last_donation_date=date.fromisoformat(last) if last else None,
        available_days=row["available_days"], area=row["area"], node_id=row.get("node_id") or None,
        # The CSV datasets have no such column: seeded donors count as approved.
        approved=row.get("approval_status", "approved") == "approved",
        willingness=willingness(row),
    )


def to_hospital(row: dict) -> Hospital:
    return Hospital(row["hospital_id"], row["name"], row["node_id"])


def to_request(row: dict) -> Request:
    return Request(row["request_id"], row["hospital_id"], row["blood_group"], int(row["units"]),
                   row["urgency"], date.fromisoformat(row["needed_date"]))
