import csv
from datetime import datetime, timedelta
from io import StringIO
from statistics import mean

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_admin
from app.api.serializers import event_view, iso, rate_view, rates_for, submission_view, token_view, value_estimate
from app.core.config import settings as app_settings
from app.core.crops import CATALOG, crop_label, get_crop
from app.core.security import UNUSABLE_PASSWORD
from app.database.session import get_db
from app.models.user import CropSubmission, DailyRate, Farmer, QueueToken, SubmissionImage, UnloadingBay, User, Vehicle
from app.schemas.admin import (
    BayCreate,
    BayStatusUpdate,
    BoostRequest,
    CallRequest,
    CropDecision,
    GradeRequest,
    LabRequest,
    RateEntry,
    RushRequest,
    SettingsUpdate,
)
from app.services import demo_service, queue_service
from app.services.analytics_service import IST, analytics, finished_tokens, local_today, wait_minutes
from app.services.queue_engine import Bay as EngineBay
from app.services.queue_engine import Weights, remaining_minutes
from app.services.queue_service import QueueError, as_utc, calibration, get_settings, tick, utcnow
from app.services.simulator import run_lab

router = APIRouter(prefix="/api/admin", tags=["admin"])
LAB_DEFAULT_BAYS = 4


def submission_with_details(submission_id: int, db: Session) -> CropSubmission:
    submission = db.scalar(
        select(CropSubmission)
        .options(
            selectinload(CropSubmission.farmer).selectinload(Farmer.user), selectinload(CropSubmission.vehicle),
            selectinload(CropSubmission.quality_result), selectinload(CropSubmission.prediction_record), selectinload(CropSubmission.image),
            selectinload(CropSubmission.queue_token).selectinload(QueueToken.events),
            selectinload(CropSubmission.queue_token).selectinload(QueueToken.unloading_record),
            selectinload(CropSubmission.queue_token).selectinload(QueueToken.assigned_bay),
        )
        .where(CropSubmission.id == submission_id)
    )
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    return submission


def token_or_404(token_id: int, db: Session) -> QueueToken:
    token = db.get(QueueToken, token_id)
    if token is None:
        raise HTTPException(status_code=404, detail="Queue token not found")
    return token


def run_action(db: Session, action, *args, **kwargs):
    """Runs a queue action and turns a rule violation into a 409 the operator can read."""
    try:
        result = action(db, *args, **kwargs)
    except QueueError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(error))
    db.commit()
    return result


def queue_row(token: QueueToken, spread: float) -> dict:
    submission = token.submission
    return {
        **token_view(token, spread_ratio=spread),
        "submission_id": submission.id,
        "farmer": submission.farmer.user.name,
        "vehicle": submission.vehicle.registration_number,
        "vehicle_type": submission.vehicle.vehicle_type,
        "crop_check": submission.crop_check,
        "moisture": float(submission.moisture_reading) if submission.moisture_reading is not None else None,
        "is_demo": submission.is_demo,
        "needs_review": submission.crop_check in ("mismatch", "unverified") and get_crop(submission.crop_type).perishability != "low",
    }


def live_tokens(db: Session) -> list[QueueToken]:
    return list(db.scalars(
        select(QueueToken)
        .options(
            selectinload(QueueToken.submission).selectinload(CropSubmission.vehicle),
            selectinload(QueueToken.submission).selectinload(CropSubmission.farmer).selectinload(Farmer.user),
            selectinload(QueueToken.unloading_record), selectinload(QueueToken.assigned_bay),
        )
        .where(QueueToken.status.in_(queue_service.ACTIVE_STATUSES))
    ).all())


def bay_view(bay: UnloadingBay, holder: QueueToken | None, spread: float, speed: float, now: datetime) -> dict:
    view = {"id": bay.id, "name": bay.bay_name, "status": bay.status, "supported": bay.supported_crop_types,
            "max_capacity": float(bay.max_capacity), "token": None, "remaining": None}
    if holder is not None:
        started = as_utc(holder.unloading_record.actual_start_time) if holder.unloading_record else None
        view["token"] = queue_row(holder, spread)
        view["remaining"] = round(remaining_minutes(started, float(holder.predicted_duration), now, speed))
    return view


