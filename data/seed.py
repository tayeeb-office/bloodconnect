"""Build all datasets (see SIZES). Same seed = same files, every run.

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
GAP_DAYS = 120
RAW = ROOT / "data" / "raw" / "bd_donor_pool_full.csv"
OUT = ROOT / "data" / "generated"

# donors=None means the whole pool, including donors outside Dhaka or with unknown area.
SIZES = {
    "small":  {"donors": 60,   "hospitals": 3,  "requests": 5,  "days": 2},
    "medium": {"donors": 300,  "hospitals": 6,  "requests": 25, "days": 4},
    "large":  {"donors": None, "hospitals": 10, "requests": 80, "days": 7},
    # Extra: too few donors for the requests, so plain backtracking gets stuck.
    "tight":  {"donors": 80,   "hospitals": 4,  "requests": 22, "days": 3},

    # Test cases for watching blocked rules and backtracks. "variant" was chosen by trying
    # several draws and keeping one that shows the case clearly.
    # A full match exists, found after a few backtracks.
    "low_backtrack":  {"donors": 30, "hospitals": 3, "requests": 8, "days": 2, "variant": 12},
    # A full match exists, found only after thousands of backtracks.
    "high_backtrack": {"donors": 30, "hospitals": 3, "requests": 6, "days": 2, "variant": 35},
    # Many patients with negative groups, few negative donors.
    "rare_blood":     {"donor_groups": {"O-": 4, "AB-": 2, "A-": 5, "B-": 5, "O+": 14, "A+": 14, "B+": 14, "AB+": 4},
                       "hospitals": 4, "requests": 12, "days": 3, "variant": 31,
                       "groups": {"O-": 25, "A-": 20, "B-": 20, "AB-": 15, "O+": 10, "A+": 5, "B+": 5}},
    # Every request is critical and needed on the same day.
    "critical_day":   {"donors": 70, "hospitals": 5, "requests": 16, "days": 1, "variant": 26,
                       "urgency": {"critical": 100}},
    # 60 of 80 donors gave blood in the last 120 days.
    "recent_donors":  {"donors": 80, "recent": 60, "hospitals": 4, "requests": 9, "days": 2, "variant": 4},
    # No O- or B- donor at all, so O- and B- patients can never be matched.
    "impossible":     {"donor_groups": {"A+": 18, "B+": 18, "O+": 18, "AB+": 6, "A-": 4},
                       "hospitals": 4, "requests": 14, "days": 2, "variant": 3,
                       "groups": {"O-": 15, "B-": 10, "A+": 25, "B+": 25, "O+": 20, "AB+": 5}},
}

# Optional keys in SIZES:
#   donor_groups  exact number of donors per blood group (then "donors" is not needed)
#   recent        how many of the donors gave blood in the last 120 days, so they are blocked
#   groups        request blood group weights, instead of GROUP_WEIGHTS
#   urgency       request urgency weights, instead of URGENCY_WEIGHTS
#   variant       picks another random draw with the same settings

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


def recently_donated(row):
    return 0 <= int(row["days_since_last_donation"]) < GAP_DAYS   # -1 = never donated


def choose_donors(rng, pool, config):
    """Pick real rows of the pool. No donor value is changed."""
    if "donor_groups" in config:
        chosen = []
        for group, count in config["donor_groups"].items():
            chosen += rng.sample([row for row in pool if row["blood_group"] == group], count)
        return chosen
    if "recent" in config:
        recent = [row for row in pool if recently_donated(row)]
        others = [row for row in pool if not recently_donated(row)]
        return rng.sample(recent, config["recent"]) + rng.sample(others, config["donors"] - config["recent"])
    return rng.sample(pool, config["donors"])


def build(size):
    """Return {file name: rows} for one dataset."""
    config = SIZES[size]
    rng = random.Random(f"{SEED}-{size}" + (f"-{config['variant']}" if "variant" in config else ""))

    with open(RAW, newline="", encoding="utf-8") as f:
        pool = list(csv.DictReader(f))
    area_to_node = {(r["district"], r["area"]): r["node_id"] for r in build_area_map(pool)}
    for row in pool:
        row["node_id"] = area_to_node[(row["district"], row["area"])]

    if config.get("donors", 0) is None:
        donors = pool
    else:
        located = [row for row in pool if row["node_id"]]
        donors = sorted(choose_donors(rng, located, config), key=lambda r: r["donor_id"])

    node_id = {n["name"]: n["node_id"] for n in load_nodes()}
    hospitals = [
        {"hospital_id": f"H{i:02d}", "name": f"Demo Hospital {area}", "node_id": node_id[area]}
        for i, area in enumerate(HOSPITAL_NODES[:config["hospitals"]], 1)
    ]
    requests = [
        {
            "request_id": f"R{i:03d}",
            "hospital_id": rng.choice(hospitals)["hospital_id"],
            "blood_group": pick(rng, config.get("groups", GROUP_WEIGHTS)),
            "units": pick(rng, UNIT_WEIGHTS),
            "urgency": pick(rng, config.get("urgency", URGENCY_WEIGHTS)),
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
        print(f"{size:<15} {len(files['donors.csv']):>4} donors  {len(files['hospitals.csv']):>3} hospitals "
              f"{len(files['requests.csv']):>3} requests  {units:>4} units")
    if args.check:
        print("Same as files on disk" if same else "Files on disk do not match the seed script")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
