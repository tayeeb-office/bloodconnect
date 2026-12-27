# ML model report

Made by `python ml/train.py`. Do not edit by hand.

Trained on 13,999 synthetic donors, tested on 3,002 others. Label: `will_donate`. ROC-AUC: 0.5 = guessing, 1.0 = perfect.

| Model | ROC-AUC, 5-fold CV | ROC-AUC, validation | ROC-AUC, test | Accuracy | Precision | Recall | ROC-AUC, 551 eligible donors of the old list |
|---|---|---|---|---|---|---|---|
| Always no (baseline) | 0.500 | 0.500 | 0.500 | 50.3% | 0.0% | 0.0% | 0.500 |
| Logistic regression | 0.746 | 0.744 | 0.757 | 69.2% | 68.0% | 72.1% | 0.686 |
| Random forest | 0.737 | 0.740 | 0.751 | 68.7% | 67.2% | 72.1% | 0.667 |

**Used in the matching: logistic regression.** It is small, easy to explain, and runs without scikit-learn.

## What the model learned

A positive weight raises the score. Weights are for scaled features, so their sizes can be compared.

| Feature | Weight |
|---|---|
| `total_donations` | +0.51 |
| `never_donated` | -0.43 |
| `past_accepted` | +0.36 |
| `reported_unreachable` | -0.34 |
| `response_rate` | +0.29 |
| `days_since_last_donation` | -0.26 |
| `past_requests` | -0.23 |
| `has_second_phone` | +0.11 |
| `available_any_day` | +0.08 |
| `max_travel_km` | +0.06 |

## Limits

- The donors and the label are synthetic. The scores show that the method works, not how real donors behave.
- The training data has about 50% yes on purpose. Use the score to rank donors, not as a real chance.
- The old list has another age, gender and history mix, so it is a harder test.
