"""Sets up a working mandi: bays, posted rates, settings and, optionally, demo history.

    python -m app.seed                 bays, rates and settings only
    python -m app.seed --demo          also adds demo farmers, history and a live queue
"""
import argparse
import os

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.user import DailyRate, Farmer, UnloadingBay, User, Vehicle
from app.services import demo_service
from app.services.analytics_service import local_today
from app.services.queue_service import bump_version, get_settings

BAYS = [
    ("Grain Bay A", ["grain", "oilseed", "pulse"], 400),
    ("Grain Bay B", ["grain", "oilseed", "pulse"], 400),
    ("Veg Bay 1", ["vegetable", "fruit"], 200),
    ("Veg Bay 2", ["vegetable", "fruit"], 200),
    ("General Bay", ["*"], 600),
]
# Sample rates in rupees per quintal, for demonstrating the rate board only. Operators post real ones.
DEMO_RATES = {
    "wheat": (2350, 2425, 2510), "rice": (2150, 2300, 2480), "maize": (1850, 2050, 2200), "bajra": (2300, 2500, 2700),
    "mustard": (5300, 5650, 5900), "soybean": (4200, 4600, 4950), "gram": (5200, 5500, 5800), "cotton": (6800, 7200, 7500),
    "tomato": (900, 1400, 2100), "onion": (1000, 1500, 2200), "potato": (800, 1150, 1500), "cauliflower": (700, 1200, 1800),
}


def seed_mandi(db) -> None:
    get_settings(db)
    if db.scalar(select(UnloadingBay.id).limit(1)) is None:
        for name, supported, capacity in BAYS:
            db.add(UnloadingBay(bay_name=name, supported_crop_types=supported, max_capacity=capacity, status="available"))
    today = local_today()
    if db.scalar(select(DailyRate.id).limit(1)) is None:
        for crop, (low, modal, high) in DEMO_RATES.items():
            db.add(DailyRate(rate_date=today, crop_key=crop, min_price=low, modal_price=modal, max_price=high))
    db.flush()


def seed_operator(db) -> None:
    email = os.environ.get("OPERATOR_EMAIL", "").strip().lower()
    password = os.environ.get("OPERATOR_PASSWORD", "")
    if email and password and db.scalar(select(User.id).where(User.email == email)) is None:
        db.add(User(name="Mandi Operator", email=email, hashed_password=hash_password(password), role="admin"))
        db.flush()


def seed_demo_farmer(db) -> None:
    password = os.environ.get("DEMO_FARMER_PASSWORD") or os.urandom(18).hex()
    user = User(name="Demo Farmer", mobile=settings.demo_farmer_mobile, hashed_password=hash_password(password), role="farmer")
    user.farmer = Farmer(village="Rampur", district="Gurugram")
    user.farmer.vehicles.append(Vehicle(registration_number="HR26 DEMO 01", vehicle_type="Tractor", capacity=120))
    user.farmer.vehicles.append(Vehicle(registration_number="HR26 DEMO 02", vehicle_type="Mini Truck", capacity=60))
    db.add(user)
    db.flush()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--live", type=int, default=9, help="vehicles to place in the live queue with --demo")
    args = parser.parse_args()
    with SessionLocal() as db:
        seed_mandi(db)
        seed_operator(db)
        db.commit()  # The app needs these rows, so a slow demo seed must not hold them back.
        already_seeded = db.scalar(select(User.id).where(User.mobile == settings.demo_farmer_mobile)) is not None
        if args.demo and not already_seeded:
            seed_demo_farmer(db)
            db.commit()
            print("history rows", demo_service.seed_history(db))
            demo_service.add_arrivals(db, args.live, seed=5)
        bump_version(db)
        db.commit()
    print("seed complete")


if __name__ == "__main__":
    main()
