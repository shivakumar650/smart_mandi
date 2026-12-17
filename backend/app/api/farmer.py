from datetime import datetime, timedelta
from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_farmer
from app.api.serializers import event_view, iso, rates_for, submission_view, token_view, value_estimate
from app.core.config import settings
from app.database.session import get_db
from app.models.user import CropQualityResult, CropSubmission, Farmer, Notification, PredictionRecord, QueueToken, SubmissionImage, UnloadingBay, User, Vehicle
from app.schemas.farmer import VehicleCreate, VehicleResponse, WhatsAppPreferencesUpdate
from app.services import queue_service
from app.services.analytics_service import IST, forecast, local_today
from app.services.queue_engine import Weights
from app.services.queue_service import QueueError, active_tokens, as_utc, calibration, get_settings, utcnow
from app.services.regression_service import predict_duration
from app.services.vision_service import analyze_image, crop_check

router = APIRouter(prefix="/api/farmer", tags=["farmer"])
ACCEPTED_FORMATS = {"JPEG", "PNG", "WEBP"}
STORED_IMAGE_EDGE = 1024
STORED_IMAGE_QUALITY = 78


def farmer_record(user: User, db: Session) -> Farmer:
    farmer = db.scalar(select(Farmer).where(Farmer.user_id == user.id))
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer profile not found")
    return farmer


def submissions_query():
    return select(CropSubmission).options(
        selectinload(CropSubmission.vehicle), selectinload(CropSubmission.quality_result), selectinload(CropSubmission.prediction_record),
        selectinload(CropSubmission.image),
        selectinload(CropSubmission.queue_token).selectinload(QueueToken.unloading_record),
        selectinload(CropSubmission.queue_token).selectinload(QueueToken.assigned_bay),
        selectinload(CropSubmission.queue_token).selectinload(QueueToken.events),
    )


def owned_token(token_id: int, farmer: Farmer, db: Session) -> QueueToken:
    token = db.scalar(select(QueueToken).join(CropSubmission).where(QueueToken.id == token_id, CropSubmission.farmer_id == farmer.id))
    if token is None:
        raise HTTPException(status_code=404, detail="Queue token not found")
    return token


async def read_image(image: UploadFile) -> bytes:
    data = await image.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise HTTPException(status_code=413, detail="Crop image is too large; please use a smaller photo")
    try:
        with Image.open(BytesIO(data)) as decoded:
            if decoded.format not in ACCEPTED_FORMATS:
                raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP crop image")
            if decoded.width * decoded.height > 40_000_000:
                raise HTTPException(status_code=413, detail="Crop image dimensions are too large")
            decoded.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP crop image")
    return data


