# BloodConnect

Matches blood donors to hospital requests as a **Constraint Satisfaction Problem (CSP)**.
UIU Artificial Intelligence course project, Team MoonKnights.

**Status: 50% (Core AI works).** A hospital can log in on the website, post a request and get donors. The match uses all three AI parts: CSP, A* travel time and an ML willingness score. The donor and admin pages, accept / decline and the online version come at 100%.

## Run it

You need Python 3.11 or newer. On Windows use `py` if `python` does not work.

**Website** (install the packages once, then start it):

```
pip install fastapi uvicorn
python run_web.py
```

Open http://127.0.0.1:8000 and log in with `hospital1@demo.test` / `demo1234`. The API test page is http://127.0.0.1:8000/docs. For the admin steps, log in there as `admin@demo.test` / `demo1234`. These logins are only for the demo on your own laptop.

**Terminal** (no extra packages):

```
python run_demo.py            # small dataset: 14 units
python run_demo.py medium     # 52 units
python run_demo.py large      # 134 units, all 911 donors
python run_demo.py tight      # too few donors: some units stay empty
python run_demo.py all        # compare all 10 datasets in one table
python run_demo.py all --csv results.csv   # also save the table for Excel
python run_demo.py tight --algorithm ac3_mrv      # choose the algorithm
python run_demo.py small --algorithm ac3_mrv --smart   # with A* travel time and ML score
python benchmark.py           # all 4 algorithms on all datasets, about one minute
python astar/route.py Uttara Dhanmondi    # A* route, compared with Dijkstra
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
python ml/train.py            # train the ML model again
```

## Datasets for watching violations and backtracks

Result of `python run_demo.py all`, plain backtracking. The first try stops after 200,000 steps, then units are added one by one:

| Dataset | What it shows | Matched | Steps | Backtracks | Blocked | Violations |
|---|---|---|---|---|---|---|
| `small` | normal case | 14 / 14 | 56 | 0 | 42 | 0 |
| `medium` | normal case | 52 / 52 | 333 | 0 | 281 | 0 |
| `large` | all 911 donors | 134 / 134 | 2,188 | 0 | 2,054 | 0 |
| `tight` | too few donors (27 is the most possible) | 27 / 39 | 225,535 | 14,829 | 209,983 | 0 |
| `low_backtrack` | full match after a few backtracks | 12 / 12 | 305 | 28 | 265 | 0 |
| `high_backtrack` | same size, but thousands of backtracks | 12 / 12 | 138,489 | 17,358 | 121,119 | 0 |
| `rare_blood` | many O-, A-, B-, AB- patients, few such donors | 12 / 21 | 63,666 | 17,638 | 45,881 | 0 |
| `critical_day` | every request is critical, all on one day. A full match exists but is not found in time | 27 / 28 | 207,203 | 12,757 | 194,022 | 0 |
| `recent_donors` | 60 of 80 donors gave blood in the last 120 days | 10 / 14 | 20,247 | 3,533 | 16,623 | 0 |
| `impossible` | no O- donor at all, so 5 units can never be matched | 17 / 22 | 87 | 0 | 70 | 0 |

- **Blocked:** rule violations the search tried and stopped (same donor twice on one day, or again within 120 days).
- **Violations:** broken rules in the final match, counted by the separate validator. This must always be 0.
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

0.5 is guessing and 1.0 is perfect. The final model and its scores are in `ml/report.md`.

## Folders

| Folder | What is inside | Next (100%) |
|---|---|---|
| `engine/` | CSP model, constraints, 4 algorithms, matcher, validator | |
| `astar/` | 60 Dhaka areas, roads, A* and Dijkstra | |
| `ml/` | Training, saved model, report, score | |
| `api/` | FastAPI: login, requests, matching, donor approval | accept / decline, notifications, PostgreSQL |
| `web/` | Login page and hospital page | donor, admin, registration and comparison pages |
| `donors/` | Volunteer registration, admin approval, donors added by the admin | |
| `data/` | Raw donor file, generated datasets, ML training data | |
| `results/` | Benchmark CSV files | |
| `docs/` | Database schema, wireframes, tech stack notes | |
| `notebooks/` | Donor data exploration | |
| `tests/` | 158 tests | |

## How the CSP works

- **Variable:** one blood unit. A request for 3 units makes 3 variables (`engine/model.py`).
- **Domain:** the donors who pass every one-donor rule for that unit.
- **Hard constraints** (`engine/constraints.py`): donor approved by an admin, ABO/Rh compatibility, healthy, at least 120 days since the last donation, not promised to another request, available on that day, one assignment per donor per day, and travel time of at most 60 minutes. A donor matched on one day is also blocked for the next 120 days.
- **Soft preference** (`engine/smart.py`): donors with a high willingness score (70%) and a short trip (30%) are tried first.
- **Search** (`engine/backtracking.py`): four algorithms with the same interface, see below.
- **Too few donors** (`engine/matcher.py`): units are added one by one, critical first. A unit that does not fit stays empty, and the rest is still matched.
- **Validator** (`engine/validator.py`): checks the finished match again with its own rules. It shares no rule code with the engine.

