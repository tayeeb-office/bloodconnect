"""Train and compare the willingness models, then save the one the matcher uses.

    python ml/train.py      writes ml/model.json and ml/report.md

Needs scikit-learn (pip install -r requirements.txt).
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score  # noqa: E402
from sklearn.model_selection import cross_val_score  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from ml.score import FEATURES, MODEL_FILE, features  # noqa: E402

SEED = 2026


def read(path, keep=lambda row: True):
    with open(path, newline="", encoding="utf-8") as f:
        rows = [row for row in csv.DictReader(f) if keep(row)]
    return [features(row) for row in rows], [int(row["will_donate"]) for row in rows]


def make_models():
    return {
        "Always no (baseline)": DummyClassifier(strategy="constant", constant=0),
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression()),
        "Random forest": RandomForestClassifier(n_estimators=200, min_samples_leaf=20, random_state=SEED, n_jobs=-1),
    }


def main():
    training = ROOT / "data" / "training"
    x_train, y_train = read(training / "train.csv")
    sets = {"validation": read(training / "validation.csv"), "test": read(training / "test.csv"),
            "old": read(ROOT / "data" / "raw" / "bd_donor_pool_full.csv", lambda row: row["eligible_now"] == "1")}

    lines, models = [], make_models()
    for name, model in models.items():
        cross = cross_val_score(model, x_train, y_train, cv=5, scoring="roc_auc").mean()
        model.fit(x_train, y_train)
        auc = {key: roc_auc_score(y, model.predict_proba(x)[:, 1]) for key, (x, y) in sets.items()}
        x, y = sets["test"]
        guess = model.predict(x)
        lines.append(f"| {name} | {cross:.3f} | {auc['validation']:.3f} | {auc['test']:.3f} | "
                     f"{accuracy_score(y, guess):.1%} | {precision_score(y, guess, zero_division=0):.1%} | "
                     f"{recall_score(y, guess):.1%} | {auc['old']:.3f} |")

    scaler, regression = models["Logistic regression"][0], models["Logistic regression"][1]
    weights = regression.coef_[0]
    MODEL_FILE.write_text(json.dumps({
        "model": "logistic regression", "features": list(FEATURES), "intercept": round(float(regression.intercept_[0]), 6),
        **{key: [round(float(v), 6) for v in values]
           for key, values in (("weights", weights), ("means", scaler.mean_), ("scales", scaler.scale_))},
    }, indent=2) + "\n", encoding="utf-8", newline="\n")

    strongest = sorted(zip(FEATURES, weights), key=lambda pair: -abs(pair[1]))
    report = "\n".join([
        "# ML model report", "", "Made by `python ml/train.py`. Do not edit by hand.", "",
        f"Trained on {len(x_train):,} synthetic donors, tested on {len(sets['test'][0]):,} others. "
        "Label: `will_donate`. ROC-AUC: 0.5 = guessing, 1.0 = perfect.", "",
        "| Model | ROC-AUC, 5-fold CV | ROC-AUC, validation | ROC-AUC, test | Accuracy | Precision | Recall "
        f"| ROC-AUC, {len(sets['old'][0])} eligible donors of the old list |",
        "|---|---|---|---|---|---|---|---|", *lines, "",
        "**Used in the matching: logistic regression.** It is small, easy to explain, and runs without scikit-learn.", "",
        "## What the model learned", "",
        "A positive weight raises the score. Weights are for scaled features, so their sizes can be compared.", "",
        "| Feature | Weight |", "|---|---|", *[f"| `{name}` | {weight:+.2f} |" for name, weight in strongest], "",
        "## Limits", "",
        "- The donors and the label are synthetic. The scores show that the method works, not how real donors behave.",
        "- The training data has about 50% yes on purpose. Use the score to rank donors, not as a real chance.",
        "- The old list has another age, gender and history mix, so it is a harder test.", ""])
    (ROOT / "ml" / "report.md").write_text(report, encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
