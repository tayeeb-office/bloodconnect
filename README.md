# BloodConnect

Matches blood donors to hospital requests as a **Constraint Satisfaction Problem (CSP)**.
UIU Artificial Intelligence course project, Team MoonKnights.

**Status: 20% (Foundation).** The matcher runs in the terminal. New donors can register and be approved by an admin in code, but the web pages come later. There is no website, ML model or A* yet.

## Run it

You need Python 3.11 or newer. The matcher itself needs no extra packages.

```
python run_demo.py            # small dataset: 14 units
python run_demo.py medium     # 52 units
python run_demo.py large      # 134 units, all 911 donors
python run_demo.py tight      # too few donors: plain backtracking gets stuck
python run_registration_demo.py   # volunteer registers -> admin approves -> matched
```

The last lines show the status and `Validator  : 0 violations`.

For the tests and the notebook, install the packages once:

```
python -m venv .venv
.venv\Scripts\activate            (Windows)
source .venv/bin/activate         (Mac / Linux)
pip install -r requirements.txt

python -m pytest
jupyter notebook notebooks/donor_data_eda.ipynb
```

Rebuild the data (you get exactly the same files every time):

```
python astar/area_map.py      # area name -> graph node
python data/seed.py           # small / medium / large / tight datasets
python data/seed.py --check   # only compare, change nothing
```

## Folders

| Folder | What is inside | Stage |
|---|---|---|
| `engine/` | CSP model, constraints, plain backtracking, validator | 20% done, 3 more algorithms at 50% |
| `donors/` | Volunteer registration, admin approval, donors added by the admin | Logic done, API at 50%, pages at 100% |
| `data/` | Raw donor file, seed script, generated datasets | Done |
| `astar/` | 60 Dhaka area nodes and area mapping | Nodes done, roads and A* at 50% |
| `notebooks/` | Donor data exploration | Done |
| `docs/` | Database schema, wireframes, tech stack notes | Done |
| `tests/` | 63 tests | Grows with the code |
| `ml/` | Willingness model | 50% |
| `api/` | FastAPI backend | 50% |
| `web/` | Wireframes now, website later | 50% and 100% |

## How the CSP works

- **Variable:** one blood unit. A request for 3 units makes 3 variables (`engine/model.py`).
- **Domain:** the donors who pass every one-donor rule for that unit.
- **Constraints** (`engine/constraints.py`): donor approved by an admin, ABO/Rh compatibility, healthy, at least 120 days since the last donation, available on that day, and one assignment per donor per day. A donor matched on one day is also blocked for the next 120 days. Travel time is a ready hook that is switched off until A* exists.
- **Search** (`engine/backtracking.py`): give units a donor one by one, critical requests first. If a unit has no usable donor, go back and change an earlier choice.
- **Validator** (`engine/validator.py`): checks the finished match again with its own rules. It shares no rule code with the engine.

## How a donor gets in

1. A volunteer registers and is saved as **pending**. The matcher does not use them yet.
2. An admin **approves** or **rejects** the volunteer. Only approved donors can be matched.
3. An admin can also **add a donor directly**. That donor is approved at once.

Approval does not skip the other rules: health, the 120-day gap and the rest are still checked. Every step goes to `audit_log`.
The donors in the CSV datasets count as already approved. Code: `donors/registry.py`.

## Data

Synthetic, except for blood group, area and district, which come from a public volunteer list with names and phone numbers removed. Hospitals and requests are invented. Details: `data/raw/README.md`.
