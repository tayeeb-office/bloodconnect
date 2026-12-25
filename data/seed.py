"""Build the small / medium / large / tight datasets. Same seed = same files, every run.

    python data/seed.py            write data/generated/
    python data/seed.py --check    rebuild in memory and compare with the files on disk

Donors come from data/raw/bd_donor_pool_full.csv. Hospitals and requests are synthetic.
"""
import argparse
import csv
import io
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from astar.area_map import build_area_map, load_nodes  # noqa: E402

SEED = 2026
SNAPSHOT = date(2026, 12, 1)      # "today" in the donor CSV
RAW = ROOT / "data" / "raw" / "bd_donor_pool_full.csv"
OUT = ROOT / "data" / "generated"

# donors=None means the whole pool, including donors outside Dhaka or with unknown area.
SIZES = {
    "small":  {"donors": 60,   "hospitals": 3,  "requests": 5,  "days": 2},
    "medium": {"donors": 300,  "hospitals": 6,  "requests": 25, "days": 4},
    "large":  {"donors": None, "hospitals": 10, "requests": 80, "days": 7},
    # Extra: too few donors for the requests, so plain backtracking gets stuck.
    "tight":  {"donors": 80,   "hospitals": 4,  "requests": 22, "days": 3},
}

# Demo hospitals: invented names placed on graph nodes, not real hospitals.
HOSPITAL_NODES = ["Dhanmondi", "Shahbag", "Mirpur 10", "Uttara", "Mohakhali",
                  "Motijheel", "Badda", "Mohammadpur", "Jatrabari", "Khilgaon"]

# Rough share of each group among patients (assumption, percent). Requests follow the
# population, not the donor list, because the list has too many negative donors.
GROUP_WEIGHTS = {"B+": 33, "O+": 30, "A+": 23, "AB+": 9, "B-": 1.5, "O-": 1.5, "A-": 1.3, "AB-": 0.7}
UNIT_WEIGHTS = {1: 45, 2: 35, 3: 15, 4: 5}
URGENCY_WEIGHTS = {"critical": 20, "urgent": 35, "normal": 45}


def pick(rng, weights):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def build(size):
    """Return {file name: rows} for one dataset."""
    config = SIZES[size]
    rng = random.Random(f"{SEED}-{size}")

    with open(RAW, newline="", encoding="utf-8") as f:
        pool = list(csv.DictReader(f))
    area_to_node = {(r["district"], r["area"]): r["node_id"] for r in build_area_map(pool)}
    for row in pool:
        row["node_id"] = area_to_node[(row["district"], row["area"])]

    if config["donors"] is None:
        donors = pool
    else:
        located = [row for row in pool if row["node_id"]]
        donors = sorted(rng.sample(located, config["donors"]), key=lambda r: r["donor_id"])

    node_id = {n["name"]: n["node_id"] for n in load_nodes()}
    hospitals = [
        {"hospital_id": f"H{i:02d}", "name": f"Demo Hospital {area}", "node_id": node_id[area]}
        for i, area in enumerate(HOSPITAL_NODES[:config["hospitals"]], 1)
    ]
    requests = [
        {
            "request_id": f"R{i:03d}",
            "hospital_id": rng.choice(hospitals)["hospital_id"],
            "blood_group": pick(rng, GROUP_WEIGHTS),
            "units": pick(rng, UNIT_WEIGHTS),
            "urgency": pick(rng, URGENCY_WEIGHTS),
            "needed_date": (SNAPSHOT + timedelta(days=rng.randrange(config["days"]))).isoformat(),
        }
        for i in range(1, config["requests"] + 1)
    ]
    return {"donors.csv": donors, "hospitals.csv": hospitals, "requests.csv": requests}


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
    for size in SIZES:
        files = build(size)
        for name, rows in files.items():
            path, content = OUT / size / name, to_csv(rows)
            if args.check:
                if not path.exists() or path.read_bytes() != content:
                    same = False
                    print(f"DIFFERENT: {size}/{name}")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        units = sum(r["units"] for r in files["requests.csv"])
        print(f"{size:<7} {len(files['donors.csv']):>4} donors  {len(files['hospitals.csv']):>3} hospitals "
              f"{len(files['requests.csv']):>3} requests  {units:>4} units")
    if args.check:
        print("Same as files on disk" if same else "Files on disk do not match the seed script")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