### The four algorithms

| Name | Idea |
|---|---|
| `backtracking` | Give units a donor one by one, critical first. If a unit has no usable donor, go back and change an earlier choice. |
| `forward_checking` | After each choice, remove that donor from the other units. If a unit has nobody left, go back at once. |
| `ac3` | Like forward checking, and it goes on: when a unit has only one donor left, that donor is removed from the others too. |
| `ac3_mrv` | AC-3, and always continue with the unit that has the fewest donors left. The website uses this one. |

Result of `python benchmark.py` (matched units, backtracks, runtime on our test computer). Every run has 0 violations.

| Dataset | `backtracking` | `forward_checking` | `ac3` | `ac3_mrv` |
|---|---|---|---|---|
| `small` | 14 / 14, 0 back, < 1 ms | 14 / 14, 0 back, < 1 ms | 14 / 14, 0 back, < 1 ms | 14 / 14, 0 back, < 1 ms |
| `medium` | 52 / 52, 0 back, < 1 ms | 52 / 52, 0 back, 1 ms | 52 / 52, 0 back, 2 ms | 52 / 52, 0 back, 3 ms |
| `large` | 134 / 134, 0 back, 3 ms | 134 / 134, 0 back, 10 ms | 134 / 134, 0 back, 10 ms | 134 / 134, 0 back, 18 ms |
| `tight` | 27 / 39, 14,829 back, 163 ms | 27 / 39, 223,702 back, 4.6 s | 27 / 39, 223,702 back, 12.3 s | 27 / 39, 223,786 back, 22.4 s |
| `low_backtrack` | 12 / 12, 28 back, < 1 ms | 12 / 12, 28 back, < 1 ms | 12 / 12, 4 back, < 1 ms | 12 / 12, 0 back, < 1 ms |
| `high_backtrack` | 12 / 12, 17,358 back, 107 ms | 12 / 12, 17,358 back, 159 ms | 12 / 12, 11,958 back, 171 ms | 12 / 12, 0 back, < 1 ms |
| `rare_blood` | 12 / 21, 17,638 back, 63 ms | 12 / 21, 24,385 back, 168 ms | 12 / 21, 7,100 back, 148 ms | 12 / 21, 384 back, 8 ms |
| `critical_day` | 27 / 28, 12,757 back, 127 ms | 26 / 28, 204,108 back, 2.5 s | 27 / 28, 203,738 back, 4.7 s | 28 / 28, 0 back, < 1 ms |
| `recent_donors` | 10 / 14, 3,533 back, 18 ms | 10 / 14, 3,192 back, 28 ms | 10 / 14, 2,034 back, 30 ms | 10 / 14, 1,497 back, 19 ms |
| `impossible` | 17 / 22, 0 back, < 1 ms | 17 / 22, 0 back, < 1 ms | 17 / 22, 0 back, < 1 ms | 17 / 22, 0 back, < 1 ms |

- **Hard but possible** (`high_backtrack`, `critical_day`): AC-3 + MRV finds the full match with 0 backtracks.
- **Easy** (`small`, `medium`, `large`): nobody goes back, so plain backtracking is the fastest. Looking ahead costs time.
- **Too few donors** (`tight`): all four match 27, and 27 is the most possible. A better algorithm cannot create donors, and there it is even slower.

`results/benchmark_smart.csv` has the same runs with the travel limit and the ML score.

## A* and ML

- **A\*** (`astar/route.py`): 60 areas and 96 roads. The straight line at top speed is the heuristic. On all 1,770 pairs of areas it finds the same time as Dijkstra and opens 39% fewer nodes. The roads and speeds are our own estimates, so the minutes are rough.
- **ML** (`ml/report.md`): logistic regression has a test ROC-AUC of 0.757 and random forest 0.751 (0.5 = guessing). The label is synthetic, so this shows that the method works, not real-life accuracy.
- Donors with an unknown area cannot be matched on the website, because their travel time is not known. That is 447 of the 911.

## How a donor gets in

1. A volunteer registers and is saved as **pending**. The matcher does not use them yet.
2. An admin **approves** or **rejects** the volunteer. Only approved donors can be matched.
3. An admin can also **add a donor directly**. That donor is approved at once.

Approval does not skip the other rules: health, the 120-day gap and the rest are still checked. Every step goes to `audit_log`.
The donors in the CSV datasets count as already approved. Code: `donors/registry.py`.

## Data

The matching datasets are synthetic, except for blood group, area and district, which come from a public volunteer list with names and phone numbers removed. Hospitals and requests are invented. Details: `data/raw/README.md`. The ML training data is fully synthetic.
