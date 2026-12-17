from datetime import datetime, timedelta

from app.services.queue_service import as_utc, tick, utcnow
from tests.conftest import TestingSessionLocal
from tests.helpers import add_bay, add_vehicle, admin_headers, farmer_headers, submit


def test_vehicles_are_private_to_each_farmer(client):
    first, second = farmer_headers(client), farmer_headers(client, "9876543211")
    add_vehicle(client, first)
    assert client.post("/api/farmer/vehicles", headers=first, json={"registration_number": "MH15AB1234", "vehicle_type": "Tractor", "capacity": 25}).status_code == 409
    assert len(client.get("/api/farmer/vehicles", headers=first).json()) == 1
    assert client.get("/api/farmer/vehicles", headers=second).json() == []
    assert client.get("/api/farmer/vehicles").status_code == 401


def test_submission_rejects_bad_input(client):
    headers = farmer_headers(client)
    vehicle = add_vehicle(client, headers, capacity=50)
    assert submit(client, headers, vehicle, quantity=60).status_code == 422
    assert submit(client, headers, 9999).status_code == 404
    fake = client.post("/api/farmer/submissions", headers=headers, data={"vehicle_id": vehicle, "crop_type": "wheat", "quantity": 10},
                       files={"image": ("crop.jpg", b"not an image", "image/jpeg")})
    assert fake.status_code == 415


def test_submission_returns_a_token_and_stores_the_photo(client, admin_user):
    add_bay(client, admin_headers(client))
    headers = farmer_headers(client)
    created = submit(client, headers, add_vehicle(client, headers))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["token"]["token_number"].startswith("MND-")
    assert body["has_image"] is True
    image = client.get(f"/api/farmer/submissions/{body['id']}/image", headers=headers)
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    other = farmer_headers(client, "9876543211")
    assert client.get(f"/api/farmer/submissions/{body['id']}/image", headers=other).status_code == 404
    assert client.get(f"/api/farmer/submissions/{body['id']}", headers=other).status_code == 404


def test_one_vehicle_cannot_hold_two_active_tokens(client):
    headers = farmer_headers(client)
    vehicle = add_vehicle(client, headers)
    assert submit(client, headers, vehicle).status_code == 201
    assert submit(client, headers, vehicle).status_code == 409


def test_booking_holds_no_queue_place_until_check_in(client, admin_user):
    add_bay(client, admin_headers(client))
    headers = farmer_headers(client)
    slot = client.get("/api/farmer/slots", headers=headers, params={"day": (utcnow() + timedelta(days=1)).date().isoformat()}).json()["slots"][2]
    booked = submit(client, headers, add_vehicle(client, headers), booked_for=slot["start"])
    assert booked.status_code == 201, booked.text
    token = booked.json()["token"]
    assert token["status"] == "booked" and token["position"] is None
    assert client.post(f"/api/farmer/tokens/{token['id']}/check-in", headers=headers).json()["status"] == "called"  # The bay is free, so it is called at once.
    assert client.post(f"/api/farmer/tokens/{token['id']}/check-in", headers=headers).status_code == 409


def test_booking_confirmation_and_prearrival_reminder_are_recorded(client, admin_user):
    headers = farmer_headers(client)
    day = (utcnow() + timedelta(days=1)).date().isoformat()
    slot = client.get("/api/farmer/slots", headers=headers, params={"day": day}).json()["slots"][2]
    booked = submit(client, headers, add_vehicle(client, headers), booked_for=slot["start"])
    assert booked.status_code == 201, booked.text
    initial = client.get("/api/farmer/notifications", headers=headers).json()
    assert [row["kind"] for row in initial] == ["booked"]

    reminder_time = as_utc(datetime.fromisoformat(slot["start"])) - timedelta(minutes=30)
    with TestingSessionLocal() as db:
        tick(db, force=True, now=reminder_time)
        tick(db, force=True, now=reminder_time + timedelta(minutes=1))

    rows = client.get("/api/farmer/notifications", headers=headers).json()
    assert [row["kind"] for row in rows] == ["booking_reminder", "booked"]


def test_full_slots_refuse_more_bookings(client, admin_user):
    admin = admin_headers(client)
    current = client.get("/api/admin/settings", headers=admin).json()
    current.pop("fairness_bound")
    assert client.put("/api/admin/settings", headers=admin, json={**current, "slot_capacity_per_hour": 1}).status_code == 200
    headers = farmer_headers(client)
    slot = client.get("/api/farmer/slots", headers=headers, params={"day": (utcnow() + timedelta(days=1)).date().isoformat()}).json()["slots"][0]
    assert submit(client, headers, add_vehicle(client, headers), booked_for=slot["start"]).status_code == 201
    assert submit(client, headers, add_vehicle(client, headers, "MH15AB9999"), booked_for=slot["start"]).status_code == 409


def test_notifications_can_be_read(client, admin_user):
    add_bay(client, admin_headers(client))
    headers = farmer_headers(client)
    submit(client, headers, add_vehicle(client, headers))
    rows = client.get("/api/farmer/notifications", headers=headers).json()
    assert rows[0]["kind"] == "called" and rows[0]["read"] is False
    assert client.get("/api/farmer/dashboard", headers=headers).json()["unread"] == 1
    client.post("/api/farmer/notifications/read", headers=headers)
    assert client.get("/api/farmer/dashboard", headers=headers).json()["unread"] == 0