@router.get("/control")
def control_room(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Everything the operator's live screen needs, in one call."""
    tick(db, hook=demo_service.tick_hook())
    now = utcnow()
    settings = get_settings(db)
    tuning = calibration(db)
    spread, speed = tuning["spread_ratio"], tuning["speed_factor"]
    tokens = live_tokens(db)
    holders = {token.submission_id: token for token in tokens if token.status in ("called", "unloading")}
    bays = db.scalars(select(UnloadingBay).order_by(UnloadingBay.bay_name)).all()
    waiting = sorted((token for token in tokens if token.status == "waiting"), key=lambda token: token.queue_position or 10**9)
    booked = sorted((token for token in tokens if token.status == "booked"), key=lambda token: as_utc(token.booked_for))
    finished_today = [token for token in finished_tokens(db, 1) if as_utc(token.created_at).astimezone(IST).date() == local_today()]
    waits = [value for value in map(wait_minutes, finished_today) if value is not None]
    clear_at = [as_utc(token.scheduled_start) + timedelta(minutes=float(token.predicted_duration) * speed) for token in waiting if token.scheduled_start]
    return {
        "version": settings.queue_version,
        "server_time": iso(now),
        "kpis": {
            "waiting": len(waiting),
            "booked": len(booked),
            "at_bays": len(holders),
            "served_today": len(finished_today),
            "avg_wait_today": round(mean(waits), 1) if waits else None,
            "clears_at": iso(max(clear_at)) if clear_at else None,
        },
        "bays": [bay_view(bay, holders.get(bay.current_submission_id), spread, speed, now) for bay in bays],
        "queue": [queue_row(token, spread) for token in waiting],
        "booked": [queue_row(token, spread) for token in booked],
        "auto_dispatch": settings.auto_dispatch,
        "grace_minutes": settings.grace_minutes,
        "fairness_bound": Weights.from_dict(settings.weights).fairness_bound,
        "calibration": tuning,
        "demo_tools": app_settings.demo_tools,
        "autopilot": settings.autopilot,
    }


@router.post("/queue/{token_id}/call")
def call_vehicle(token_id: int, payload: CallRequest | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.call_token, token_or_404(token_id, db), bay_id=payload.bay_id if payload else None, actor_id=admin.id)
    return {"ok": True}


@router.post("/queue/{token_id}/start")
def start_unloading(token_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.start_unloading, token_or_404(token_id, db), actor_id=admin.id)
    return {"ok": True}


@router.post("/queue/{token_id}/complete")
def complete_unloading(token_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.complete_unloading, token_or_404(token_id, db), actor_id=admin.id)
    return {"ok": True}


@router.post("/queue/{token_id}/missed")
def missed_call(token_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.mark_missed, token_or_404(token_id, db), actor_id=admin.id)
    return {"ok": True}


@router.post("/queue/{token_id}/boost")
def boost_vehicle(token_id: int, payload: BoostRequest, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.minutes and not payload.reason:
        raise HTTPException(status_code=422, detail="A reason is required; it is recorded on the token's public timeline")
    run_action(db, queue_service.boost, token_or_404(token_id, db), payload.minutes, payload.reason, actor_id=admin.id)
    return {"ok": True}


@router.post("/queue/{token_id}/cancel")
def cancel_vehicle(token_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.cancel, token_or_404(token_id, db), actor_id=admin.id, reason="operator")
    return {"ok": True}


@router.post("/bays/{bay_id}/call-next")
def call_next(bay_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    bay = db.get(UnloadingBay, bay_id)
    if bay is None:
        raise HTTPException(status_code=404, detail="Bay not found")
    token = run_action(db, queue_service.call_next_for_bay, bay, actor_id=admin.id)
    return {"token_number": token.token_number}


@router.get("/gate/{code}")
def gate_lookup(code: str, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Finds a token from a scanned QR code, a tracking code, or a typed token number."""
    needle = code.strip().upper()
    if "/" in needle:
        needle = needle.rstrip("/").rsplit("/", 1)[-1]
    token = db.scalar(
        select(QueueToken)
        .options(selectinload(QueueToken.submission).selectinload(CropSubmission.vehicle),
                 selectinload(QueueToken.submission).selectinload(CropSubmission.farmer).selectinload(Farmer.user),
                 selectinload(QueueToken.unloading_record), selectinload(QueueToken.assigned_bay))
        .where(or_(QueueToken.public_code == needle, QueueToken.token_number == needle, QueueToken.token_number.like(f"%-{needle.zfill(4)}")))
        .order_by(QueueToken.id.desc())
    )
    if token is None:
        raise HTTPException(status_code=404, detail="No token matches that code")
    return queue_row(token, calibration(db)["spread_ratio"])


@router.post("/gate/{token_id}/check-in")
def gate_check_in(token_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    run_action(db, queue_service.check_in, token_or_404(token_id, db), actor_id=admin.id)
    return {"ok": True}


@router.get("/farmers")
def farmers(search: str = Query(default="", max_length=120), _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    vehicle_counts = select(Vehicle.farmer_id.label("farmer_id"), func.count(Vehicle.id).label("count")).group_by(Vehicle.farmer_id).subquery()
    submission_counts = select(CropSubmission.farmer_id.label("farmer_id"), func.count(CropSubmission.id).label("count")).group_by(CropSubmission.farmer_id).subquery()
    query = (
        select(User, Farmer, func.coalesce(vehicle_counts.c.count, 0), func.coalesce(submission_counts.c.count, 0))
        .join(Farmer, Farmer.user_id == User.id)
        .outerjoin(vehicle_counts, vehicle_counts.c.farmer_id == Farmer.id)
        .outerjoin(submission_counts, submission_counts.c.farmer_id == Farmer.id)
        .where(
            User.role == "farmer",
            User.hashed_password != UNUSABLE_PASSWORD,
            User.mobile != app_settings.demo_farmer_mobile,
        )
    )
    needle = search.strip()
    if needle:
        query = query.where(or_(User.name.ilike(f"%{needle}%"), User.mobile.ilike(f"%{needle}%")))
    rows = db.execute(query.order_by(User.name.asc()).limit(200)).all()
    return [{"id": farmer.id, "name": user.name, "mobile": user.mobile, "village": farmer.village, "district": farmer.district,
             "vehicles": vehicles, "submissions": submissions} for user, farmer, vehicles, submissions in rows]


@router.get("/farmers/{farmer_id}")
def farmer_details(farmer_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    farmer = db.scalar(select(Farmer).options(selectinload(Farmer.user), selectinload(Farmer.vehicles)).where(Farmer.id == farmer_id))
    if farmer is None or farmer.user.mobile == app_settings.demo_farmer_mobile:
        raise HTTPException(status_code=404, detail="Farmer not found")
    rows = db.scalars(
        select(CropSubmission).options(selectinload(CropSubmission.vehicle), selectinload(CropSubmission.quality_result),
                                       selectinload(CropSubmission.prediction_record), selectinload(CropSubmission.image))
        .where(CropSubmission.farmer_id == farmer.id).order_by(CropSubmission.id.desc()).limit(50)
    ).all()
    return {"id": farmer.id, "name": farmer.user.name, "mobile": farmer.user.mobile, "village": farmer.village, "district": farmer.district,
            "vehicles": [{"registration": vehicle.registration_number, "type": vehicle.vehicle_type, "capacity": float(vehicle.capacity)} for vehicle in farmer.vehicles],
            "submissions": [submission_view(row) for row in rows]}


@router.get("/submissions/{submission_id}")
def submission_details(submission_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = submission_with_details(submission_id, db)
    token = row.queue_token
    return {
        **submission_view(row),
        "farmer": {"id": row.farmer_id, "name": row.farmer.user.name, "mobile": row.farmer.user.mobile, "village": row.farmer.village},
        "token": token_view(token, spread_ratio=calibration(db)["spread_ratio"]) if token else None,
        "timeline": [event_view(event) for event in token.events] if token else [],
        "estimate": value_estimate(row, rates_for(db)),
    }


@router.get("/submissions/{submission_id}/image")
def submission_image(submission_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.get(SubmissionImage, submission_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Crop image is unavailable")
    return Response(content=row.data, media_type=row.content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/submissions/{submission_id}/grade")
def set_grade(submission_id: int, payload: GradeRequest, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = submission_with_details(submission_id, db)
    if row.quality_result is None:
        raise HTTPException(status_code=409, detail="This submission has no analysis record")
    row.quality_result.operator_grade = payload.grade
    row.quality_result.graded_by = admin.id
    if row.queue_token:
        queue_service.log_event(db, row.queue_token, "graded", {"grade": payload.grade}, admin.id)
    db.commit()
    return {"ok": True}


@router.post("/submissions/{submission_id}/confirm-crop")
def confirm_crop(submission_id: int, payload: CropDecision, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """An inspector settles the crop. Perishable priority only applies once the crop is confirmed."""
    row = submission_with_details(submission_id, db)
    row.crop_type = payload.crop.strip().casefold()
    row.crop_check = "confirmed"
    if row.queue_token:
        queue_service.log_event(db, row.queue_token, "crop_confirmed", {"crop": row.crop_type}, admin.id)
    queue_service.requeue_after_change(db, actor_id=admin.id)
    db.commit()
    return {"ok": True}


def bay_summary(bay: UnloadingBay) -> dict:
    return {"id": bay.id, "name": bay.bay_name, "supported": bay.supported_crop_types, "max_capacity": float(bay.max_capacity),
            "status": bay.status, "busy": bay.current_submission_id is not None}


@router.get("/bays")
def list_bays(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [bay_summary(bay) for bay in db.scalars(select(UnloadingBay).order_by(UnloadingBay.bay_name)).all()]


@router.post("/bays", status_code=201)
def create_bay(payload: BayCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    bay = UnloadingBay(bay_name=payload.bay_name, supported_crop_types=payload.supported_crop_types, max_capacity=payload.max_capacity, status="available")
    db.add(bay)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A bay with this name already exists")
    queue_service.requeue_after_change(db)
    db.commit()
    return bay_summary(bay)


@router.put("/bays/{bay_id}")
def update_bay(bay_id: int, payload: BayCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    bay = db.get(UnloadingBay, bay_id)
    if bay is None:
        raise HTTPException(status_code=404, detail="Bay not found")
    bay.bay_name, bay.supported_crop_types, bay.max_capacity = payload.bay_name, payload.supported_crop_types, payload.max_capacity
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A bay with this name already exists")
    queue_service.requeue_after_change(db)
    db.commit()
    return bay_summary(bay)


@router.patch("/bays/{bay_id}/status")
def update_bay_status(bay_id: int, payload: BayStatusUpdate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    bay = db.get(UnloadingBay, bay_id)
    if bay is None:
        raise HTTPException(status_code=404, detail="Bay not found")
    if bay.current_submission_id is not None:
        raise HTTPException(status_code=409, detail="Finish the current vehicle before changing this bay")
    bay.status = payload.status
    queue_service.requeue_after_change(db)
    db.commit()
    return bay_summary(bay)


@router.get("/rates")
def get_rates(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"rates": [rate_view(row) for row in sorted(rates_for(db).values(), key=lambda row: row.crop_key)],
            "crops": [{"key": key, "name": crop.en} for key, crop in CATALOG.items()]}


@router.put("/rates")
def post_rates(entries: list[RateEntry], admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    today = local_today()
    for entry in entries:
        if not entry.min_price <= entry.modal_price <= entry.max_price:
            raise HTTPException(status_code=422, detail=f"{crop_label(entry.crop_key)}: keep min ≤ modal ≤ max")
        row = db.scalar(select(DailyRate).where(DailyRate.rate_date == today, DailyRate.crop_key == entry.crop_key))
        if row is None:
            row = DailyRate(rate_date=today, crop_key=entry.crop_key, min_price=entry.min_price, modal_price=entry.modal_price, max_price=entry.max_price)
            db.add(row)
        row.min_price, row.modal_price, row.max_price, row.updated_by = entry.min_price, entry.modal_price, entry.max_price, admin.id
    queue_service.bump_version(db)
    db.commit()
    return {"ok": True}


def settings_view(row) -> dict:
    return {"mandi_name": row.mandi_name, "grace_minutes": row.grace_minutes, "slot_capacity_per_hour": row.slot_capacity_per_hour,
            "open_hour": row.open_hour, "close_hour": row.close_hour, "auto_dispatch": row.auto_dispatch,
            "weights": {**vars(Weights.from_dict(row.weights))}, "fairness_bound": Weights.from_dict(row.weights).fairness_bound}


@router.get("/settings")
def read_settings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return settings_view(get_settings(db))


@router.put("/settings")
def update_settings(payload: SettingsUpdate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.open_hour >= payload.close_hour:
        raise HTTPException(status_code=422, detail="Closing hour must be after opening hour")
    if any(value < 0 for value in payload.weights.values()):
        raise HTTPException(status_code=422, detail="Fairness weights cannot be negative")
    row = get_settings(db)
    for name in ("mandi_name", "grace_minutes", "slot_capacity_per_hour", "open_hour", "close_hour", "auto_dispatch"):
        setattr(row, name, getattr(payload, name))
    row.weights = {**vars(Weights.from_dict(payload.weights))}
    queue_service.requeue_after_change(db)
    db.commit()
    return settings_view(row)


@router.get("/analytics")
def analytics_report(days: int = Query(default=14, ge=1, le=90), _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    report = analytics(db, days)
    report["calibration"] = calibration(db)
    report["includes_demo_data"] = bool(db.scalar(select(func.count(CropSubmission.id)).where(CropSubmission.is_demo.is_(True))))
    return report


def csv_response(filename: str, header: list[str], rows: list[list]) -> Response:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/reports/tokens.csv")
def tokens_report(days: int = Query(default=30, ge=1, le=365), _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = []
    for token in finished_tokens(db, days):
        submission = token.submission
        record = token.unloading_record
        rows.append([token.token_number, crop_label(submission.crop_type), float(submission.quantity), submission.vehicle.vehicle_type,
                     token.assigned_bay.bay_name if token.assigned_bay else "", iso(token.checked_in_at), iso(record.actual_start_time), iso(record.actual_end_time),
                     round(wait_minutes(token) or 0, 1), float(record.actual_duration or 0), float(token.predicted_duration), submission.is_demo])
    return csv_response("mandi-tokens.csv", ["token", "crop", "quintals", "vehicle_type", "bay", "checked_in", "started", "completed", "wait_minutes", "unload_minutes", "predicted_minutes", "demo_data"], rows)


@router.get("/reports/training-data.csv")
def training_data(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Real finished unloads in the exact format ml/regression/train.py --csv expects."""
    rows = []
    for token in finished_tokens(db, 365):
        submission = token.submission
        record = token.unloading_record
        prediction = submission.prediction_record
        features = prediction.feature_snapshot if prediction else None
        if submission.is_demo or record is None or record.actual_duration is None or features is None:
            continue
        rows.append([features.get("crop_type"), features.get("vehicle_type"), features.get("quality"),
                     features.get("quantity"), features.get("vehicle_capacity"), features.get("moisture"),
                     features.get("waiting_vehicles"), features.get("available_bays"), features.get("bay_capacity"),
                     float(record.actual_duration)])
    return csv_response("training-data.csv", ["crop_type", "vehicle_type", "quality", "quantity", "vehicle_capacity", "moisture", "waiting_vehicles", "available_bays", "bay_capacity", "duration_minutes"], rows)


@router.post("/lab/simulate")
def simulate(payload: LabRequest, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Replays the same synthetic day under FIFO and the fairness engine. Nothing touches the live queue."""
    settings = get_settings(db)
    bays = [EngineBay(id=bay.id, name=bay.bay_name, max_capacity=float(bay.max_capacity), supported=list(bay.supported_crop_types))
            for bay in db.scalars(select(UnloadingBay).where(UnloadingBay.status != "maintenance")).all()]
    if not bays:
        bays = [EngineBay(id=index, name=f"Bay {index}", max_capacity=500, supported=["*"]) for index in range(1, LAB_DEFAULT_BAYS + 1)]
    weights = Weights.from_dict({**settings.weights, **(payload.weights or {})})
    return run_lab(bays, weights, vehicles=payload.vehicles, hours=payload.hours, seed=payload.seed)


def require_demo_tools() -> None:
    if not app_settings.demo_tools:
        raise HTTPException(status_code=404, detail="Demo tools are not enabled")


@router.post("/demo/rush", dependencies=[Depends(require_demo_tools)])
def simulate_rush(payload: RushRequest, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    added = demo_service.start_rush(db, payload.count)
    db.commit()
    return {"added": added}


@router.post("/demo/clear", dependencies=[Depends(require_demo_tools)])
def clear_simulation(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    removed = demo_service.clear_live_demo(db)
    db.commit()
    return {"removed": removed}

