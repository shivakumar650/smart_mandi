import pytest

from preprocessing import beats_baseline, training_data_error


@pytest.mark.parametrize(
    ("candidate_mae", "baseline_mae", "expected"),
    [(4.0, 5.0, True), (5.0, 5.0, False), (6.0, 5.0, False)],
)
def test_model_must_strictly_beat_baseline(candidate_mae, baseline_mae, expected):
    assert beats_baseline(candidate_mae, baseline_mae) is expected


@pytest.mark.parametrize(
    ("row_count", "source", "expected_error"),
    [
        (29, "real_historical", "at least 30"),
        (30, "real_historical", None),
        (0, "synthetic_demo", None),
    ],
)
def test_real_training_requires_minimum_labeled_rows(row_count, source, expected_error):
    error = training_data_error(row_count, source)
    if expected_error is None:
        assert error is None
    else:
        assert expected_error in error
