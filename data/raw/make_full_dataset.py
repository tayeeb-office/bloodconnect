"""BloodConnect: build bd_donor_pool_full.csv from bd_donor_pool_demo.csv.

Real columns from the demo file are kept unchanged. Every other column is
synthetic, generated with a fixed seed so the output is the same on every run.

Usage:  python make_full_dataset.py bd_donor_pool_demo.csv bd_donor_pool_full.csv
"""
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEED = 2026
SNAPSHOT = date(2026, 12, 1)   # "today" for the dataset
GAP_DAYS = 120                 # BD rule of thumb: 4 months between whole-blood donations

rng = np.random.default_rng(SEED)
df = pd.read_csv(sys.argv[1], dtype=str, keep_default_na=False)
n = len(df)
male = (df["gender"] == "M").to_numpy()

# --- body / health -------------------------------------------------------
age = np.clip(np.round(rng.gamma(4.0, 2.2, n) + 18), 18, 58).astype(int)  # mostly 20-35
weight = np.where(male, rng.normal(66, 9, n), rng.normal(54, 7, n))
weight = np.clip(np.round(weight), 40, 105).astype(int)

issue = rng.choice(["none", "low_hemoglobin", "recent_illness", "on_medication"],
                   size=n, p=[0.86, 0.06, 0.05, 0.03])
health_eligible = ((weight >= 50) & (age >= 18) & (age <= 60) & (issue == "none")).astype(int)

# --- donation history ----------------------------------------------------
# Older donors and men have donated a bit more on average.
lam = 0.6 + (age - 18) * 0.12 + male * 0.8
total_donations = rng.poisson(lam)
never = total_donations == 0

days_since_last = np.where(never, -1, np.round(rng.gamma(2.0, 110, n) + 20)).astype(int)
last_donation_date = [
    "" if d < 0 else (SNAPSHOT - timedelta(days=int(d))).isoformat() for d in days_since_last
]
months_since_first = np.where(
    never, 0,
    np.maximum(np.round(days_since_last / 30.4), 0)
    + np.round(total_donations * rng.uniform(3, 9, n)),
).astype(int)

eligible_now = (health_eligible == 1) & ((never) | (days_since_last >= GAP_DAYS))

# --- availability --------------------------------------------------------
available_days = rng.choice(["any_day", "weekends", "weekdays"], n, p=[0.5, 0.3, 0.2])
preferred_time = rng.choice(["any_time", "morning", "evening", "night"], n, p=[0.45, 0.2, 0.28, 0.07])
max_travel_km = rng.choice([3, 5, 10, 15, 25], n, p=[0.15, 0.3, 0.3, 0.15, 0.1])

# --- past behaviour (hidden trait drives both history and label) ---------
unreachable = df["reported_unreachable"].astype(int).to_numpy()
has_alt = (df["phone_2"] != "").astype(int).to_numpy()
trait = rng.normal(0, 1, n)  # unobserved "how responsive is this person"

past_requests = rng.poisson(2.5, n)
p_yes = 1 / (1 + np.exp(-(0.3 + 1.1 * trait - 1.5 * unreachable)))
past_accepted = rng.binomial(past_requests, p_yes)
response_rate = np.where(past_requests > 0, past_accepted / np.maximum(past_requests, 1), np.nan)

# --- label: will this donor say yes to the next request (next 30 days)? --
recency_m = np.where(never, 24, days_since_last / 30.4)
logit = (
    -0.9
    + 0.9 * trait                       # hidden, so the label is not perfectly predictable
    + 0.35 * np.minimum(total_donations, 8)
    - 0.06 * np.minimum(recency_m, 36)
    - 1.6 * unreachable
    + 0.3 * has_alt
    + 0.25 * (available_days == "any_day")
    + 0.15 * (max_travel_km >= 10)
    - 0.02 * (age - 25)
)
p = 1 / (1 + np.exp(-logit))
will_donate = rng.binomial(1, p)
will_donate[~eligible_now] = 0          # cannot donate if not eligible right now
flip = rng.random(n) < 0.04             # label noise (forgot, travel, etc.)
will_donate[flip] = 1 - will_donate[flip]
will_donate[~eligible_now] = 0

out = df.copy()
out["age"] = age
out["weight_kg"] = weight
out["health_issue"] = issue
out["health_eligible"] = health_eligible
out["total_donations"] = total_donations
out["last_donation_date"] = last_donation_date
out["days_since_last_donation"] = days_since_last
out["months_since_first_donation"] = months_since_first
out["eligible_now"] = eligible_now.astype(int)
out["available_days"] = available_days
out["preferred_time"] = preferred_time
out["max_travel_km"] = max_travel_km
out["past_requests"] = past_requests
out["past_accepted"] = past_accepted
out["response_rate"] = np.round(response_rate, 2)
out["will_donate"] = will_donate
out.to_csv(sys.argv[2], index=False)
print(f"rows={n}  will_donate=1: {will_donate.mean():.1%}  eligible_now: {eligible_now.mean():.1%}")
