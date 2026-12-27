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
python run_demo.py all        # compare all 10 datasets in one table
python run_demo.py all --csv results.csv   # also save the table for Excel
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
python data/seed.py           # all 10 datasets
python data/seed.py --check   # only compare, change nothing
```

## Datasets for watching violations and backtracks

Result of `python run_demo.py all`, plain backtracking with a limit of 200,000 steps:

| Dataset | What it shows | Matched | Steps | Backtracks | Blocked | Violations |
|---|---|---|---|---|---|---|
| `small` | normal case | 14 / 14 | 56 | 0 | 42 | 0 |
| `medium` | normal case | 52 / 52 | 333 | 0 | 281 | 0 |
| `large` | all 911 donors | 134 / 134 | 2,188 | 0 | 2,054 | 0 |
| `tight` | too few donors (27 is the most possible) | 26 / 39 | 200,000 | 13,503 | 186,474 | 0 |
| `low_backtrack` | full match after a few backtracks | 12 / 12 | 305 | 28 | 265 | 0 |
| `high_backtrack` | same size, but thousands of backtracks | 12 / 12 | 138,489 | 17,358 | 121,119 | 0 |
| `rare_blood` | many O-, A-, B-, AB- patients, few such donors | 11 / 21 | 45,526 | 12,716 | 32,810 | 0 |
| `critical_day` | every request is critical, all on one day. A full match exists but is not found in time | 27 / 28 | 200,000 | 12,388 | 187,585 | 0 |
| `recent_donors` | 60 of 80 donors gave blood in the last 120 days | 10 / 14 | 12,147 | 2,082 | 10,065 | 0 |
| `impossible` | no O- donor at all, so 5 units can never be matched | 17 / 22 | 87 | 0 | 70 | 0 |

- **Blocked:** rule violations the search tried and stopped (same donor twice on one day, or again within 120 days).
- **Violations:** broken rules in the final match, counted by the separate validator. This must always be 0.
- When no full match exists, plain backtracking keeps the best partial match it met. That is not always the largest one possible: in `rare_blood` 12 units are possible, but it kept 11.
- The random draw of the last six was chosen on purpose so that each one shows its case clearly. They are test cases, not a measure of how often this happens in real life.

`python run_demo.py <name>` also lists which rule blocked how many times and which units got the search stuck.

## ML training data

`data/training/` has 20,000 synthetic donors (train 70%, validation 15%, test 15%). Blood group, gender, age and area are spread evenly and are not used to make the label, so the model cannot learn a bias from them. Details: `data/training/README.md`.

```
python data/make_training_data.py     # rebuild, --check only compares
python ml/check_training_data.py      # trains two simple models and checks fairness
```

| Training donors | 100 | 500 | 2,000 | 13,999 |
|---|---|---|---|---|
| Logistic regression, test ROC-AUC | 0.715 | 0.741 | 0.755 | 0.756 |
| Random forest, test ROC-AUC | 0.696 | 0.726 | 0.742 | 0.747 |

0.5 is guessing and 1.0 is perfect. The final model is still a 50% stage task.

## Folders

| Folder | What is inside | Stage |
|---|---|---|
| `engine/` | CSP model, constraints, plain backtracking, validator | 20% done, 3 more algorithms at 50% |
| `donors/` | Volunteer registration, admin approval, donors added by the admin | Logic done, API at 50%, pages at 100% |
| `data/` | Raw donor file, seed script, generated datasets | Done |
| `astar/` | 60 Dhaka area nodes and area mapping | Nodes done, roads and A* at 50% |
| `notebooks/` | Donor data exploration | Done |
| `docs/` | Database schema, wireframes, tech stack notes | Done |
| `tests/` | 88 tests | Grows with the code |
| `ml/` | Training data check now, willingness model later | 50% |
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

The matching datasets are synthetic, except for blood group, area and district, which come from a public volunteer list with names and phone numbers removed. Hospitals and requests are invented. Details: `data/raw/README.md`. The ML training data is fully synthetic.
