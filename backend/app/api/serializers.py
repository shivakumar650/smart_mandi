"""Shapes database rows into API responses. Public views never include names or full vehicle numbers."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crops import GRADE_FACTORS, crop_label, get_crop
from app.models.user import CropSubmission, DailyRate, QueueToken
from app.services.analytics_service import local_today
from app.services.queue_service import as_utc

SHORT_TOKEN_DIGITS = 4
RATE_LOOKBACK_DAYS = 30


def iso(value) -> str | None:
    return as_utc(value).isoformat() if value is not None else None


def number(value) -> float | None:
    return float(value) if value is not None else None


def short_token(token: QueueToken) -> str:
    return token.token_number[-SHORT_TOKEN_DIGITS:]


def mask_name(name: str) -> str:
    return " ".join(part[0] + "•" * max(len(part) - 1, 1) for part in name.split()) or "•"


def mask_vehicle(registration: str) -> str:
    return "•" * max(len(registration) - 4, 0) + registration[-4:]


def crop_view(name: str | None) -> dict:
    crop = get_crop(name)
    return {"key": crop.key, "name": crop_label(name), "name_hi": crop.hi if crop.key != "other" else crop_label(name),
            "category": crop.category, "perishability": crop.perishability}


def effective_grade(submission: CropSubmission) -> str | None:
    result = submission.quality_result
    if result is None:
        return None
    return result.operator_grade or (result.predicted_quality if result.predicted_quality != "Unclassified" else None)


def eta_view(token: QueueToken, spread_ratio: float) -> dict | None:
    if token.estimated_waiting_time is None or token.status != "waiting":
        return None
    wait = float(token.estimated_waiting_time)
    margin = max(wait * spread_ratio, 2.0) if wait > 0 else 0.0
    return {"minutes": round(wait), "low": round(max(wait - margin, 0)), "high": round(wait + margin), "start_at": iso(token.scheduled_start)}


def token_view(token: QueueToken, *, spread_ratio: float = 0.25) -> dict:
    submission = token.submission
    record = token.unloading_record
    return {
        "id": token.id,
        "token_number": token.token_number,
        "short": short_token(token),
        "public_code": token.public_code,
        "status": token.status,
        "position": token.queue_position,
        "crop": crop_view(submission.crop_type),
        "quantity": float(submission.quantity),
        "predicted_duration": float(token.predicted_duration),
        "eta": eta_view(token, spread_ratio),
        "bay": token.assigned_bay.bay_name if token.assigned_bay else None,
        "score": number(token.priority_score),
        "breakdown": token.priority_breakdown or [],
        "boost_reason": token.boost_reason,
        "no_show_count": token.no_show_count,
        "booked_for": iso(token.booked_for),
        "checked_in_at": iso(token.checked_in_at),
        "called_at": iso(token.called_at),
        "started_at": iso(record.actual_start_time) if record else None,
        "completed_at": iso(record.actual_end_time) if record else None,
        "actual_duration": number(record.actual_duration) if record else None,
        "created_at": iso(token.created_at),
    }


def event_view(event) -> dict:
    return {"kind": event.kind, "detail": event.detail, "at": iso(event.created_at)}


def rates_for(db: Session) -> dict[str, DailyRate]:
    """The most recent posted rate per crop, so the board stays filled on days nothing new was posted."""
    since = local_today() - timedelta(days=RATE_LOOKBACK_DAYS)
    rows = db.scalars(select(DailyRate).where(DailyRate.rate_date >= since).order_by(DailyRate.rate_date.desc())).all()
    latest: dict[str, DailyRate] = {}
    for row in rows:
        latest.setdefault(row.crop_key, row)
    return latest


def rate_view(row: DailyRate) -> dict:
    return {"crop": crop_view(row.crop_key), "min_price": float(row.min_price), "modal_price": float(row.modal_price), "max_price": float(row.max_price), "as_of": row.rate_date.isoformat()}


def value_estimate(submission: CropSubmission, rates: dict[str, DailyRate]) -> dict | None:
    """What this load may fetch at today's posted rates. Shown as an estimate, never as a price offer."""
    rate = rates.get(get_crop(submission.crop_type).key)
    if rate is None:
        return None
    factor = GRADE_FACTORS.get(effective_grade(submission) or "Good", 1.0)
    quantity = float(submission.quantity)
    return {"low": round(quantity * float(rate.min_price) * factor), "high": round(quantity * float(rate.max_price) * factor),
            "per_quintal": float(rate.modal_price), "grade_factor": factor}


def submission_view(submission: CropSubmission) -> dict:
    result = submission.quality_result
    prediction = submission.prediction_record
    return {
        "id": submission.id,
        "crop": crop_view(submission.crop_type),
        "quantity": float(submission.quantity),
        "moisture": number(submission.moisture_reading),
        "status": submission.status,
        "crop_check": submission.crop_check,
        "created_at": iso(submission.created_at),
        "has_image": submission.image is not None,
        "vehicle": {"registration": submission.vehicle.registration_number, "type": submission.vehicle.vehicle_type, "capacity": float(submission.vehicle.capacity)},
        "grade": effective_grade(submission),
        "ai": {
            "identified": crop_view(result.identified_crop) if result.identified_crop else None,
            "confidence": number(result.identified_confidence),
            "candidates": result.crop_candidates or [],
            "quality": result.predicted_quality,
            "quality_confidence": number(result.confidence),
            "quality_probabilities": result.class_probabilities,
            "operator_grade": result.operator_grade,
            "model_version": result.model_version,
            "source": result.inference_source,
        } if result else None,
        "duration": {"minutes": float(prediction.predicted_duration), "source": prediction.training_data_source, "model_version": prediction.model_version} if prediction else None,
    }