def compact_image(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    image.thumbnail((STORED_IMAGE_EDGE, STORED_IMAGE_EDGE))
    output = BytesIO()
    image.save(output, format="JPEG", quality=STORED_IMAGE_QUALITY, optimize=True)
    return output.getvalue()


def slot_table(db: Session, day) -> list[dict]:
    mandi = get_settings(db)
    now_local = utcnow().astimezone(IST)
    expected = {row["hour"]: row["expected_wait"] for row in forecast(db)["hours"]}
    booked = active_tokens(db, "booked")
    counts: dict[int, int] = {}
    for token in booked:
        local = as_utc(token.booked_for).astimezone(IST)
        if local.date() == day:
            counts[local.hour] = counts.get(local.hour, 0) + 1
    slots = []
    for hour in range(mandi.open_hour, mandi.close_hour):
        start = datetime(day.year, day.month, day.day, hour, tzinfo=IST)
        used = counts.get(hour, 0)
        slots.append({"hour": hour, "start": start.isoformat(), "booked": used, "capacity": mandi.slot_capacity_per_hour,
                      "available": start > now_local and used < mandi.slot_capacity_per_hour, "expected_wait": expected.get(hour)})
    return slots


@router.get("/dashboard")
def dashboard(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    spread = calibration(db)["spread_ratio"]
    rows = db.scalars(submissions_query().where(CropSubmission.farmer_id == farmer.id).order_by(CropSubmission.id.desc()).limit(30)).all()
    rates = rates_for(db)
    active, recent = [], []
    for row in rows:
        entry = {**submission_view(row), "token": token_view(row.queue_token, spread_ratio=spread) if row.queue_token else None}
        (active if row.queue_token and row.queue_token.status in queue_service.ACTIVE_STATUSES else recent).append(entry)
    return {
        "farmer": {"id": farmer.id, "name": user.name, "village": farmer.village, "district": farmer.district},
        "vehicle_count": db.scalar(select(func.count(Vehicle.id)).where(Vehicle.farmer_id == farmer.id)) or 0,
        "active": active,
        "recent": recent[:10],
        "unread": db.scalar(select(func.count(Notification.id)).where(Notification.farmer_id == farmer.id, Notification.read_at.is_(None))) or 0,
        "estimates": {row.id: value_estimate(row, rates) for row in rows},
    }


@router.post("/vehicles", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED)
def create_vehicle(payload: VehicleCreate, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    vehicle = Vehicle(farmer_id=farmer.id, registration_number=payload.registration_number, vehicle_type=payload.vehicle_type, capacity=payload.capacity)
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vehicle registration number already exists")
    db.refresh(vehicle)
    return vehicle


@router.get("/vehicles", response_model=list[VehicleResponse])
def list_vehicles(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    return db.scalars(select(Vehicle).where(Vehicle.farmer_id == farmer.id).order_by(Vehicle.created_at.desc())).all()


@router.post("/analyze")
async def analyze(image: UploadFile = File(...), _user: User = Depends(require_farmer)):
    """Identifies the crop in a photo before anything is saved, so the form can fill itself in."""
    return analyze_image(await read_image(image))


@router.get("/slots")
def slots(day: str | None = Query(default=None), _user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    try:
        target = datetime.fromisoformat(day).date() if day else local_today()
    except ValueError:
        raise HTTPException(status_code=422, detail="Use a YYYY-MM-DD date")
    return {"day": target.isoformat(), "slots": slot_table(db, target)}


def duration_features(db: Session, crop: str, quantity: float, vehicle: Vehicle, grade: str, moisture: float | None) -> dict:
    waiting = db.scalar(select(func.count(QueueToken.id)).where(QueueToken.status == "waiting")) or 0
    bays = db.scalars(select(UnloadingBay).where(UnloadingBay.status != "maintenance")).all()
    return {"crop_type": crop, "quantity": quantity, "vehicle_type": vehicle.vehicle_type, "vehicle_capacity": float(vehicle.capacity),
            "quality": grade, "moisture": moisture, "waiting_vehicles": waiting, "available_bays": len(bays),
            "bay_capacity": max((float(bay.max_capacity) for bay in bays), default=float(vehicle.capacity))}


@router.post("/submissions", status_code=status.HTTP_201_CREATED)
async def create_submission(
    vehicle_id: int = Form(gt=0),
    crop_type: str = Form(min_length=2, max_length=80),
    quantity: float = Form(gt=0, le=100000),
    moisture_reading: float | None = Form(default=None, ge=0, le=100),
    booked_for: datetime | None = Form(default=None),
    image: UploadFile = File(...),
    user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
):
    farmer = farmer_record(user, db)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.farmer_id == farmer.id))
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Registered vehicle not found")
    crop_name = crop_type.strip().casefold()
    if not crop_name:
        raise HTTPException(status_code=422, detail="Crop name cannot be blank")
    if quantity > float(vehicle.capacity):
        raise HTTPException(status_code=422, detail=f"This load is above the vehicle's {float(vehicle.capacity):g} quintal capacity")
    busy = db.scalar(select(QueueToken.id).join(CropSubmission).where(CropSubmission.vehicle_id == vehicle.id, QueueToken.status.in_(queue_service.ACTIVE_STATUSES)))
    if busy is not None:
        raise HTTPException(status_code=409, detail="This vehicle already has an active token")
    if booked_for is not None:
        booked_for = as_utc(booked_for)
        if booked_for <= utcnow():
            raise HTTPException(status_code=422, detail="Choose a time in the future")
        local = booked_for.astimezone(IST)
        slot = next((row for row in slot_table(db, local.date()) if row["hour"] == local.hour), None)
        if slot is None or not slot["available"]:
            raise HTTPException(status_code=409, detail="That arrival slot is full or closed")

    data = await read_image(image)
    analysis = analyze_image(data)
    quality = analysis["quality"] or "Unclassified"
    features = duration_features(db, crop_name, quantity, vehicle, quality, moisture_reading)
    prediction = predict_duration(features)
    submission = CropSubmission(farmer_id=farmer.id, vehicle_id=vehicle.id, crop_type=crop_name, quantity=quantity,
                                moisture_reading=moisture_reading, status="analysis_pending", crop_check=crop_check(crop_name, analysis))
    submission.image = SubmissionImage(content_type="image/jpeg", data=compact_image(data))
    submission.quality_result = CropQualityResult(
        predicted_quality=quality, confidence=analysis["quality_confidence"], class_probabilities=analysis["quality_probabilities"],
        model_version=analysis["model_version"], inference_source=analysis["source"], identified_crop=analysis["crop"],
        identified_confidence=analysis["confidence"], crop_candidates=analysis["candidates"],
    )
    submission.prediction_record = PredictionRecord(predicted_duration=prediction["predicted_duration"], model_version=prediction["model_version"],
                                                    training_data_source=prediction["training_data_source"], feature_snapshot=features)
    db.add(submission)
    db.flush()
    token = queue_service.create_token(db, submission, booked_for=booked_for)
    db.commit()
    return {**submission_view(submission), "token": token_view(token, spread_ratio=calibration(db)["spread_ratio"])}


@router.get("/submissions")
def list_submissions(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    spread = calibration(db)["spread_ratio"]
    rows = db.scalars(submissions_query().where(CropSubmission.farmer_id == farmer.id).order_by(CropSubmission.id.desc())).all()
    return [{**submission_view(row), "token": token_view(row.queue_token, spread_ratio=spread) if row.queue_token else None} for row in rows]


@router.get("/submissions/{submission_id}")
def submission_details(submission_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    row = db.scalar(submissions_query().where(CropSubmission.id == submission_id, CropSubmission.farmer_id == farmer.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Crop submission not found")
    mandi = get_settings(db)
    token = row.queue_token
    return {
        **submission_view(row),
        "token": token_view(token, spread_ratio=calibration(db)["spread_ratio"]) if token else None,
        "timeline": [event_view(event) for event in token.events] if token else [],
        "estimate": value_estimate(row, rates_for(db)),
        "fairness_bound": Weights.from_dict(mandi.weights).fairness_bound,
        "grace_minutes": mandi.grace_minutes,
    }


@router.get("/submissions/{submission_id}/image")
def submission_image(submission_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    row = db.scalar(select(SubmissionImage).join(CropSubmission).where(SubmissionImage.submission_id == submission_id, CropSubmission.farmer_id == farmer.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Crop image is unavailable")
    return Response(content=row.data, media_type=row.content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/tokens/{token_id}/check-in")
def self_check_in(token_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    token = owned_token(token_id, farmer_record(user, db), db)
    try:
        queue_service.check_in(db, token)
    except QueueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    db.commit()
    return {"status": token.status}


@router.post("/tokens/{token_id}/cancel")
def cancel_token(token_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    token = owned_token(token_id, farmer_record(user, db), db)
    try:
        queue_service.cancel(db, token, reason="farmer")
    except QueueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    db.commit()
    return {"status": token.status}


@router.get("/notifications")
def notifications(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    rows = db.scalars(select(Notification).where(Notification.farmer_id == farmer.id).order_by(Notification.id.desc()).limit(30)).all()
    return [{
        "id": row.id, "kind": row.kind, "params": row.params or {}, "read": row.read_at is not None,
        "at": iso(row.created_at), "token_id": row.token_id, "whatsapp_status": row.whatsapp_status,
    } for row in rows]


@router.get("/notifications/preferences")
def notification_preferences(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    return {
        "available": settings.whatsapp_configured,
        "enabled": farmer.whatsapp_opt_in,
        "mobile_suffix": user.mobile[-4:] if user.mobile else None,
    }


@router.put("/notifications/preferences")
def update_notification_preferences(
    payload: WhatsAppPreferencesUpdate,
    user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
):
    farmer = farmer_record(user, db)
    if payload.enabled and not settings.whatsapp_configured:
        raise HTTPException(status_code=503, detail="WhatsApp notifications are not configured")
    now = utcnow()
    if farmer.whatsapp_opt_in != payload.enabled:
        farmer.whatsapp_opt_in = payload.enabled
        if payload.enabled:
            farmer.whatsapp_opted_in_at = now
            farmer.whatsapp_opted_out_at = None
        else:
            farmer.whatsapp_opted_out_at = now
            for row in db.scalars(select(Notification).where(
                Notification.farmer_id == farmer.id,
                Notification.whatsapp_status == "pending",
            )).all():
                row.whatsapp_status = "skipped"
                row.whatsapp_next_attempt_at = None
    db.commit()
    return {
        "available": settings.whatsapp_configured,
        "enabled": farmer.whatsapp_opt_in,
        "mobile_suffix": user.mobile[-4:] if user.mobile else None,
    }


@router.post("/notifications/read")
def mark_notifications_read(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farmer = farmer_record(user, db)
    now = utcnow()
    for row in db.scalars(select(Notification).where(Notification.farmer_id == farmer.id, Notification.read_at.is_(None))).all():
        row.read_at = now
    db.commit()
    return {"ok": True}
