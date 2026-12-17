"""Open endpoints for the gate display, token tracking links, and live update polling."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.serializers import crop_view, event_view, iso, mask_name, mask_vehicle, number, rate_view, rates_for, short_token, token_view
from app.core.config import settings as app_settings
from app.core.crops import CATALOG
from app.database.session import get_db
from app.models.user import CropSubmission, Farmer, QueueToken, UnloadingBay
from app.services import demo_service
from app.services.analytics_service import forecast
from app.services.queue_engine import Weights
from app.services.queue_service import active_tokens, calibration, get_settings, tick, utcnow

router = APIRouter(prefix="/api/public", tags=["public"])
BOARD_NEXT_LIMIT = 8


@router.get("/pulse")
def pulse(db: Session = Depends(get_db)):
    tick(db, hook=demo_service.tick_hook())
    settings = get_settings(db)
    return {"version": settings.queue_version, "server_time": iso(utcnow())}


@router.get("/crops")
def crops():
    return [{**crop_view(key), "minutes_per_quintal": crop.minutes_per_quintal} for key, crop in CATALOG.items()]


@router.get("/rates")
def rates(db: Session = Depends(get_db)):
    return [rate_view(row) for row in sorted(rates_for(db).values(), key=lambda row: row.crop_key)]


@router.get("/forecast")
def arrival_forecast(db: Session = Depends(get_db)):
    return forecast(db)


@router.get("/board")
def board(db: Session = Depends(get_db)):
    settings = get_settings(db)
    tokens = active_tokens(db, "waiting", "called", "unloading")
    by_submission = {token.submission_id: token for token in tokens}
    bays = []
    for bay in db.scalars(select(UnloadingBay).order_by(UnloadingBay.bay_name)).all():
        holder = by_submission.get(bay.current_submission_id)
        bays.append({
            "id": bay.id, "name": bay.bay_name, "status": bay.status,
            "token": {"short": short_token(holder), "status": holder.status, "crop": crop_view(holder.submission.crop_type),
                      "called_at": iso(holder.called_at)} if holder else None,
        })
    waiting = sorted((token for token in tokens if token.status == "waiting"), key=lambda token: token.queue_position or 10**9)
    spread = calibration(db)["spread_ratio"]
    return {
        "mandi_name": settings.mandi_name,
        "version": settings.queue_version,
        "demo": app_settings.demo_tools or any(token.submission.is_demo for token in tokens),
        "server_time": iso(utcnow()),
        "bays": bays,
        "next": [{"short": short_token(token), "crop": crop_view(token.submission.crop_type), "position": token.queue_position,
                  "bay": token.assigned_bay.bay_name if token.assigned_bay else None,
                  "wait": token_view(token, spread_ratio=spread)["eta"]} for token in waiting[:BOARD_NEXT_LIMIT]],
        "waiting_total": len(waiting),
        "rates": [rate_view(row) for row in sorted(rates_for(db).values(), key=lambda row: row.crop_key)],
        "fairness_bound": Weights.from_dict(settings.weights).fairness_bound,
    }


@router.get("/track/{code}")
def track(code: str, db: Session = Depends(get_db)):
    token = db.scalar(
        select(QueueToken)
        .options(
            selectinload(QueueToken.submission).selectinload(CropSubmission.vehicle),
            selectinload(QueueToken.submission).selectinload(CropSubmission.farmer).selectinload(Farmer.user),
            selectinload(QueueToken.unloading_record), selectinload(QueueToken.events),
        )
        .where(QueueToken.public_code == code.strip().upper())
    )
    if token is None:
        raise HTTPException(status_code=404, detail="No token found for this code")
    settings = get_settings(db)
    view = token_view(token, spread_ratio=calibration(db)["spread_ratio"])
    return {
        **view,
        "farmer": mask_name(token.submission.farmer.user.name),
        "vehicle": mask_vehicle(token.submission.vehicle.registration_number),
        "timeline": [event_view(event) for event in token.events],
        "fairness_bound": Weights.from_dict(settings.weights).fairness_bound,
        "mandi_name": settings.mandi_name,
        "grade": None,
        "priority_score": number(token.priority_score),
    }
