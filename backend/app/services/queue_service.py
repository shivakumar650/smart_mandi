"""Database side of the queue: token lifecycle, dispatch, timeouts and the audit trail."""
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from statistics import median

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.core.crops import get_crop
from app.core.config import settings as app_settings
from app.models.user import CropSubmission, Farmer, MandiSetting, Notification, PredictionRecord, QueueEvent, QueueToken, UnloadingBay, UnloadingRecord
from app.services.queue_engine import Bay, Job, Weights, is_compatible, plan_queue, remaining_minutes

ACTIVE_STATUSES = ("booked", "waiting", "called", "unloading")
TICK_SECONDS = 20
BOOKING_LATE_MINUTES = 60
APPROACHING_MINUTES = 15
PUBLIC_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class QueueError(Exception):
    """A queue action that is not allowed right now; the API returns it as a 409."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def get_settings(db: Session) -> MandiSetting:
    row = db.get(MandiSetting, 1)
    if row is None:
        row = MandiSetting(id=1, weights={})
        db.add(row)
        db.flush()
    return row


def bump_version(db: Session) -> None:
    get_settings(db).queue_version += 1


def lock_queue(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7246, 1)"))


def try_lock_queue(db: Session) -> bool:
    if db.get_bind().dialect.name == "postgresql":
        return bool(db.scalar(text("SELECT pg_try_advisory_xact_lock(7246, 1)")))
    return True


def log_event(db: Session, token: QueueToken, kind: str, detail: dict | None = None, actor_id: int | None = None) -> None:
    db.add(QueueEvent(token_id=token.id, kind=kind, detail=detail, actor_id=actor_id, created_at=utcnow()))


def notify(db: Session, token: QueueToken, kind: str, **params) -> None:
    params.setdefault("token", token.token_number)
    farmer = db.get(Farmer, token.submission.farmer_id)
    can_send = (
        app_settings.whatsapp_configured
        and farmer is not None
        and farmer.whatsapp_opt_in
        and not token.submission.is_demo
    )
    db.add(Notification(
        farmer_id=token.submission.farmer_id,
        token_id=token.id,
        kind=kind,
        params=params,
        whatsapp_status="pending" if can_send else "skipped",
        created_at=utcnow(),
    ))


def set_status(token: QueueToken, status: str) -> None:
    token.status = status
    token.submission.status = status


def active_tokens(db: Session, *statuses: str) -> list[QueueToken]:
    db.flush()  # Sessions do not autoflush, and this query filters on statuses that may have just changed.
    return list(db.scalars(
        select(QueueToken)
        .options(
            selectinload(QueueToken.submission).selectinload(CropSubmission.vehicle),
            selectinload(QueueToken.submission).selectinload(CropSubmission.quality_result),
            selectinload(QueueToken.unloading_record),
        )
        .where(QueueToken.status.in_(statuses or ACTIVE_STATUSES))
        .order_by(QueueToken.id)
    ).all())


def calibration(db: Session) -> dict:
    """Learns from finished unloads how far off the predictions run, so ETAs correct themselves."""
    rows = db.execute(
        select(PredictionRecord.predicted_duration, PredictionRecord.actual_duration)
        .where(PredictionRecord.actual_duration.is_not(None))
        .order_by(PredictionRecord.id.desc()).limit(40)
    ).all()
    pairs = [(float(predicted), float(actual)) for predicted, actual in rows if float(predicted) > 0]
    if len(pairs) < 5:
        return {"speed_factor": 1.0, "spread_ratio": 0.25, "samples": len(pairs)}
    speed = max(0.5, min(2.0, median(actual / predicted for predicted, actual in pairs)))
    spread = sum(abs(actual - predicted * speed) for predicted, actual in pairs) / sum(predicted * speed for predicted, _ in pairs)
    return {"speed_factor": round(speed, 3), "spread_ratio": round(max(0.1, min(spread, 0.6)), 3), "samples": len(pairs)}


def job_for(token: QueueToken) -> Job:
    submission = token.submission
    crop = get_crop(submission.crop_type)
    return Job(
        id=token.id,
        crop_key=crop.key if crop.key != "other" else submission.crop_type,
        category=crop.category,
        perishability=crop.perishability,
        quantity=float(submission.quantity),
        duration=float(token.predicted_duration),
        entered_at=as_utc(token.checked_in_at) or as_utc(token.created_at),
        moisture=float(submission.moisture_reading) if submission.moisture_reading is not None else None,
        boost_minutes=token.boost_minutes,
        no_show_count=token.no_show_count,
        perishability_verified=submission.crop_check in ("match", "confirmed"),
    )


def engine_bays(db: Session, now: datetime, speed: float) -> list[Bay]:
    bays = db.scalars(select(UnloadingBay).order_by(UnloadingBay.id)).all()
    holders = {token.submission_id: token for token in active_tokens(db, "called", "unloading")}
    result = []
    for bay in bays:
        holder = holders.get(bay.current_submission_id)
        free_at = now
        if holder is not None:
            started = as_utc(holder.unloading_record.actual_start_time) if holder.unloading_record else None
            free_at = now + timedelta(minutes=remaining_minutes(started, float(holder.predicted_duration), now, speed))
        result.append(Bay(id=bay.id, name=bay.bay_name, max_capacity=float(bay.max_capacity),
                          supported=list(bay.supported_crop_types), available=bay.status != "maintenance", free_at=free_at))
    return result


def reschedule(db: Session, *, now: datetime | None = None) -> bool:
    """Recomputes every waiting vehicle's position, bay and start time. Returns True if the order changed."""
    now = now or utcnow()
    settings = get_settings(db)
    speed = calibration(db)["speed_factor"]
    waiting = active_tokens(db, "waiting")
    plan = plan_queue([job_for(token) for token in waiting], engine_bays(db, now, speed), now,
                      Weights.from_dict(settings.weights), speed_factor=speed)
    slots = plan.by_job()
    changed = False
    for token in waiting:
        slot = slots[token.id]
        changed = changed or token.queue_position != slot.position or token.assigned_bay_id != slot.bay_id
        token.queue_position = slot.position
        token.assigned_bay_id = slot.bay_id
        token.scheduled_start = slot.start
        token.estimated_waiting_time = slot.wait_minutes
        token.priority_score = slot.score
        token.priority_breakdown = slot.breakdown
    db.flush()
    return changed


