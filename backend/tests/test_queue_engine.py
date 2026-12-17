from datetime import datetime, timedelta, timezone

from app.services.queue_engine import Bay, Job, Weights, is_compatible, order_jobs, plan_queue, remaining_minutes, score_job
from app.services.simulator import run_lab

NOW = datetime(2026, 3, 1, 8, tzinfo=timezone.utc)
WEIGHTS = Weights()


def job(id, *, minutes_ago=0, crop="wheat", category="grain", perish="low", quantity=50.0, duration=20.0, **extra):
    return Job(id=id, crop_key=crop, category=category, perishability=perish, quantity=quantity, duration=duration,
               entered_at=NOW - timedelta(minutes=minutes_ago), **extra)


def bay(id, name=None, capacity=500.0, supported=("*",), **extra):
    return Bay(id=id, name=name or f"Bay {id}", max_capacity=capacity, supported=list(supported), **extra)


def test_equal_vehicles_stay_first_come_first_served():
    ranked = order_jobs([job(1, minutes_ago=5), job(2, minutes_ago=30), job(3, minutes_ago=15)], NOW, WEIGHTS)
    assert [row[0].id for row in ranked] == [2, 3, 1]


def test_perishable_crop_moves_ahead_of_recent_grain():
    ranked = order_jobs([job(1, minutes_ago=20), job(2, minutes_ago=5, crop="tomato", category="vegetable", perish="high")], NOW, WEIGHTS)
    assert ranked[0][0].id == 2


def test_fairness_bound_stops_a_late_arrival_overtaking():
    bound = WEIGHTS.fairness_bound
    best_possible = job(2, crop="tomato", category="vegetable", perish="high", quantity=5, moisture=20.0)
    assert score_job(best_possible, NOW, WEIGHTS)[0] == bound
    plain = job(1, minutes_ago=bound + 1)
    assert order_jobs([plain, best_possible], NOW, WEIGHTS)[0][0].id == 1


def test_unverified_crop_earns_no_perishable_bonus():
    claimed = job(1, crop="tomato", category="vegetable", perish="high", perishability_verified=False)
    assert all(part["key"] != "perishable_high" for part in score_job(claimed, NOW, WEIGHTS)[1])


def test_missed_call_lowers_priority_and_boost_raises_it():
    ranked = order_jobs([job(1, minutes_ago=30, no_show_count=1), job(2, minutes_ago=10), job(3, boost_minutes=60)], NOW, WEIGHTS)
    assert [row[0].id for row in ranked] == [3, 2, 1]


def test_jobs_run_in_parallel_across_bays():
    plan = plan_queue([job(1, minutes_ago=3), job(2, minutes_ago=2), job(3, minutes_ago=1)], [bay(1), bay(2)], NOW, WEIGHTS)
    slots = plan.by_job()
    assert slots[1].wait_minutes == 0 and slots[2].wait_minutes == 0
    assert slots[3].wait_minutes == 20


def test_occupied_bay_still_gives_an_eta():
    occupied = bay(1, free_at=NOW + timedelta(minutes=12))
    assert plan_queue([job(1)], [occupied], NOW, WEIGHTS).by_job()[1].wait_minutes == 12


def test_bay_compatibility_uses_crop_category_and_capacity():
    assert is_compatible(job(1, crop="wheat", category="grain"), bay(1, supported=["grain"]))
    assert is_compatible(job(1, crop="wheat", category="grain"), bay(1, supported=["Wheat"]))
    assert not is_compatible(job(1, crop="tomato", category="vegetable"), bay(1, supported=["grain"]))
    assert not is_compatible(job(1, quantity=900), bay(1))


def test_no_compatible_bay_keeps_position_without_a_slot():
    slot = plan_queue([job(1)], [bay(1, available=False)], NOW, WEIGHTS).by_job()[1]
    assert slot.position == 1 and slot.bay_id is None and slot.start is None


def test_speed_factor_scales_following_slots():
    plan = plan_queue([job(1, minutes_ago=2), job(2)], [bay(1)], NOW, WEIGHTS, speed_factor=1.5)
    assert plan.by_job()[2].wait_minutes == 30


def test_remaining_minutes_counts_down_and_has_a_floor():
    assert remaining_minutes(NOW - timedelta(minutes=5), 20, NOW) == 15
    assert remaining_minutes(NOW - timedelta(minutes=50), 20, NOW) == 2
    assert remaining_minutes(None, 20, NOW, 1.5) == 30


def test_weights_ignore_unknown_keys():
    assert Weights.from_dict({"small_load": "5", "nonsense": 1}).small_load == 5


def test_lab_is_deterministic_and_serves_every_vehicle():
    bays = [bay(1), bay(2), bay(3)]
    first = run_lab(bays, WEIGHTS, vehicles=60, hours=8, seed=7)
    assert first == run_lab(bays, WEIGHTS, vehicles=60, hours=8, seed=7)
    assert first["fifo"]["served"] == first["fairness"]["served"] == 60


def test_lab_protects_perishables_under_load():
    result = run_lab([bay(1), bay(2)], WEIGHTS, vehicles=80, hours=6, seed=3)
    assert result["fairness"]["avg_perishable_wait"] < result["fifo"]["avg_perishable_wait"]
