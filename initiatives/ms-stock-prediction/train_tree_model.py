"""Train a small decision tree as a beginner-friendly comparison model."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.tree import DecisionTreeClassifier, export_text

from train_model import FEATURES, OUTPUT_DIR, add_features, load_prices, make_dataset


def build_tree() -> DecisionTreeClassifier:
    # A depth of two keeps the tree small enough to inspect by hand.
    return DecisionTreeClassifier(
        max_depth=2,
        min_samples_leaf=30,
        random_state=42,
    )


def choose_threshold(x: pd.DataFrame, y: pd.Series) -> tuple[float, float]:
    """Choose the probability threshold using training data only."""
    probabilities: list[np.ndarray] = []
    actual: list[np.ndarray] = []
    for train_indices, validation_indices in TimeSeriesSplit(n_splits=5).split(x):
        fold_model = build_tree().fit(x.iloc[train_indices], y.iloc[train_indices])
        probabilities.append(fold_model.predict_proba(x.iloc[validation_indices])[:, 1])
        actual.append(y.iloc[validation_indices].to_numpy())

    validation_probabilities = np.concatenate(probabilities)
    validation_actual = np.concatenate(actual)
    candidates = np.arange(0.35, 0.76, 0.01)
    scored = [
        (
            balanced_accuracy_score(
                validation_actual, validation_probabilities >= threshold
            ),
            float(threshold),
        )
        for threshold in candidates
    ]
    best_score, best_threshold = max(scored)
    return best_threshold, float(best_score)


def main() -> None:
    feature_data = add_features(load_prices(refresh=False))
    data = make_dataset(feature_data)
    split = int(len(data) * 0.8)
    train, test = data.iloc[:split], data.iloc[split:]
    y_train = train["target_up"].astype(int)
    y_test = test["target_up"].astype(int)

    threshold, cv_balanced_accuracy = choose_threshold(train[FEATURES], y_train)
    evaluation_model = build_tree().fit(train[FEATURES], y_train)
    probabilities = evaluation_model.predict_proba(test[FEATURES])[:, 1]
    predictions = (probabilities >= threshold).astype(int)

    metrics = {
        "model": "decision tree",
        "features": FEATURES,
        "max_depth": 2,
        "minimum_samples_per_leaf": 30,
        "threshold_selected_on_training_folds": threshold,
        "training_cv_balanced_accuracy": cv_balanced_accuracy,
        "test_observations": len(test),
        "accuracy": accuracy_score(y_test, predictions),
        "balanced_accuracy": balanced_accuracy_score(y_test, predictions),
        "roc_auc": roc_auc_score(y_test, probabilities),
        "always_up_baseline_accuracy": accuracy_score(
            y_test, np.ones(len(y_test), dtype=int)
        ),
        "beats_baseline": bool(
            accuracy_score(y_test, predictions)
            > accuracy_score(y_test, np.ones(len(y_test), dtype=int))
        ),
        "confusion_matrix": confusion_matrix(y_test, predictions).tolist(),
        "classification_report": classification_report(
            y_test,
            predictions,
            target_names=["down", "up"],
            output_dict=True,
            zero_division=0,
        ),
    }

    OUTPUT_DIR.mkdir(exist_ok=True)
    joblib.dump(evaluation_model, OUTPUT_DIR / "tree_evaluation_model.joblib")
    (OUTPUT_DIR / "tree_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    (OUTPUT_DIR / "tree_rules.txt").write_text(
        export_text(evaluation_model, feature_names=FEATURES, decimals=4), encoding="utf-8"
    )

    linear_metrics_path = OUTPUT_DIR / "metrics.json"
    if linear_metrics_path.exists():
        linear_metrics = json.loads(linear_metrics_path.read_text(encoding="utf-8"))
        comparison = pd.DataFrame(
            [
                {
                    "model": "logistic regression",
                    "accuracy": linear_metrics["accuracy"],
                    "balanced_accuracy": linear_metrics["balanced_accuracy"],
                    "roc_auc": linear_metrics["roc_auc"],
                    "baseline_accuracy": linear_metrics["always_up_baseline_accuracy"],
                },
                {
                    "model": "decision tree",
                    "accuracy": metrics["accuracy"],
                    "balanced_accuracy": metrics["balanced_accuracy"],
                    "roc_auc": metrics["roc_auc"],
                    "baseline_accuracy": metrics["always_up_baseline_accuracy"],
                },
            ]
        )
        comparison.to_csv(OUTPUT_DIR / "model_comparison.csv", index=False)

    result = test[["date", "target_date", "adj_close"]].copy()
    result["actual_up"] = y_test.to_numpy()
    result["predicted_up"] = predictions
    result["probability_up"] = probabilities
    result.to_csv(OUTPUT_DIR / "tree_test_predictions.csv", index=False)

    # The deployable comparison model learns from all labelled observations.
    final_model = build_tree().fit(data[FEATURES], data["target_up"].astype(int))
    joblib.dump(
        {"model": final_model, "threshold": threshold, "features": FEATURES},
        OUTPUT_DIR / "tree_direction_model.joblib",
    )
    latest = feature_data.dropna(subset=FEATURES).tail(1)
    latest_probability = float(final_model.predict_proba(latest[FEATURES])[:, 1][0])
    latest_result = {
        "information_available_through": latest["date"].iloc[0].date().isoformat(),
        "threshold": threshold,
        "probability_up": latest_probability,
        "predicted_direction_next_trading_day": (
            "up" if latest_probability >= threshold else "down"
        ),
        "warning": "Experimental learning model; not a trading signal.",
    }
    (OUTPUT_DIR / "tree_latest_prediction.json").write_text(
        json.dumps(latest_result, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
