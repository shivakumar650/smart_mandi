"""Predicts unloading minutes from an ONNX model, with a catalog-based estimate if it is missing."""
import json
import logging
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.core.crops import get_crop

logger = logging.getLogger(__name__)

CATEGORICAL = ["crop_type", "vehicle_type", "quality"]
NUMERIC = ["quantity", "vehicle_capacity", "moisture", "waiting_vehicles", "available_bays", "bay_capacity"]

_session = None
_card = None


def load_model():
    global _session, _card
    if _session is not None:
        return _session, _card
    model_path = Path(settings.model_dir) / "unloading_duration.onnx"
    card_path = model_path.with_suffix(".json")
    if not model_path.is_file() or not card_path.is_file():
        return None, None
    try:
        import onnxruntime as ort

        _session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        _card = json.loads(card_path.read_text())
    except Exception:
        logger.exception("Duration model could not be loaded")
        return None, None
    return _session, _card


def catalog_estimate(features: dict) -> float:
    return max(8.0, 6 + float(features["quantity"]) * get_crop(features.get("crop_type")).minutes_per_quintal)


def predict_duration(features: dict) -> dict:
    session, card = load_model()
    if session is not None:
        try:
            inputs = {name: np.array([[str(features.get(name) or "unknown")]], dtype=object) for name in CATEGORICAL}
            for name in NUMERIC:
                value = features.get(name)
                inputs[name] = np.array([[float(value) if value is not None else np.nan]], dtype=np.float32)
            duration = float(session.run(None, inputs)[0].ravel()[0])
            return {"predicted_duration": round(max(duration, 4), 2), "model_version": card["version"],
                    "training_data_source": card["training_data_source"]}
        except Exception:
            logger.exception("Duration model inference failed; using the catalog estimate")
    return {"predicted_duration": round(catalog_estimate(features), 2), "model_version": "catalog_estimate_v1",
            "training_data_source": "catalog_estimate"}
