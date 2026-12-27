# ML training data

20,000 synthetic donors for the willingness model. No row is a real person, and there are no names or phone numbers.

| File | Donors | Use |
|---|---|---|
| `train.csv` | 13,999 | the model learns from this |
| `validation.csv` | 2,999 | choosing settings |
| `test.csv` | 3,002 | final score only, never for training |

Label: `will_donate` (1 = says yes to the next request). Rebuild: `python data/make_training_data.py`. Check: `python ml/check_training_data.py`.

## What was biased before and how it is fixed

| | `raw/bd_donor_pool_full.csv` | `training/` |
|---|---|---|
| Size | 911 donors | 20,000 donors |
| Blood group | A+ 230 but AB- only 20 | 2,500 of each |
| Gender | 72% men | 50% / 50% |
| Age | 4% are over 35 | 18 to 60, evenly |
| Area | about half unknown or outside Dhaka | all 60 nodes, evenly |
| Label | 22% yes | about 50% yes |
| Not eligible donors | always label 0, so the model learns eligibility | left out, the CSP removes them |
| Past donations | men were given more | same rule for everyone |

## How the label is made
More past donations, a recent donation, a second phone, any-day availability and longer travel raise the chance. Being unreachable lowers it. A hidden "helpful person" trait also counts, so the label cannot be predicted perfectly. Blood group, gender, age, weight and area are **not** in the rule.

One link remains: an 18 or 19 year old cannot have many past donations yet, so the youngest donors get a slightly lower score.

## Limits
- The patterns come from our own rule. A good score shows that the method works, not how real donors behave.
- The balance is for fair learning. It is not the real population: AB- is rare in real life, and 50% yes is not a real answer rate. The model's percentages should be used for ranking donors, not as real chances.
