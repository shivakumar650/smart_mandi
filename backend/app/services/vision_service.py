"""Crop identification and wheat-seed grading, served through ONNX Runtime so it fits in a serverless function."""
import json
import logging
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.core.config import settings

logger = logging.getLogger(__name__)

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
INPUT_SIZE = 224
TOO_DARK = 40
TOO_BRIGHT = 235
TOO_BLURRY = 25

_session = None
_card = None


def softmax(values: np.ndarray) -> np.ndarray:
    shifted = values - values.max()
    exponent = np.exp(shifted)
    return exponent / exponent.sum()


def load_model():
    """Returns (session, model card), or (None, None) when the model files are not installed."""
    global _session, _card
    if _session is not None:
        return _session, _card
    model_path = Path(settings.model_dir) / "mandi_vision.onnx"
    card_path = model_path.with_suffix(".json")
    if not model_path.is_file() or not card_path.is_file():
        logger.warning("Vision model not found at %s", model_path)
        return None, None
    try:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        _session = ort.InferenceSession(str(model_path), sess_options=options, providers=["CPUExecutionProvider"])
        _card = json.loads(card_path.read_text())
    except Exception:
        logger.exception("Vision model could not be loaded")
        return None, None
    return _session, _card


def prepare(image: Image.Image) -> np.ndarray:
    fitted = ImageOps.fit(image, (INPUT_SIZE, INPUT_SIZE), Image.Resampling.BILINEAR)
    pixels = np.asarray(fitted, dtype=np.float32) / 255
    return ((pixels - MEAN) / STD).transpose(2, 0, 1)[None, ...].astype(np.float32)


def photo_issues(image: Image.Image) -> list[str]:
    gray = np.asarray(ImageOps.fit(image.convert("L"), (256, 256), Image.Resampling.BILINEAR), dtype=np.float32)
    brightness = float(gray.mean())
    laplacian = gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:] - 4 * gray[1:-1, 1:-1]
    issues = []
    if brightness < TOO_DARK:
        issues.append("too_dark")
    elif brightness > TOO_BRIGHT:
        issues.append("too_bright")
    if float(laplacian.var()) < TOO_BLURRY:
        issues.append("blurry")
    return issues


def analyze_image(image_bytes: bytes) -> dict:
    with Image.open(BytesIO(image_bytes)) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    issues = photo_issues(image)
    session, card = load_model()
    if session is None:
        return {"available": False, "issues": issues, "candidates": [], "crop": None, "confidence": None,
                "quality": None, "quality_confidence": None, "quality_probabilities": None,
                "model_version": "none", "source": "model_unavailable"}

    crop_logits, quality_logits = session.run(["crop_logits", "quality_logits"], {"image": prepare(image)})
    crop_probabilities = softmax(crop_logits[0])
    ranked = np.argsort(-crop_probabilities)[:3]
    candidates = [{"crop": card["crops"][int(index)], "confidence": round(float(crop_probabilities[index]), 4)} for index in ranked]
    top = candidates[0]
    if top["crop"] == card["not_crop_label"]:
        issues.append("not_a_crop")
    confident = top["confidence"] >= card["crop_confidence_threshold"] and "not_a_crop" not in issues

    result = {
        "available": True, "issues": issues, "candidates": candidates,
        "crop": top["crop"] if confident else None, "confidence": top["confidence"],
        "quality": None, "quality_confidence": None, "quality_probabilities": None,
        "model_version": card["version"], "source": "trained_model",
    }
    # The grader only saw close-ups of wheat seeds, so it gives no opinion on anything else.
    if confident and top["crop"] in card["quality_applies_to"]:
        quality_probabilities = softmax(quality_logits[0])
        best = int(np.argmax(quality_probabilities))
        result["quality"] = card["quality_classes"][best]
        result["quality_confidence"] = round(float(quality_probabilities[best]), 4)
        result["quality_probabilities"] = {name: round(float(value), 4) for name, value in zip(card["quality_classes"], quality_probabilities)}
    return result


def crop_check(declared: str, analysis: dict) -> str:
    """Compares the farmer's stated crop with the photo. Perishable priority depends on this result."""
    if not analysis.get("available"):
        return "unverified"
    identified = analysis.get("crop")
    if identified is None:
        return "unverified"
    return "match" if identified == declared.strip().casefold() else "mismatch"
