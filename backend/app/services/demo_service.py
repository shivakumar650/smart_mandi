"""Seeds believable activity for demos. Every record is flagged is_demo so it can never pass as real data."""
import random
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.crops import CATALOG
from app.core.security import UNUSABLE_PASSWORD
from app.models.user import CropQualityResult, CropSubmission, Farmer, PredictionRecord, QueueEvent, QueueToken, UnloadingBay, UnloadingRecord, User, Vehicle
from app.services import queue_service
from app.services.analytics_service import IST
from app.services.queue_service import as_utc, bump_version, lock_queue, utcnow
from app.services.regression_service import catalog_estimate

DEMO_VILLAGES = ["Rampur", "Sohna", "Kheri", "Badli", "Pataudi", "Nuh", "Hodal", "Palwal"]
DEMO_NAMES = ["Ramesh Kumar", "Suresh Yadav", "Harpal Singh", "Sunita Devi", "Mahesh Chand", "Balwan Saini", "Geeta Rani", "Om Prakash", "Rajbir Jat", "Kamla Devi"]
AUTOPILOT_START_DELAY = timedelta(seconds=40)
AUTOPILOT_UNLOAD_TIME = timedelta(minutes=2)
AUTOPILOT_MIN_WAITING = 4
AUTOPILOT_TOP_UP = 3
# Arrivals per hour in a mandi day: a sharp morning peak and a smaller evening one.
HOUR_WEIGHTS = {6: 3, 7: 6, 8: 9, 9: 10, 10: 8, 11: 5, 12: 3, 13: 2, 14: 2, 15: 3, 16: 4, 17: 5, 18: 3, 19: 1}


def idle_demo_vehicle(db: Session) -> Vehicle | None:
    """Reuses simulated drivers, so a demo left running does not grow the database forever."""
    busy = select(CropSubmission.vehicle_id).join(QueueToken).where(QueueToken.status.in_(queue_service.ACTIVE_STATUSES))
    return db.scalar(
        select(Vehicle).join(Farmer).join(User)
        .where(User.hashed_password == UNUSABLE_PASSWORD, Vehicle.id.not_in(busy))
        .order_by(func.random()).limit(1)
    )


def demo_farmer(db: Session, rng: random.Random) -> Vehicle:
    index = rng.randrange(10_000, 99_999)
    while db.scalar(select(User.id).where(User.mobile == f"91{index:08d}")) is not None:
        index += 1
    # Simulated drivers get no usable password, so nobody can sign in as them.
    user = User(name=rng.choice(DEMO_NAMES), mobile=f"91{index:08d}", hashed_password=UNUSABLE_PASSWORD, role="farmer")
    user.farmer = Farmer(village=rng.choice(DEMO_VILLAGES), district="Gurugram")
    vehicle = Vehicle(registration_number=f"HR26 D {index}", vehicle_type=rng.choice(["Tractor", "Tractor", "Mini Truck", "Truck"]), capacity=200)
    user.farmer.vehicles.append(vehicle)
    db.add(user)
    db.flush()
    return vehicle


def submission_for(vehicle: Vehicle, crop_key: str, quantity: float, moisture: float | None, created_at) -> CropSubmission:
    crop = CATALOG[crop_key]
    duration = round(catalog_estimate({"quantity": quantity, "crop_type": crop.key}), 2)
    submission = CropSubmission(farmer_id=vehicle.farmer_id, vehicle_id=vehicle.id, crop_type=crop.key, quantity=quantity, moisture_reading=moisture,
                                status="waiting", crop_check="match", is_demo=True, created_at=created_at)
    submission.quality_result = CropQualityResult(predicted_quality="Unclassified", model_version="demo", inference_source="demo_data",
                                                  identified_crop=crop.key, identified_confidence=None, crop_candidates=[])
    submission.prediction_record = PredictionRecord(predicted_duration=duration, model_version="demo", training_data_source="demo_data")
    return submission


def start_rush(db: Session, count: int) -> int:
    queue_service.get_settings(db).autopilot = True
    return add_arrivals(db, count)


def add_arrivals(db: Session, count: int, *, seed: int | None = None) -> int:
    rng = random.Random(seed)
    crops = list(CATALOG)
    for _ in range(count):
        vehicle = idle_demo_vehicle(db) or demo_farmer(db, rng)
        submission = submission_for(vehicle, rng.choice(crops), round(rng.uniform(12, 120), 1), rng.choice([None, 11.0, 12.5, 15.0]), utcnow())
        db.add(submission)
        db.flush()
        queue_service.create_token(db, submission)
    return count


