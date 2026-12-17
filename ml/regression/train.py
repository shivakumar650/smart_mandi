"""Trains the unloading-time model and exports it to ONNX.

Pass --csv with the "Training data" export from the operator console to train on real unloads.
Without it the script generates labelled synthetic data, whose metrics say nothing about a real mandi.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from skl2onnx import to_onnx
from skl2onnx.common.data_types import FloatTensorType, StringTensorType
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from model import build_baseline, build_model
from preprocessing import CATEGORICAL, FEATURES, NUMERIC, TARGET, beats_baseline, clean_frame, training_data_error

# Minutes per quintal by crop group. Assumed for the demo, not measured at a mandi.
CROP_RATES = {"wheat": .11, "rice": .12, "maize": .11, "bajra": .11, "jowar": .11, "mustard": .10, "soybean": .10, "gram": .10,
              "cotton": .16, "sugarcane": .14, "tomato": .20, "onion": .14, "potato": .13, "cabbage": .20, "cauliflower": .20,
              "chilli": .20, "brinjal": .20, "peas": .20, "banana": .20, "mango": .20}


def synthetic(n=2000):
    rng = np.random.default_rng(42)
    crops = rng.choice(list(CROP_RATES), n)
    vtypes = rng.choice(["Tractor", "Truck", "Mini Truck"], n)
    qty = rng.uniform(5, 200, n)
    capacity = np.maximum(qty, rng.uniform(20, 300, n))
    quality = rng.choice(["Good", "Medium", "Poor", "Unclassified"], n)
    moisture = rng.choice([np.nan, 8., 12., 18.], n)
    rates = np.vectorize(CROP_RATES.get)(crops)
    vehicle_setup = np.select([vtypes == "Truck", vtypes == "Tractor"], [9., 6.], 5.)
    duration = np.maximum(6, vehicle_setup + qty * rates + np.where(quality == "Poor", 3, 0) + np.nan_to_num(moisture) * .08 + rng.normal(0, 2.5, n))
    return pd.DataFrame(dict(crop_type=crops, vehicle_type=vtypes, quality=quality, quantity=qty, vehicle_capacity=capacity, moisture=moisture,
                             waiting_vehicles=rng.integers(0, 20, n), available_bays=rng.integers(0, 6, n), bay_capacity=rng.uniform(30, 500, n), duration_minutes=duration))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--output", type=Path, default=Path("../../backend/app/ml_models"))
    args = parser.parse_args()

    source = "real_historical" if args.csv else "synthetic_demo"
    frame = pd.read_csv(args.csv) if args.csv else synthetic()
    missing = set(FEATURES + [TARGET]) - set(frame.columns)
    if missing:
        raise SystemExit(f"CSV missing columns: {', '.join(sorted(missing))}")
    frame = frame.dropna(subset=[TARGET])
    data_error = training_data_error(len(frame), source)
    if data_error:
        raise SystemExit(data_error)
    X, y = clean_frame(frame), pd.to_numeric(frame[TARGET], errors="raise")
    X[NUMERIC] = X[NUMERIC].astype(np.float32)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=.2, random_state=42)
    forest, baseline = build_model().fit(X_train, y_train), build_baseline().fit(X_train, y_train)

    def score(model):
        predicted = model.predict(X_test)
        return {"mae": round(mean_absolute_error(y_test, predicted), 3), "rmse": round(float(mean_squared_error(y_test, predicted) ** .5), 3), "r2": round(r2_score(y_test, predicted), 3)}

    forest_metrics, baseline_metrics = score(forest), score(baseline)
    if not beats_baseline(forest_metrics["mae"], baseline_metrics["mae"]):
        raise SystemExit(
            f"Random Forest MAE ({forest_metrics['mae']}) did not beat mean baseline "
            f"MAE ({baseline_metrics['mae']}); existing model files were not changed."
        )

    metrics = {"random_forest": forest_metrics, "mean_baseline": baseline_metrics, "test_rows": len(y_test),
               "note": "Synthetic data: these scores do not describe real-world accuracy." if source == "synthetic_demo" else "Measured on held-out real unloads."}
    inputs = [(name, StringTensorType([None, 1])) for name in CATEGORICAL] + [(name, FloatTensorType([None, 1])) for name in NUMERIC]
    onnx_model = to_onnx(forest, initial_types=inputs, target_opset={"": 17, "ai.onnx.ml": 3})
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "unloading_duration.onnx").write_bytes(onnx_model.SerializeToString())
    (args.output / "unloading_duration.json").write_text(json.dumps({"version": "rf-onnx-v2", "training_data_source": source, "metrics": metrics}, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
