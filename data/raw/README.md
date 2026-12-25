# BloodConnect donor data

## Files
| File | What it is |
|---|---|
| `bd_donor_pool_anonymized.csv` | 911 donors: blood group, district, area and flags only. No names or phones. |
| `bd_donor_pool_demo.csv` | Same 911 donors with fake names and masked phones (for website demo). |
| `bd_donor_pool_full.csv` | **Main file.** Demo file + synthetic health, history, availability and the ML label `will_donate`. Use this for the CSP and the ML model. |
| `make_full_dataset.py` | Script that builds the full file from the demo file (fixed seed 2026, same output every run). |

Run: `python make_full_dataset.py bd_donor_pool_demo.csv bd_donor_pool_full.csv`

## Real vs synthetic columns (`bd_donor_pool_full.csv`)
**Real** (taken from a public volunteer blood donor list in Bangladesh; names and phone numbers removed):
- `blood_group`, `district`, `area`, `also_stays_in`, `reported_unreachable`
- whether the donor has a second phone (`phone_2` empty or not)

**Synthetic** (generated, not real people):
- `donor_id`, `name`, `gender`, `phone_1`, `phone_2` (masked like `017XX-XXX123`)
- `age`, `weight_kg`, `health_issue`, `health_eligible`
- `total_donations`, `last_donation_date`, `days_since_last_donation` (-1 = never donated), `months_since_first_donation`, `eligible_now` (healthy and at least 120 days since last donation)
- `available_days`, `preferred_time`, `max_travel_km`
- `past_requests`, `past_accepted`, `response_rate`
- `will_donate` (ML label: 1 = donor says yes to the next request within 30 days)

Snapshot date ("today" for the data): 2026-12-01.

## How the label is made
`will_donate` comes from a probability rule: more past donations, more recent activity, a second phone and flexible availability raise the chance. Being reported unreachable lowers it. A hidden "responsiveness" trait and 4% random label flips are added, so the label is not perfectly predictable. Donors who are not `eligible_now` always get 0.

Quick check (5-fold CV): logistic regression ROC-AUC ≈ 0.84, random forest ≈ 0.82; about 22% of donors have `will_donate = 1`.

## Known bias
Negative blood groups are over-represented (e.g. B- ≈ 10% vs ≈ 1-2% in the real population), because people with rare groups tend to join volunteer lists.

## Line for the report
> Donor location and blood group distribution come from a public volunteer donor list in Bangladesh (names and phone numbers removed). Names, phone numbers, health data, donation history, availability and the ML target label (`will_donate`) are synthetic, generated with a fixed random seed. ML results therefore show that the method works, not real-world accuracy.