def dispatch_free_bays(db: Session, *, now: datetime | None = None, actor_id: int | None = None) -> int:
    """Calls the next vehicle for every bay that has just become free."""
    now = now or utcnow()
    calls = 0
    waiting = sorted(active_tokens(db, "waiting"), key=lambda token: token.queue_position or 10**9)
    for token in waiting:
        if token.assigned_bay_id is None or as_utc(token.scheduled_start) is None or as_utc(token.scheduled_start) > now:
            continue
        bay = db.get(UnloadingBay, token.assigned_bay_id)
        if bay.current_submission_id is None and bay.status == "available":
            _call(db, token, bay, now, actor_id)
            calls += 1
    if calls:
        reschedule(db, now=now)
    return calls


def _call(db: Session, token: QueueToken, bay: UnloadingBay, now: datetime, actor_id: int | None) -> None:
    set_status(token, "called")
    token.called_at = now
    token.assigned_bay_id = bay.id
    token.queue_position = None
    bay.status = "occupied"
    bay.current_submission_id = token.submission_id
    log_event(db, token, "called", {"bay": bay.bay_name}, actor_id)
    notify(db, token, "called", bay=bay.bay_name)


def _release_bay(db: Session, token: QueueToken) -> None:
    bay = db.scalar(select(UnloadingBay).where(UnloadingBay.current_submission_id == token.submission_id))
    if bay is not None:
        bay.current_submission_id = None
        bay.status = "available"
        db.flush()


def _after_change(db: Session, *, now: datetime | None = None, actor_id: int | None = None) -> None:
    now = now or utcnow()
    db.flush()
    reschedule(db, now=now)
    if get_settings(db).auto_dispatch:
        dispatch_free_bays(db, now=now, actor_id=actor_id)
    bump_version(db)


def new_public_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(PUBLIC_CODE_ALPHABET) for _ in range(6))
        if db.scalar(select(QueueToken.id).where(QueueToken.public_code == code)) is None:
            return code


