"""Scheduler Lab: replays one synthetic day through FIFO and the fairness engine using the same bays."""
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from statistics import mean

from app.core.crops import CATALOG
from app.services.queue_engine import Bay, Job, Weights, is_compatible, order_jobs

START = datetime(2026, 1, 1, 6, tzinfo=timezone.utc)
# Minutes a crop can wait before value starts dropping. These are modelling assumptions for the lab.
SPOILAGE_LIMIT = {"high": 120, "medium": 300, "low": 1440}


def make_arrivals(count: int, hours: float, seed: int) -> list[Job]:
    rng = random.Random(seed)
    crops = list(CATALOG.values())
    jobs = []
    for index in range(1, count + 1):
        crop = rng.choice(crops)
        quantity = round(rng.uniform(15, 140), 1)
        # Arrivals bunch up in the morning, as they do at a real gate.
        arrival = START + timedelta(minutes=abs(rng.gauss(0.3, 0.3)) * hours * 60)
        jobs.append(Job(
            id=index, crop_key=crop.key, category=crop.category, perishability=crop.perishability,
            quantity=quantity, duration=max(8.0, 6 + quantity * crop.minutes_per_quintal),
            entered_at=arrival, moisture=rng.choice([None, 11.0, 12.5, 15.0]),
        ))
    return sorted(jobs, key=lambda job: (job.entered_at, job.id))


def simulate(jobs: list[Job], bays: list[Bay], weights: Weights, *, policy: str) -> dict:
    pending = sorted(jobs, key=lambda job: job.entered_at)
    free_at = {bay.id: START for bay in bays}
    records = []
    waiting: list[Job] = []
    now = START
    while pending or waiting:
        while pending and pending[0].entered_at <= now:
            waiting.append(pending.pop(0))
        if not waiting:
            now = max(now, pending[0].entered_at)
            continue
        ranked = sorted(waiting, key=lambda job: (job.entered_at, job.id)) if policy == "fifo" else [row[0] for row in order_jobs(waiting, now, weights)]
        started = False
        for job in ranked:
            open_bays = [bay for bay in bays if free_at[bay.id] <= now and is_compatible(job, bay)]
            if not open_bays:
                continue
            bay = min(open_bays, key=lambda item: (free_at[item.id], item.name))
            free_at[bay.id] = now + timedelta(minutes=job.duration)
            waiting.remove(job)
            records.append((job, (now - job.entered_at).total_seconds() / 60))
            started = True
        if not started:
            upcoming = [moment for moment in free_at.values() if moment > now]
            if pending:
                upcoming.append(pending[0].entered_at)
            if not upcoming:
                break  # The remaining jobs fit no bay at all.
            now = min(upcoming)
    return summarize(records, unserved=len(waiting), policy=policy)


def summarize(records: list[tuple[Job, float]], *, unserved: int, policy: str) -> dict:
    waits = sorted(wait for _, wait in records)
    perishable = [wait for job, wait in records if job.perishability == "high"]
    spoiled = sum(1 for job, wait in records if wait > SPOILAGE_LIMIT[job.perishability])
    return {
        "policy": policy,
        "served": len(records),
        "unserved": unserved,
        "avg_wait": round(mean(waits), 1) if waits else 0,
        "p90_wait": round(waits[int(len(waits) * 0.9)], 1) if waits else 0,
        "max_wait": round(waits[-1], 1) if waits else 0,
        "avg_perishable_wait": round(mean(perishable), 1) if perishable else 0,
        "over_spoilage_limit": spoiled,
    }


def run_lab(bays: list[Bay], weights: Weights, *, vehicles: int, hours: float, seed: int) -> dict:
    jobs = make_arrivals(vehicles, hours, seed)
    fifo = simulate([replace(job) for job in jobs], bays, weights, policy="fifo")
    smart = simulate([replace(job) for job in jobs], bays, weights, policy="fairness")
    return {"vehicles": vehicles, "hours": hours, "seed": seed, "bays": len(bays), "fairness_bound": weights.fairness_bound,
            "fifo": fifo, "fairness": smart}
