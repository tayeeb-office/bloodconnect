"""Build the large, balanced, fully synthetic dataset for the ML model.

    python data/make_training_data.py            write data/training/
    python data/make_training_data.py --check    rebuild in memory and compare with the files

Why not use data/raw/bd_donor_pool_full.csv? It has only 911 donors, too many negative
blood groups, few donors over 35, more past donations for men, and label 0 for every
donor who is not eligible. A model can learn those accidents instead of willingness.

Here blood group, gender, age and area are spread evenly and are never used to make the
label. Every donor is eligible, because the CSP removes the others before the model is asked.
Same seed = same files. No row is a real person.
"""
import argparse
import csv
import io
import math
import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from astar.area_map import load_nodes  # noqa: E402
from engine.compatibility import BLOOD_GROUPS  # noqa: E402

SEED = 2026
SNAPSHOT = date(2026, 12, 1)
GAP_DAYS = 120
MONTH_DAYS = 30.4
DONORS_PER_CELL = 1250                      # 8 blood groups x 2 genders x 1250 = 20,000 donors
YES_SHARE = 0.5                             # average chance of label 1
SPLITS = {"train": 0.70, "validation": 0.15, "test": 0.15}
OUT = ROOT / "data" / "training"


def poisson(rng, mean):
    limit, count, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def donation_history(rng, age):
    """(total donations, days since the last one, months since the first one).

    The history fits the age: nobody gave blood before 18, and donations are 4+ months apart.
    """
    months_since_18 = (age - 18) * 12 + rng.randrange(12)
    days_since_last = GAP_DAYS + round(rng.gammavariate(2.0, 90))
    months_since_last = days_since_last / MONTH_DAYS
    total = poisson(rng, 2.5)
    if total == 0 or months_since_last > months_since_18:
        return 0, -1, 0
    total = min(total, 1 + int((months_since_18 - months_since_last) // 4))
    first = months_since_last + (total - 1) * rng.uniform(4, 9)
    return total, days_since_last, round(min(first, months_since_18))


def make_donor(rng, blood_group, gender, node_id):
    """One donor and the score behind the label. The score never uses group, gender, age or area."""
    age = rng.randint(18, 60)
    weight = max(50, min(105, round(rng.gauss(68, 9) if gender == "M" else rng.gauss(60, 7))))
    total, days, first = donation_history(rng, age)
    available = rng.choice(["any_day", "weekends", "weekdays"])
    preferred = rng.choice(["any_time", "morning", "evening", "night"])
    travel = rng.choice([3, 5, 10, 15, 25])
    unreachable = int(rng.random() < 0.15)
    second_phone = int(rng.random() < 0.5)

    # Hidden trait: how helpful this person is. It shapes past answers and the label, and is
    # not saved, so the label can never be predicted perfectly.
    trait = rng.gauss(0, 1)
    asked = poisson(rng, 4)
    accepted = sum(rng.random() < sigmoid(0.3 + 1.1 * trait - 1.5 * unreachable) for _ in range(asked))

    months_since_last = 24 if days < 0 else days / MONTH_DAYS
    score = (0.9 * trait + 0.35 * min(total, 8) - 0.06 * min(months_since_last, 36)
             - 1.6 * unreachable + 0.3 * second_phone
             + 0.25 * (available == "any_day") + 0.15 * (travel >= 10))
    return {
        "blood_group": blood_group, "gender": gender, "age": age, "weight_kg": weight, "node_id": node_id,
        "total_donations": total,
        "last_donation_date": "" if days < 0 else (SNAPSHOT - timedelta(days=days)).isoformat(),
        "days_since_last_donation": days, "months_since_first_donation": first,
        "available_days": available, "preferred_time": preferred, "max_travel_km": travel,
        "reported_unreachable": unreachable, "has_second_phone": second_phone,
        "past_requests": asked, "past_accepted": accepted,
        "response_rate": round(accepted / asked, 2) if asked else "",
    }, score


def base_level(scores):
    """The constant that makes the average chance of 'yes' equal to YES_SHARE."""
    low, high = -10.0, 10.0
    for _ in range(50):
        middle = (low + high) / 2
        if sum(sigmoid(middle + s) for s in scores) / len(scores) < YES_SHARE:
            low = middle
        else:
            high = middle
    return low


def build():
    """Return {split name: rows}."""
    rng = random.Random(f"{SEED}-training")
    nodes = [n["node_id"] for n in load_nodes()]
    people = [(group, gender) for group in BLOOD_GROUPS for gender in "FM" for _ in range(DONORS_PER_CELL)]
    areas = [nodes[i % len(nodes)] for i in range(len(people))]
    rng.shuffle(areas)

    donors = [make_donor(rng, group, gender, area) for (group, gender), area in zip(people, areas)]
    base = base_level([score for _, score in donors])
    cells = defaultdict(list)
    for row, score in donors:
        row["will_donate"] = int(rng.random() < sigmoid(base + score))
        cells[row["blood_group"], row["gender"], row["will_donate"]].append(row)

    # Split every (blood group, gender, label) cell the same way, so all three files look alike.
    splits = {name: [] for name in SPLITS}
    for rows in cells.values():
        rng.shuffle(rows)
        train_end = round(len(rows) * SPLITS["train"])
        validation_end = train_end + round(len(rows) * SPLITS["validation"])
        splits["train"] += rows[:train_end]
        splits["validation"] += rows[train_end:validation_end]
        splits["test"] += rows[validation_end:]

    number = 0
    for name, rows in splits.items():
        rng.shuffle(rows)
        for i, row in enumerate(rows):
            number += 1
            rows[i] = {"donor_id": f"S{number:05d}", **row}
    return splits


def to_csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare with the files, write nothing")
    args = parser.parse_args()

    same = True
    for name, rows in build().items():
        path, content = OUT / f"{name}.csv", to_csv(rows)
        if args.check:
            same = same and path.exists() and path.read_bytes() == content
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        yes = sum(row["will_donate"] for row in rows) / len(rows)
        print(f"{name:<11}{len(rows):>6} donors  will_donate = 1: {yes:.1%}")
    if args.check:
        print("Same as files on disk" if same else "Files on disk do not match the script")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
