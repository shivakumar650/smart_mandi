"""Feature contract shared by training and inference."""
import pandas as pd

CATEGORICAL = ["crop_type", "vehicle_type", "quality"]
NUMERIC = ["quantity", "vehicle_capacity", "moisture", "waiting_vehicles", "available_bays", "bay_capacity"]
FEATURES = CATEGORICAL + NUMERIC
TARGET = "duration_minutes"
MIN_REAL_TRAINING_ROWS = 30


def beats_baseline(candidate_mae: float, baseline_mae: float) -> bool:
    return candidate_mae < baseline_mae


def training_data_error(row_count: int, source: str) -> str | None:
    if source == "real_historical" and row_count < MIN_REAL_TRAINING_ROWS:
        return (
            f"Real training CSV has {row_count} labeled unloads; at least "
            f"{MIN_REAL_TRAINING_ROWS} are required."
        )
    return None


def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    for col in CATEGORICAL:
        if col not in result: result[col] = "unknown"
        result[col] = result[col].fillna("unknown").astype(str)
    for col in NUMERIC:
        if col not in result: result[col] = None
        result[col] = pd.to_numeric(result[col], errors="coerce")
    return result[FEATURES]
