"""The queue as an operator and farmers actually experience it, through the API."""
from datetime import timedelta

from app.models import CropSubmission, PredictionRecord, QueueToken
from app.services import queue_service
from app.services.queue_service import utcnow
from tests.conftest import TestingSessionLocal
from tests.helpers import add_bay, add_vehicle, admin_headers, arrive, farmer_headers, submit


def manual(client, admin):
    settings = client.get("/api/admin/settings", headers=admin).json()
    settings.pop("fairness_bound")
    assert client.put("/api/admin/settings", headers=admin, json={**settings, "auto_dispatch": False}).status_code == 200


def control(client, admin):
    response = client.get("/api/admin/control", headers=admin)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_free_bay_automatically_calls_the_first_vehicle(client, admin_user):
    add_bay(client, admin_headers(client))
    _, first = arrive(client, "9000000011")
    state = control(client, admin_headers(client))
    assert state["bays"][0]["token"]["id"] == first["token"]["id"]
    assert state["bays"][0]["token"]["status"] == "called"
    assert state["queue"] == []


def test_a_called_vehicle_leaves_the_queue_order(client, admin_user):
    add_bay(client, admin_headers(client))
    _, first = arrive(client, "9000000011")
    _, second = arrive(client, "9000000012")
    with TestingSessionLocal() as db:
        called, waiting = db.get(QueueToken, first["token"]["id"]), db.get(QueueToken, second["token"]["id"])
        assert called.status == "called" and called.queue_position is None
        assert waiting.queue_position == 1  # Position counts only vehicles still waiting.


def test_vehicles_behind_an_occupied_bay_still_get_a_wait_estimate(client, admin_user):
    add_bay(client, admin_headers(client))
    arrive(client, "9000000011")
    arrive(client, "9000000012")
    state = control(client, admin_headers(client))
    assert state["queue"][0]["position"] == 1
    assert state["queue"][0]["eta"]["minutes"] > 0
    assert state["queue"][0]["bay"] == "Bay One"


