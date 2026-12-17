"""Pure queue logic with no database access, so the live queue and the Scheduler Lab share one engine.

Priority is measured in minutes. Every vehicle earns one point per minute waited and may also hold
bounded bonuses. Because the bonuses are capped, a vehicle that checked in more than `fairness_bound`
minutes after you can never overtake you. Only a logged operator boost can exceed that bound.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

MIN_REMAINING_MINUTES = 2.0


@dataclass(frozen=True)
class Weights:
    perishable_high: float = 40
    perishable_medium: float = 15
    moisture_risk: float = 10
    small_load: float = 10
    rejoin_penalty: float = 30
    moisture_threshold: float = 14
    small_load_quintals: float = 25

    @property
    def fairness_bound(self) -> float:
        return self.perishable_high + self.moisture_risk + self.small_load

    @classmethod
    def from_dict(cls, values: dict | None) -> "Weights":
        known = {key: float(value) for key, value in (values or {}).items() if key in cls.__dataclass_fields__}
        return cls(**known)


@dataclass
class Job:
    id: int
    crop_key: str
    category: str
    perishability: str
    quantity: float
    duration: float
    entered_at: datetime
    moisture: float | None = None
    boost_minutes: int = 0
    no_show_count: int = 0
    perishability_verified: bool = True


@dataclass
class Bay:
    id: int
    name: str
    max_capacity: float
    supported: list[str]
    available: bool = True
    free_at: datetime | None = None


@dataclass
class Slot:
    job: Job
    position: int
    score: float
    breakdown: list[dict]
    bay_id: int | None = None
    start: datetime | None = None
    wait_minutes: float | None = None


@dataclass
class Plan:
    slots: list[Slot] = field(default_factory=list)

    def by_job(self) -> dict[int, Slot]:
        return {slot.job.id: slot for slot in self.slots}


def is_compatible(job: Job, bay: Bay) -> bool:
    if job.quantity > bay.max_capacity:
        return False
    supported = {str(entry).casefold() for entry in bay.supported}
    return bool(supported & {"*", job.crop_key.casefold(), job.category.casefold()})


def score_job(job: Job, now: datetime, weights: Weights) -> tuple[float, list[dict]]:
    waited = max((now - job.entered_at).total_seconds() / 60, 0)
    parts = [{"key": "waiting_time", "minutes": round(waited, 1)}]
    if job.perishability_verified:
        if job.perishability == "high":
            parts.append({"key": "perishable_high", "minutes": weights.perishable_high})
        elif job.perishability == "medium":
            parts.append({"key": "perishable_medium", "minutes": weights.perishable_medium})
    if job.moisture is not None and job.moisture >= weights.moisture_threshold:
        parts.append({"key": "moisture_risk", "minutes": weights.moisture_risk})
    if job.quantity <= weights.small_load_quintals:
        parts.append({"key": "small_load", "minutes": weights.small_load})
    if job.boost_minutes:
        parts.append({"key": "operator_boost", "minutes": job.boost_minutes})
    if job.no_show_count:
        parts.append({"key": "missed_call", "minutes": -weights.rejoin_penalty * job.no_show_count})
    return round(sum(part["minutes"] for part in parts), 2), parts


def order_jobs(jobs: list[Job], now: datetime, weights: Weights) -> list[tuple[Job, float, list[dict]]]:
    scored = [(job, *score_job(job, now, weights)) for job in jobs]
    return sorted(scored, key=lambda row: (-row[1], row[0].entered_at, row[0].id))


def plan_queue(jobs: list[Job], bays: list[Bay], now: datetime, weights: Weights, *, speed_factor: float = 1.0) -> Plan:
    """List-schedule jobs in priority order, giving each the compatible bay that frees up first."""
    free_at = {bay.id: max(bay.free_at or now, now) for bay in bays if bay.available}
    plan = Plan()
    for position, (job, score, breakdown) in enumerate(order_jobs(jobs, now, weights), 1):
        slot = Slot(job=job, position=position, score=score, breakdown=breakdown)
        candidates = [bay for bay in bays if bay.available and is_compatible(job, bay)]
        if candidates:
            chosen = min(candidates, key=lambda bay: (free_at[bay.id], bay.name.casefold()))
            slot.bay_id = chosen.id
            slot.start = free_at[chosen.id]
            slot.wait_minutes = round((slot.start - now).total_seconds() / 60, 2)
            free_at[chosen.id] = slot.start + timedelta(minutes=job.duration * speed_factor)
        plan.slots.append(slot)
    return plan


def remaining_minutes(started_at: datetime | None, duration: float, now: datetime, speed_factor: float = 1.0) -> float:
    """Work left on an active bay. A running job past its estimate still holds the bay for a short while."""
    expected = duration * speed_factor
    if started_at is None:
        return expected
    elapsed = (now - started_at).total_seconds() / 60
    return max(expected - elapsed, MIN_REMAINING_MINUTES)
