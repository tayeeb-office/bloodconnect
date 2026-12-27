# ML willingness model

| File | What it is |
|---|---|
| `train.py` | Trains logistic regression and random forest on `data/training/`, writes `model.json` and `report.md` |
| `score.py` | Gives each donor a willingness score from `model.json`, without scikit-learn |
| `check_training_data.py` | Checks the training data for bias |

Read the findings at the end of `notebooks/donor_data_eda.ipynb` first.
