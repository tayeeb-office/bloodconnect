"""Can a model learn from the training data, and does it treat every kind of donor the same?

    python ml/check_training_data.py

This is a check of the data. The final model, tuning and saving come at the 50% stage.
Needs pandas and scikit-learn (pip install -r requirements.txt).
"""
import sys
from pathlib import Path

import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DATA = Path(__file__).resolve().parent.parent / "data"

# Blood group, gender, age, weight and area are left out on purpose: they are only used to check for bias.
NUMBERS = ["total_donations", "days_since_last_donation", "never_donated", "months_since_first_donation",
           "max_travel_km", "reported_unreachable", "has_second_phone", "past_requests", "past_accepted",
           "response_rate"]
WORDS = ["available_days", "preferred_time"]
SIZES = (100, 500, 2000, None)      # None = the whole file


def prepare(df):
    df = df.copy()
    df["never_donated"] = (df["total_donations"] == 0).astype(int)
    df["response_rate"] = df["response_rate"].fillna(0.5)     # never asked = unknown
    df["age_band"] = pd.cut(df["age"], [17, 25, 35, 45, 60], labels=["18-25", "26-35", "36-45", "46-60"])
    return df


def load(split):
    return prepare(pd.read_csv(DATA / "training" / f"{split}.csv"))


def load_old_eligible():
    """The 911-donor list, without the donors that the CSP removes anyway."""
    df = pd.read_csv(DATA / "raw" / "bd_donor_pool_full.csv", dtype={"phone_2": str})
    df["has_second_phone"] = df["phone_2"].notna().astype(int)
    return prepare(df[df["eligible_now"] == 1])


def make_models():
    def columns():
        return make_column_transformer((StandardScaler(), NUMBERS), (OneHotEncoder(), WORDS))
    return {
        "Logistic regression": make_pipeline(columns(), LogisticRegression(max_iter=1000)),
        "Random forest": make_pipeline(columns(), RandomForestClassifier(
            n_estimators=200, min_samples_leaf=10, random_state=2026, n_jobs=-1)),
    }


def chance(model, df):
    return model.predict_proba(df[NUMBERS + WORDS])[:, 1]


def main():
    train, test, old = load("train"), load("test"), load_old_eligible()
    print(f"Train {len(train)} donors, test {len(test)} donors. ROC-AUC: 0.5 = guessing, 1.0 = perfect.\n")

    print("1. Does more data help? (ROC-AUC on the test file)")
    print(f"{'Training donors':<22}" + "".join(f"{size or len(train):>9}" for size in SIZES))
    fitted = {}
    for name in make_models():
        line = f"{name:<22}"
        for size in SIZES:
            model = make_models()[name].fit(train[:size][NUMBERS + WORDS], train[:size]["will_donate"])
            line += f"{roc_auc_score(test['will_donate'], chance(model, test)):>9.3f}"
        fitted[name] = model
        print(line)

    print("\n2. Final result")
    for name, model in fitted.items():
        p = chance(model, test)
        print(f"{name:<22}accuracy {accuracy_score(test['will_donate'], p >= 0.5):.1%} (guessing 50%), "
              f"ROC-AUC on the old {len(old)} eligible donors {roc_auc_score(old['will_donate'], chance(model, old)):.3f}")

    print("\n3. Is it fair? Logistic regression on the test file, per kind of donor")
    test["chance"] = chance(fitted["Logistic regression"], test)
    print(f"{'Donors':<22}{'Count':>7}{'Really yes':>12}{'Model says':>12}{'ROC-AUC':>9}")
    for column in ("blood_group", "gender", "age_band"):
        for value, part in test.groupby(column, observed=True):
            print(f"{column + ' ' + str(value):<22}{len(part):>7}{part['will_donate'].mean():>12.1%}"
                  f"{part['chance'].mean():>12.1%}{roc_auc_score(part['will_donate'], part['chance']):>9.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
