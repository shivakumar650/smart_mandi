from pathlib import Path

import pytest

from app.core.config import settings
from app.services import regression_service, vision_service
from tests.helpers import JPEG_BYTES


@pytest.fixture
def no_models(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "model_dir", str(tmp_path))
    monkeypatch.setattr(vision_service, "_session", None)
    monkeypatch.setattr(regression_service, "_session", None)


def test_missing_vision_model_never_invents_a_result(no_models):
    result = vision_service.analyze_image(JPEG_BYTES)
    assert result["available"] is False
    assert result["crop"] is None and result["quality"] is None
    assert result["source"] == "model_unavailable"


def test_crop_check_requires_a_confident_identification():
    assert vision_service.crop_check("wheat", {"available": False}) == "unverified"
    assert vision_service.crop_check("wheat", {"available": True, "crop": None}) == "unverified"
    assert vision_service.crop_check("Wheat", {"available": True, "crop": "wheat"}) == "match"
    assert vision_service.crop_check("tomato", {"available": True, "crop": "onion"}) == "mismatch"


@pytest.mark.parametrize(("top_probability", "expected_crop"), [(0.69, None), (0.71, "banana")])
def test_crop_identification_uses_the_configured_confidence_threshold(monkeypatch, top_probability, expected_crop):
    import numpy as np

    probabilities = [top_probability, (1 - top_probability) * 0.7, (1 - top_probability) * 0.3]

    class Model:
        def run(self, _outputs, _inputs):
            return [np.log(np.array([probabilities], dtype=np.float32)), np.zeros((1, 3), dtype=np.float32)]

    card = {
        "version": "test",
        "crops": ["banana", "mango", "not_crop"],
        "not_crop_label": "not_crop",
        "crop_confidence_threshold": 0.7,
        "quality_applies_to": [],
        "quality_classes": [],
    }
    monkeypatch.setattr(vision_service, "load_model", lambda: (Model(), card))

    result = vision_service.analyze_image(JPEG_BYTES)

    assert result["crop"] == expected_crop


def test_photo_checks_catch_dark_and_flat_images():
    from PIL import Image

    assert "too_dark" in vision_service.photo_issues(Image.new("RGB", (300, 300), (5, 5, 5)))
    assert "blurry" in vision_service.photo_issues(Image.new("RGB", (300, 300), (120, 120, 120)))


def test_duration_fallback_states_its_source(no_models):
    result = regression_service.predict_duration({"quantity": 100, "crop_type": "tomato"})
    assert result["predicted_duration"] == 26
    assert result["training_data_source"] == "catalog_estimate"


@pytest.mark.skipif(not (Path(settings.model_dir) / "unloading_duration.onnx").is_file(), reason="model not installed")
def test_bundled_duration_model_handles_missing_moisture():
    result = regression_service.predict_duration({"crop_type": "wheat", "vehicle_type": "Tractor", "quality": "Unclassified", "quantity": 50,
                                                  "vehicle_capacity": 100, "moisture": None, "waiting_vehicles": 2, "available_bays": 3, "bay_capacity": 400})
    assert result["model_version"] == "rf-onnx-v2"
    assert 4 <= result["predicted_duration"] <= 60


@pytest.mark.skipif(not (Path(settings.model_dir) / "mandi_vision.onnx").is_file(), reason="model not installed")
class TestBundledVisionModel:
    project_samples = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples"
    container_samples = Path("/frontend/public/samples")
    test_assets = Path("/app/test-assets/frontend/public/samples")
    samples = project_samples if project_samples.is_dir() else (test_assets if test_assets.is_dir() else container_samples)

    def test_identifies_a_held_out_photo(self):
        result = vision_service.analyze_image((self.samples / "tomato.jpg").read_bytes())
        assert result["source"] == "trained_model" and result["crop"] == "tomato"
        assert result["quality"] is None  # The grader only gives an opinion on wheat.

    def test_grades_only_wheat(self):
        result = vision_service.analyze_image((self.samples / "wheat.jpg").read_bytes())
        assert result["crop"] == "wheat" and result["quality"] in {"Good", "Medium", "Poor"}

    def test_refuses_to_name_a_crop_in_noise(self):
        import io

        import numpy as np
        from PIL import Image

        buffer = io.BytesIO()
        Image.fromarray(np.random.default_rng(0).integers(0, 255, (300, 300, 3), dtype=np.uint8)).save(buffer, "JPEG")
        assert vision_service.analyze_image(buffer.getvalue())["crop"] is None