def create_token(db: Session, submission: CropSubmission, *, booked_for: datetime | None = None, now: datetime | None = None) -> QueueToken:
    if submission.prediction_record is None:
        raise ValueError("Cannot schedule a submission without a duration prediction")
    lock_queue(db)
    now = now or utcnow()
    token = QueueToken(
        token_number=f"MND-{now.year}-{submission.id:04d}",
        submission_id=submission.id,
        status="booked" if booked_for else "waiting",
        predicted_duration=float(submission.prediction_record.predicted_duration),
        public_code=new_public_code(db),
        booked_for=booked_for,
        checked_in_at=None if booked_for else now,
        created_at=now,
    )
    db.add(token)
    db.flush()
    submission.queue_token = token
    submission.status = token.status
    log_event(db, token, "booked" if booked_for else "checked_in", {"booked_for": booked_for.isoformat()} if booked_for else None)
    if booked_for:
        notify(db, token, "booked", arrival_time=booked_for.isoformat())
    _after_change(db, now=now)
    return token


def check_in(db: Session, token: QueueToken, *, actor_id: int | None = None, now: datetime | None = None) -> None:
    lock_queue(db)
    if token.status != "booked":
        raise QueueError("Only a booked token can be checked in")
    now = now or utcnow()
    set_status(token, "waiting")
    token.checked_in_at = now
    log_event(db, token, "checked_in", None, actor_id)
    _after_change(db, now=now, actor_id=actor_id)


def call_token(db: Session, token: QueueToken, *, bay_id: int | None = None, actor_id: int | None = None) -> None:
    lock_queue(db)
    if token.status != "waiting":
        raise QueueError("Only a waiting vehicle can be called")
    now = utcnow()
    bay = db.get(UnloadingBay, bay_id or token.assigned_bay_id) if (bay_id or token.assigned_bay_id) else None
    if bay is None:
        raise QueueError("No compatible bay is assigned to this token")
    if bay.status != "available" or bay.current_submission_id is not None:
        raise QueueError(f"{bay.bay_name} is not free yet")
    engine_bay = Bay(id=bay.id, name=bay.bay_name, max_capacity=float(bay.max_capacity), supported=list(bay.supported_crop_types))
    if not is_compatible(job_for(token), engine_bay):
        raise QueueError(f"{bay.bay_name} cannot accept this crop or load")
    _call(db, token, bay, now, actor_id)
    _after_change(db, now=now, actor_id=actor_id)


def call_next_for_bay(db: Session, bay: UnloadingBay, *, actor_id: int | None = None) -> QueueToken:
    lock_queue(db)
    if bay.status != "available" or bay.current_submission_id is not None:
        raise QueueError(f"{bay.bay_name} is not free yet")
    reschedule(db)
    engine_bay = Bay(id=bay.id, name=bay.bay_name, max_capacity=float(bay.max_capacity), supported=list(bay.supported_crop_types))
    ranked = sorted(active_tokens(db, "waiting"), key=lambda token: token.queue_position or 10**9)
    token = next((row for row in ranked if is_compatible(job_for(row), engine_bay)), None)
    if token is None:
        raise QueueError("No waiting vehicle fits this bay")
    now = utcnow()
    _call(db, token, bay, now, actor_id)
    _after_change(db, now=now, actor_id=actor_id)
    return token


def start_unloading(db: Session, token: QueueToken, *, actor_id: int | None = None) -> None:
    lock_queue(db)
    if token.status != "called":
        raise QueueError("Only a called vehicle can start unloading")
    set_status(token, "unloading")
    db.add(UnloadingRecord(token_id=token.id, actual_start_time=utcnow(), operator_id=actor_id))
    log_event(db, token, "started", None, actor_id)
    _after_change(db, actor_id=actor_id)


def complete_unloading(db: Session, token: QueueToken, *, actor_id: int | None = None, now: datetime | None = None) -> None:
    lock_queue(db)
    if token.status != "unloading" or token.unloading_record is None:
        raise QueueError("Only an unloading vehicle can be completed")
    now = now or utcnow()
    record = token.unloading_record
    record.actual_end_time = now
    record.actual_duration = round(max((now - as_utc(record.actual_start_time)).total_seconds() / 60, 0.01), 2)
    token.submission.prediction_record.actual_duration = record.actual_duration
    set_status(token, "completed")
    token.queue_position = None
    _release_bay(db, token)
    log_event(db, token, "completed", {"minutes": float(record.actual_duration)}, actor_id)
    notify(db, token, "completed", minutes=round(float(record.actual_duration)))
    _after_change(db, now=now, actor_id=actor_id)


