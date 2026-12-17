"""Operational reporting, computed from recorded queue timestamps."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import mean

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.crops import crop_label
from app.models.user import CropSubmission, QueueToken, UnloadingBay
from app.services.queue_service import as_utc, get_settings, utcnow

IST = timezone(timedelta(hours=5, minutes=30))
MIN_FORECAST_SAMPLES = 8


def local_today() -> date:
    return utcnow().astimezone(IST).date()


def wait_minutes(token: QueueToken) -> float | None:
    if token.unloading_record is None or token.checked_in_at is None:
        return None
    return max((as_utc(token.unloading_record.actual_start_time) - as_utc(token.checked_in_at)).total_seconds() / 60, 0)


def finished_tokens(db: Session, days: int) -> list[QueueToken]:
    since = utcnow() - timedelta(days=days)
    return list(db.scalars(
        select(QueueToken)
        .options(selectinload(QueueToken.submission).selectinload(CropSubmission.prediction_record),
                 selectinload(QueueToken.submission).selectinload(CropSubmission.quality_result),
                 selectinload(QueueToken.submission).selectinload(CropSubmission.vehicle),
                 selectinload(QueueToken.unloading_record), selectinload(QueueToken.assigned_bay))
        .where(QueueToken.status == "completed", QueueToken.created_at >= since)
    ).all())


def analytics(db: Session, days: int = 14) -> dict:
    tokens = finished_tokens(db, days)
    today = local_today()
    settings = get_settings(db)
    by_day: dict[date, list[float]] = defaultdict(list)
    crops: Counter = Counter()
    heat: Counter = Counter()
    errors = []
    bay_minutes: Counter = Counter()
    for token in tokens:
        wait = wait_minutes(token)
        arrived = (as_utc(token.checked_in_at) or as_utc(token.created_at)).astimezone(IST)
        heat[(arrived.weekday(), arrived.hour)] += 1
        crops[crop_label(token.submission.crop_type)] += 1
        if wait is not None:
            by_day[arrived.date()].append(wait)
        record = token.submission.prediction_record
        if record and record.actual_duration is not None:
            errors.append(abs(float(record.actual_duration) - float(record.predicted_duration)))
        if token.assigned_bay and token.unloading_record and token.unloading_record.actual_duration is not None:
            bay_minutes[token.assigned_bay.bay_name] += float(token.unloading_record.actual_duration)

    open_minutes = max(settings.close_hour - settings.open_hour, 1) * 60 * max(len(by_day), 1)
    bays = db.scalars(select(UnloadingBay).order_by(UnloadingBay.bay_name)).all()
    waits = [wait for values in by_day.values() for wait in values]
    series = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        values = by_day.get(day, [])
        series.append({"date": day.isoformat(), "vehicles": len(values), "avg_wait": round(mean(values), 1) if values else None})
    return {
        "days": days,
        "served": len(tokens),
        "avg_wait": round(mean(waits), 1) if waits else None,
        "duration_mae": round(mean(errors), 1) if errors else None,
        "daily": series,
        "crops": [{"crop": name, "count": count} for name, count in crops.most_common(8)],
        "heatmap": [{"weekday": weekday, "hour": hour, "count": count} for (weekday, hour), count in heat.items()],
        "bay_utilization": [{"bay": bay.bay_name, "percent": round(min(bay_minutes[bay.bay_name] / open_minutes * 100, 100), 1)} for bay in bays],
    }


def forecast(db: Session) -> dict:
    """Expected wait for each opening hour, learned from recent days, so farmers can avoid the rush."""
    settings = get_settings(db)
    hours: dict[int, list[float]] = defaultdict(list)
    for token in finished_tokens(db, 21):
        wait = wait_minutes(token)
        if wait is not None:
            hours[(as_utc(token.checked_in_at)).astimezone(IST).hour].append(wait)
    rows = [{"hour": hour, "expected_wait": round(mean(hours[hour]), 0) if hours[hour] else None, "samples": len(hours[hour])}
            for hour in range(settings.open_hour, settings.close_hour)]
    known = [row for row in rows if row["samples"] >= 2]
    enough = sum(row["samples"] for row in rows) >= MIN_FORECAST_SAMPLES
    best = min(known, key=lambda row: row["expected_wait"])["hour"] if enough and known else None
    return {"hours": rows if enough else [], "best_hour": best, "samples": sum(row["samples"] for row in rows)}