def test_full_unloading_lifecycle_releases_the_bay_and_calls_the_next(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    farmer, first = arrive(client, "9000000011")
    _, second = arrive(client, "9000000012")
    first_id, second_id = first["token"]["id"], second["token"]["id"]

    assert client.post(f"/api/admin/queue/{first_id}/complete", headers=admin).status_code == 409
    assert client.post(f"/api/admin/queue/{first_id}/start", headers=admin).status_code == 200
    assert client.post(f"/api/admin/queue/{first_id}/complete", headers=admin).status_code == 200

    state = control(client, admin)
    assert state["bays"][0]["token"]["id"] == second_id
    assert state["kpis"]["served_today"] == 1
    detail = client.get(f"/api/farmer/submissions/{first['id']}", headers=farmer).json()
    assert [event["kind"] for event in detail["timeline"]] == ["checked_in", "called", "started", "completed"]
    assert detail["token"]["actual_duration"] is not None


def test_manual_mode_waits_for_the_operator(client, admin_user):
    admin = admin_headers(client)
    manual(client, admin)
    bay = add_bay(client, admin)
    _, first = arrive(client, "9000000011")
    state = control(client, admin)
    assert state["bays"][0]["token"] is None and state["queue"][0]["id"] == first["token"]["id"]
    assert client.post(f"/api/admin/bays/{bay}/call-next", headers=admin).json()["token_number"] == first["token"]["token_number"]
    assert client.post(f"/api/admin/bays/{bay}/call-next", headers=admin).status_code == 409


def test_a_verified_perishable_overtakes_grain_but_a_claimed_one_does_not(client, admin_user):
    admin = admin_headers(client)
    manual(client, admin)
    add_bay(client, admin)
    _, grain = arrive(client, "9000000011", crop="wheat", quantity=60)
    _, tomato = arrive(client, "9000000012", crop="tomato", quantity=60)
    assert tomato["crop_check"] == "unverified" or tomato["crop_check"] == "mismatch"

    order = [row["id"] for row in control(client, admin)["queue"]]
    assert order == [grain["token"]["id"], tomato["token"]["id"]]
    assert control(client, admin)["queue"][1]["needs_review"] is True

    assert client.post(f"/api/admin/submissions/{tomato['id']}/confirm-crop", headers=admin, json={"crop": "tomato"}).status_code == 200
    order = [row["id"] for row in control(client, admin)["queue"]]
    assert order == [tomato["token"]["id"], grain["token"]["id"]]


def test_operator_boost_needs_a_reason_and_is_on_the_public_record(client, admin_user):
    admin = admin_headers(client)
    manual(client, admin)
    add_bay(client, admin)
    arrive(client, "9000000011", quantity=60)
    _, second = arrive(client, "9000000012", quantity=60)
    token = second["token"]
    assert client.post(f"/api/admin/queue/{token['id']}/boost", headers=admin, json={"minutes": 60, "reason": " "}).status_code == 422
    assert client.post(f"/api/admin/queue/{token['id']}/boost", headers=admin, json={"minutes": 60, "reason": "Vehicle breakdown risk"}).status_code == 200
    assert control(client, admin)["queue"][0]["id"] == token["id"]
    public = client.get(f"/api/public/track/{token['public_code']}").json()
    assert any(event["kind"] == "boosted" and event["detail"]["reason"] == "Vehicle breakdown risk" for event in public["timeline"])


def test_a_called_vehicle_that_never_comes_is_requeued_then_closed(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    _, row = arrive(client, "9000000011")
    token_id = row["token"]["id"]

    def expire():
        with TestingSessionLocal() as db:
            token = db.get(QueueToken, token_id)
            token.called_at = utcnow() - timedelta(minutes=30)
            db.commit()
            queue_service.tick(db, force=True)
            db.commit()

    expire()
    with TestingSessionLocal() as db:
        token = db.get(QueueToken, token_id)
        assert token.no_show_count == 1
        assert token.status == "called"  # Nobody else is waiting, so the free bay calls it again.
    expire()
    with TestingSessionLocal() as db:
        assert db.get(QueueToken, token_id).status == "no_show"
    assert control(client, admin)["bays"][0]["token"] is None


def test_expired_booking_is_closed_by_the_tick(client, admin_user):
    headers = farmer_headers(client)
    slot = client.get("/api/farmer/slots", headers=headers, params={"day": (utcnow() + timedelta(days=1)).date().isoformat()}).json()["slots"][0]
    token_id = submit(client, headers, add_vehicle(client, headers), booked_for=slot["start"]).json()["token"]["id"]
    with TestingSessionLocal() as db:
        db.get(QueueToken, token_id).booked_for = utcnow() - timedelta(hours=3)
        db.commit()
        queue_service.tick(db, force=True)
    with TestingSessionLocal() as db:
        assert db.get(QueueToken, token_id).status == "no_show"


def test_bay_in_maintenance_takes_no_vehicles_and_a_busy_bay_cannot_change(client, admin_user):
    admin = admin_headers(client)
    bay = add_bay(client, admin)
    assert client.patch(f"/api/admin/bays/{bay}/status", headers=admin, json={"status": "maintenance"}).status_code == 200
    arrive(client, "9000000011")
    state = control(client, admin)
    assert state["queue"][0]["bay"] is None and state["queue"][0]["eta"] is None
    assert client.patch(f"/api/admin/bays/{bay}/status", headers=admin, json={"status": "available"}).status_code == 200
    assert control(client, admin)["bays"][0]["token"] is not None
    assert client.patch(f"/api/admin/bays/{bay}/status", headers=admin, json={"status": "maintenance"}).status_code == 409


def test_bay_edits_respect_capacity_and_crop_category(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin, supported=["vegetable"], capacity=500)
    arrive(client, "9000000011", crop="wheat")
    assert control(client, admin)["queue"][0]["bay"] is None
    add_bay(client, admin, "Grain Bay", supported=["grain"], capacity=500)
    assert [bay["name"] for bay in control(client, admin)["bays"] if bay["token"]] == ["Grain Bay"]


def test_cancel_frees_the_bay_for_the_next_vehicle(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    farmer, first = arrive(client, "9000000011")
    _, second = arrive(client, "9000000012")
    assert client.post(f"/api/farmer/tokens/{first['token']['id']}/cancel", headers=farmer).status_code == 200
    assert control(client, admin)["bays"][0]["token"]["id"] == second["token"]["id"]
    assert client.post(f"/api/farmer/tokens/{first['token']['id']}/cancel", headers=farmer).status_code == 409


def test_farmers_cannot_act_on_each_others_tokens(client, admin_user):
    add_bay(client, admin_headers(client))
    _, first = arrive(client, "9000000011")
    stranger = farmer_headers(client, "9000000099")
    assert client.post(f"/api/farmer/tokens/{first['token']['id']}/cancel", headers=stranger).status_code == 404


def test_public_tracking_hides_identity(client, admin_user):
    add_bay(client, admin_headers(client))
    _, row = arrive(client, "9000000011")
    body = client.get(f"/api/public/track/{row['token']['public_code'].lower()}")
    assert body.status_code == 200
    text = body.text
    assert "Farmer Test" not in text and "9000000011" not in text and "HR000011" not in text
    assert body.json()["farmer"].startswith("F")
    assert client.get("/api/public/track/NOPE00").status_code == 404


def test_board_and_pulse_are_public_and_version_moves_on_change(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    before = client.get("/api/public/pulse").json()["version"]
    arrive(client, "9000000011")
    assert client.get("/api/public/pulse").json()["version"] > before
    board = client.get("/api/public/board").json()
    assert board["bays"][0]["token"]["status"] == "called"
    assert "Farmer" not in str(board["bays"][0]["token"])


def test_public_board_marks_existing_demo_tokens_when_demo_tools_are_off(client, admin_user):
    _, row = arrive(client, "9000000011")
    with TestingSessionLocal() as db:
        db.get(CropSubmission, row["id"]).is_demo = True
        db.commit()

    board = client.get("/api/public/board").json()

    assert board["demo"] is True


def test_gate_finds_a_token_from_a_scanned_link_or_number(client, admin_user):
    admin = admin_headers(client)
    _, row = arrive(client, "9000000011")
    token = row["token"]
    for code in (token["public_code"], f"https://mandi.example/track/{token['public_code']}", token["token_number"], token["short"]):
        response = client.get(f"/api/admin/gate/{code.replace('/', '%2F')}", headers=admin) if "/" not in code else client.get("/api/admin/gate/" + code.rsplit("/", 1)[-1], headers=admin)
        assert response.status_code == 200, code
        assert response.json()["id"] == token["id"]


def test_eta_learns_from_finished_unloads(client, admin_user):
    with TestingSessionLocal() as db:
        assert queue_service.calibration(db)["speed_factor"] == 1.0
    admin = admin_headers(client)
    add_bay(client, admin)
    for index in range(6):
        _, row = arrive(client, f"900000002{index}")
        token_id = row["token"]["id"]
        client.post(f"/api/admin/queue/{token_id}/start", headers=admin)
        client.post(f"/api/admin/queue/{token_id}/complete", headers=admin)
        with TestingSessionLocal() as db:
            record = db.query(PredictionRecord).filter_by(submission_id=row["id"]).one()
            record.actual_duration = float(record.predicted_duration) * 1.5
            db.commit()
    with TestingSessionLocal() as db:
        tuning = queue_service.calibration(db)
    assert tuning["speed_factor"] == 1.5 and tuning["samples"] == 6


def test_status_on_submission_mirrors_token(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    _, row = arrive(client, "9000000011")
    client.post(f"/api/admin/queue/{row['token']['id']}/start", headers=admin)
    with TestingSessionLocal() as db:
        assert db.get(CropSubmission, row["id"]).status == "unloading"