def miss_call(db: Session, token: QueueToken, *, actor_id: int | None = None, now: datetime | None = None) -> None:
    """First miss sends the vehicle back to the queue with a penalty; a second miss closes the token."""
    now = now or utcnow()
    if token.status != "called":
        raise QueueError("Only a called vehicle can be marked as missed")
    _release_bay(db, token)
    token.no_show_count += 1
    token.called_at = None
    if token.no_show_count >= 2:
        set_status(token, "no_show")
        token.queue_position = None
        token.assigned_bay_id = None
        log_event(db, token, "no_show", None, actor_id)
        notify(db, token, "no_show")
    else:
        set_status(token, "waiting")
        log_event(db, token, "missed_call", None, actor_id)
        notify(db, token, "missed_call")


def mark_missed(db: Session, token: QueueToken, *, actor_id: int | None = None) -> None:
    lock_queue(db)
    miss_call(db, token, actor_id=actor_id)
    _after_change(db, actor_id=actor_id)


def boost(db: Session, token: QueueToken, minutes: int, reason: str, *, actor_id: int) -> None:
    lock_queue(db)
    if token.status != "waiting":
        raise QueueError("Only a waiting vehicle can be given priority")
    token.boost_minutes = minutes
    token.boost_reason = reason if minutes else None
    log_event(db, token, "boosted", {"minutes": minutes, "reason": reason}, actor_id)
    _after_change(db, actor_id=actor_id)


def cancel(db: Session, token: QueueToken, *, actor_id: int | None = None, reason: str | None = None) -> None:
    lock_queue(db)
    if token.status not in ("booked", "waiting", "called"):
        raise QueueError("This token can no longer be cancelled")
    _release_bay(db, token)
    set_status(token, "cancelled")
    token.queue_position = None
    token.assigned_bay_id = None
    log_event(db, token, "cancelled", {"reason": reason} if reason else None, actor_id)
    _after_change(db, actor_id=actor_id)


def requeue_after_change(db: Session, *, actor_id: int | None = None) -> None:
    """Used after a bay or setting edit, which can change every waiting vehicle's slot."""
    lock_queue(db)
    _after_change(db, actor_id=actor_id)


def tick(db: Session, *, force: bool = False, now: datetime | None = None, hook: Callable[[Session, datetime], bool] | None = None) -> bool:
    """Advance queue timeouts and reminders; both the worker and live polling may call this."""
    now = now or utcnow()
    settings = get_settings(db)
    last = as_utc(settings.last_tick_at)
    if not force and last is not None and (now - last).total_seconds() < TICK_SECONDS:
        return False
    if not try_lock_queue(db):
        return False
    settings.last_tick_at = now
    grace = timedelta(minutes=settings.grace_minutes)
    changed = False
    for token in active_tokens(db, "called"):
        if as_utc(token.called_at) + grace < now:
            miss_call(db, token, now=now)
            changed = True
    for token in active_tokens(db, "booked"):
        if as_utc(token.booked_for) + timedelta(minutes=BOOKING_LATE_MINUTES) < now:
            set_status(token, "no_show")
            log_event(db, token, "no_show", {"reason": "booking_expired"})
            notify(db, token, "no_show")
            changed = True
    db.flush()
    if hook is not None:
        changed = hook(db, now) or changed
    changed = reschedule(db, now=now) or changed
    if settings.auto_dispatch and dispatch_free_bays(db, now=now):
        changed = True
    notified = {row for row in db.scalars(select(Notification.token_id).where(Notification.kind == "approaching"))}
    for token in active_tokens(db, "waiting"):
        wait = token.estimated_waiting_time
        if wait is not None and float(wait) <= APPROACHING_MINUTES and token.id not in notified:
            notify(db, token, "approaching", minutes=round(float(wait)), bay=token.assigned_bay.bay_name if token.assigned_bay else None)
    reminded = {row for row in db.scalars(select(Notification.token_id).where(Notification.kind == "booking_reminder"))}
    for token in active_tokens(db, "booked"):
        arrival = as_utc(token.booked_for)
        if arrival is not None and token.id not in reminded and timedelta(0) < arrival - now <= timedelta(hours=1):
            notify(db, token, "booking_reminder", arrival_time=arrival.isoformat())
    if changed:
        settings.queue_version += 1
    db.commit()
    return changed