def autopilot(db: Session, now: datetime) -> bool:
    """Keeps a demo mandi moving with nobody at the controls. Only ever touches simulated vehicles."""
    if not queue_service.get_settings(db).autopilot:
        return False
    rng = random.Random()
    moved = False
    live = [token for token in queue_service.active_tokens(db, "waiting", "called", "unloading") if token.submission.is_demo]
    for token in live:
        if token.status == "called" and as_utc(token.called_at) + AUTOPILOT_START_DELAY < now:
            queue_service.start_unloading(db, token)
            moved = True
        elif token.status == "unloading" and as_utc(token.unloading_record.actual_start_time) + AUTOPILOT_UNLOAD_TIME < now:
            queue_service.complete_unloading(db, token, now=now)
            # The clock is sped up for the demo, so record a believable time. Otherwise the fast
            # unloads would teach the ETA calibration that every unload takes two minutes.
            actual = round(float(token.predicted_duration) * rng.uniform(0.9, 1.3), 2)
            token.unloading_record.actual_duration = actual
            token.submission.prediction_record.actual_duration = actual
            moved = True
    if sum(token.status == "waiting" for token in live) < AUTOPILOT_MIN_WAITING:
        add_arrivals(db, AUTOPILOT_TOP_UP)
        moved = True
    return moved


def tick_hook() -> Callable[[Session, datetime], bool] | None:
    return autopilot if settings.demo_tools else None


def clear_live_demo(db: Session) -> int:
    """Stops the simulation and removes its vehicles. Finished history stays for the analytics."""
    lock_queue(db)
    queue_service.get_settings(db).autopilot = False
    rows = db.scalars(
        select(QueueToken).join(CropSubmission)
        .options(selectinload(QueueToken.submission))
        .where(CropSubmission.is_demo.is_(True), QueueToken.status.in_(queue_service.ACTIVE_STATUSES))
    ).all()
    for token in rows:
        bay = db.scalar(select(UnloadingBay).where(UnloadingBay.current_submission_id == token.submission_id))
        if bay is not None:
            bay.current_submission_id = None
            bay.status = "available"
        db.flush()
        db.delete(token.submission)
    db.flush()
    queue_service.requeue_after_change(db)
    return len(rows)


def seed_history(db: Session, *, days: int = 14, seed: int = 11) -> int:
    """Backfills finished unloads so analytics, ETA calibration and the forecast have something to show.

    Writes in one batch per day and commits each, so a remote database stays usable while this runs.
    """
    rng = random.Random(seed)
    now = utcnow().astimezone(IST)
    bays = db.scalars(select(UnloadingBay)).all()
    vehicles = [demo_farmer(db, rng) for _ in range(6)]
    db.commit()
    hours, weights = zip(*HOUR_WEIGHTS.items())
    created = 0
    for offset in range(days, 0, -1):
        day = now - timedelta(days=offset)
        rows = []
        for _ in range(rng.randint(14, 24)):
            hour = rng.choices(hours, weights)[0]
            arrived = as_utc(day.replace(hour=hour, minute=rng.randrange(60), second=0, microsecond=0))
            crop = rng.choice(list(CATALOG.values()))
            quantity = round(rng.uniform(15, 130), 1)
            rows.append((hour, arrived, submission_for(rng.choice(vehicles), crop.key, quantity, rng.choice([None, 11.5, 13.0, 15.0]), arrived)))
        db.add_all(submission for _, _, submission in rows)
        db.flush()
        tokens = []
        for hour, arrived, submission in rows:
            # Busier hours wait longer. The numbers are illustrative, not observed.
            wait = max(2.0, rng.gauss(HOUR_WEIGHTS[hour] * 5.5, 7))
            started = arrived + timedelta(minutes=wait)
            actual = max(5.0, float(submission.prediction_record.predicted_duration) * rng.gauss(1.08, 0.14))
            submission.prediction_record.actual_duration = round(actual, 2)
            submission.status = "completed"
            token = QueueToken(
                token_number=f"MND-{arrived.year}-{submission.id:04d}", submission_id=submission.id, status="completed",
                predicted_duration=submission.prediction_record.predicted_duration, public_code=secrets.token_hex(4).upper(),
                checked_in_at=arrived, called_at=started - timedelta(minutes=2), created_at=arrived, assigned_bay_id=rng.choice(bays).id if bays else None,
            )
            tokens.append((token, started, actual))
        db.add_all(token for token, _, _ in tokens)
        db.flush()
        for token, started, actual in tokens:
            db.add(UnloadingRecord(token_id=token.id, actual_start_time=started, actual_end_time=started + timedelta(minutes=actual), actual_duration=round(actual, 2)))
            db.add(QueueEvent(token_id=token.id, kind="completed", detail={"minutes": round(actual, 1)}, created_at=as_utc(started + timedelta(minutes=actual))))
        db.commit()
        created += len(rows)
    bump_version(db)
    db.commit()
    return created
