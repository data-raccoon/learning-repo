"""Train a leakage-aware linear classifier for MSFT's next-day direction."""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs"
CSV_PATH = DATA_DIR / "msft_daily.csv"
RAW_JSON_PATH = DATA_DIR / "msft_yahoo.json"

WINDOW_DAYS = (7, 90)
FEATURES = ["trend_7d", "volatility_7d", "trend_90d", "volatility_90d"]


def utc_timestamp(day: date) -> int:
    return int(datetime.combine(day, time.min, timezone.utc).timestamp())


def download_yahoo_chart(start: date, end: date) -> dict:
    """Download daily Yahoo chart data. `end` is inclusive."""
    params = urlencode(
        {
            "period1": utc_timestamp(start),
            "period2": utc_timestamp(end + timedelta(days=1)),
            "interval": "1d",
            "events": "history",
            "includeAdjustedClose": "true",
        }
    )
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/MSFT?{params}"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("chart", {}).get("error"):
        raise RuntimeError(f"Yahoo Finance error: {payload['chart']['error']}")
    return payload


def chart_to_frame(payload: dict) -> pd.DataFrame:
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    adjusted = result["indicators"]["adjclose"][0]["adjclose"]
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(result["timestamp"], unit="s", utc=True)
            .tz_convert("America/New_York")
            .date,
            "open": quote["open"],
            "high": quote["high"],
            "low": quote["low"],
            "close": quote["close"],
            "adj_close": adjusted,
            "volume": quote["volume"],
        }
    )
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.dropna().drop_duplicates("date").sort_values("date")
    if frame.empty or not frame["date"].is_monotonic_increasing:
        raise ValueError("Invalid or unsorted price data")
    return frame


def load_prices(refresh: bool) -> pd.DataFrame:
    DATA_DIR.mkdir(exist_ok=True)
    if refresh or not CSV_PATH.exists():
        if RAW_JSON_PATH.exists() and not refresh:
            payload = json.loads(RAW_JSON_PATH.read_text(encoding="utf-8"))
        else:
            end = date.today()
            start = end - timedelta(days=3 * 365)
            payload = download_yahoo_chart(start, end)
            RAW_JSON_PATH.write_text(json.dumps(payload), encoding="utf-8")
        prices = chart_to_frame(payload)
        prices.to_csv(CSV_PATH, index=False, date_format="%Y-%m-%d")
    else:
        prices = pd.read_csv(CSV_PATH, parse_dates=["date"])
    required = {"date", "open", "high", "low", "close", "adj_close", "volume"}
    if missing := required.difference(prices.columns):
        raise ValueError(f"Missing columns: {sorted(missing)}")
    return prices.sort_values("date").reset_index(drop=True)


def add_features(prices: pd.DataFrame) -> pd.DataFrame:
    data = prices.copy()
    close = data["adj_close"]
    daily_return = close.pct_change()

    # Two simple ideas (trend and volatility), viewed over a short and a
    # medium-term window. No future value enters these calculations.
    for days in WINDOW_DAYS:
        data[f"trend_{days}d"] = close.pct_change(days)
        data[f"volatility_{days}d"] = daily_return.rolling(days).std()

    return data


def make_dataset(feature_data: pd.DataFrame) -> pd.DataFrame:
    data = feature_data.copy()
    close = data["adj_close"]

    next_close = close.shift(-1)
    data["target_up"] = np.where(next_close.notna(), (next_close > close).astype(int), np.nan)
    data["target_date"] = data["date"].shift(-1)
    return data.dropna(subset=FEATURES + ["target_up", "target_date"]).reset_index(drop=True)


def build_model() -> Pipeline:
    return Pipeline(
        [
            ("scale", StandardScaler()),
            ("classifier", LogisticRegression(max_iter=2_000, random_state=42)),
        ]
    )


def train_and_evaluate(
    data: pd.DataFrame, latest_features: pd.DataFrame, test_fraction: float = 0.2
) -> dict:
    split = int(len(data) * (1 - test_fraction))
    if split < 100 or len(data) - split < 30:
        raise ValueError("Not enough observations for the requested chronological split")

    train, test = data.iloc[:split], data.iloc[split:]
    model = build_model()
    model.fit(train[FEATURES], train["target_up"].astype(int))
    probabilities = model.predict_proba(test[FEATURES])[:, 1]
    predictions = (probabilities >= 0.5).astype(int)
    truth = test["target_up"].astype(int).to_numpy()
    baseline = np.ones_like(truth)

    report = classification_report(
        truth, predictions, target_names=["down", "up"], output_dict=True, zero_division=0
    )
    metrics = {
        "symbol": "MSFT",
        "target": "next trading day's adjusted close is higher",
        "data_start": data["date"].min().date().isoformat(),
        "data_end": data["target_date"].max().date().isoformat(),
        "observations": len(data),
        "train_observations": len(train),
        "test_observations": len(test),
        "train_end": train["target_date"].max().date().isoformat(),
        "test_start": test["target_date"].min().date().isoformat(),
        "accuracy": accuracy_score(truth, predictions),
        "balanced_accuracy": balanced_accuracy_score(truth, predictions),
        "roc_auc": roc_auc_score(truth, probabilities),
        "always_up_baseline_accuracy": accuracy_score(truth, baseline),
        "confusion_matrix": confusion_matrix(truth, predictions).tolist(),
        "classification_report": report,
    }

    OUTPUT_DIR.mkdir(exist_ok=True)
    joblib.dump(model, OUTPUT_DIR / "evaluation_model.joblib")
    (OUTPUT_DIR / "metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )

    predictions_frame = test[["date", "target_date", "adj_close"]].copy()
    predictions_frame["actual_up"] = truth
    predictions_frame["predicted_up"] = predictions
    predictions_frame["probability_up"] = probabilities
    predictions_frame.to_csv(OUTPUT_DIR / "test_predictions.csv", index=False)

    final_model = build_model()
    final_model.fit(data[FEATURES], data["target_up"].astype(int))
    joblib.dump(final_model, OUTPUT_DIR / "msft_direction_model.joblib")
    latest_probability = float(final_model.predict_proba(latest_features[FEATURES])[:, 1][0])
    latest_prediction = {
        "information_available_through": latest_features["date"].iloc[0].date().isoformat(),
        "predicted_direction_next_trading_day": (
            "up" if latest_probability >= 0.5 else "down"
        ),
        "probability_up": latest_probability,
        "warning": "Experimental model; holdout performance is reported in metrics.json.",
    }
    (OUTPUT_DIR / "latest_prediction.json").write_text(
        json.dumps(latest_prediction, indent=2), encoding="utf-8"
    )

    coefficients = pd.DataFrame(
        {
            "feature": FEATURES,
            "standardized_coefficient": final_model.named_steps["classifier"].coef_[0],
        }
    ).sort_values("standardized_coefficient", ascending=False)
    coefficients.to_csv(OUTPUT_DIR / "coefficients.csv", index=False)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="Download a fresh 3-year window")
    args = parser.parse_args()
    prices = load_prices(args.refresh)
    feature_data = add_features(prices)
    data = make_dataset(feature_data)
    latest_features = feature_data.dropna(subset=FEATURES).tail(1)
    metrics = train_and_evaluate(data, latest_features)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
