import csv
from datetime import timedelta

from app.core.config import settings
from app.models import Farmer, PredictionRecord, QueueToken, User, Vehicle
from app.seed import seed_demo_farmer
from app.services import demo_service, queue_service
from tests.conftest import TestingSessionLocal
from tests.helpers import add_bay, admin_headers, arrive, farmer_headers


def test_operator_routes_need_an_operator(client, admin_user):
    assert client.get("/api/admin/control").status_code == 401
    assert client.get("/api/admin/control", headers=farmer_headers(client)).status_code == 403
    assert client.get("/api/admin/control", headers=admin_headers(client)).status_code == 200


def test_farmer_search_and_detail(client, admin_user):
    admin = admin_headers(client)
    arrive(client, "9876543210")
    rows = client.get("/api/admin/farmers?search=9876543210", headers=admin).json()
    assert len(rows) == 1 and rows[0]["submissions"] == 1
    detail = client.get(f"/api/admin/farmers/{rows[0]['id']}", headers=admin).json()
    assert detail["submissions"][0]["crop"]["key"] == "wheat"


def test_bay_crud_rejects_duplicates(client, admin_user):
    admin = admin_headers(client)
    bay = add_bay(client, admin, "Bay North", ["wheat"], 45)
    duplicate = client.post("/api/admin/bays", headers=admin, json={"bay_name": "Bay North", "supported_crop_types": ["wheat"], "max_capacity": 30})
    assert duplicate.status_code == 409
    updated = client.put(f"/api/admin/bays/{bay}", headers=admin, json={"bay_name": "Bay North 1", "supported_crop_types": ["grain"], "max_capacity": 50})
    assert updated.json()["max_capacity"] == 50
    assert client.get("/api/admin/bays", headers=admin).json()[0]["name"] == "Bay North 1"


def test_operator_grade_overrides_the_model(client, admin_user):
    admin = admin_headers(client)
    farmer, row = arrive(client, "9876543210")
    assert client.post(f"/api/admin/submissions/{row['id']}/grade", headers=admin, json={"grade": "Poor"}).status_code == 200
    assert client.get(f"/api/farmer/submissions/{row['id']}", headers=farmer).json()["grade"] == "Poor"
    assert client.post(f"/api/admin/submissions/{row['id']}/grade", headers=admin, json={"grade": "Bad"}).status_code == 422


def test_rates_are_validated_and_drive_the_value_estimate(client, admin_user):
    admin = admin_headers(client)
    bad = client.put("/api/admin/rates", headers=admin, json=[{"crop_key": "wheat", "min_price": 2500, "modal_price": 2400, "max_price": 2600}])
    assert bad.status_code == 422
    good = client.put("/api/admin/rates", headers=admin, json=[{"crop_key": "wheat", "min_price": 2300, "modal_price": 2400, "max_price": 2500}])
    assert good.status_code == 200
    assert client.get("/api/public/rates").json()[0]["modal_price"] == 2400
    farmer, row = arrive(client, "9876543210", quantity=10)
    estimate = client.get(f"/api/farmer/submissions/{row['id']}", headers=farmer).json()["estimate"]
    assert estimate == {"low": 23000, "high": 25000, "per_quintal": 2400, "grade_factor": 1.0}


def test_settings_change_the_fairness_bound(client, admin_user):
    admin = admin_headers(client)
    current = client.get("/api/admin/settings", headers=admin).json()
    assert current["fairness_bound"] == 60
    current.pop("fairness_bound")
    current["weights"]["perishable_high"] = 20
    assert client.put("/api/admin/settings", headers=admin, json=current).json()["fairness_bound"] == 40
    current["open_hour"], current["close_hour"] = 20, 6
    assert client.put("/api/admin/settings", headers=admin, json=current).status_code == 422


def test_lab_compares_policies_without_touching_the_queue(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    arrive(client, "9876543210")
    result = client.post("/api/admin/lab/simulate", headers=admin, json={"vehicles": 40, "hours": 6, "seed": 3}).json()
    assert result["fifo"]["served"] == 40 and result["fairness"]["served"] == 40
    assert len(client.get("/api/admin/control", headers=admin).json()["bays"]) == 1


def test_csv_reports(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    add_bay(client, admin, "Bay Large", ("*",), 900)
    _, row = arrive(client, "9876543210")
    with TestingSessionLocal() as db:
        prediction = db.query(PredictionRecord).filter_by(submission_id=row["id"]).one()
        features = prediction.feature_snapshot
    override = "Poor" if features["quality"] != "Poor" else "Good"
    client.post(f"/api/admin/submissions/{row['id']}/grade", headers=admin, json={"grade": override})
    client.post(f"/api/admin/queue/{row['token']['id']}/start", headers=admin)
    client.post(f"/api/admin/queue/{row['token']['id']}/complete", headers=admin)
    report = client.get("/api/admin/reports/tokens.csv", headers=admin)
    assert report.headers["content-type"].startswith("text/csv") and row["token"]["token_number"] in report.text
    training = list(csv.reader(client.get("/api/admin/reports/training-data.csv", headers=admin).text.splitlines()))
    assert training[0][-1] == "duration_minutes" and len(training) == 2
    assert training[1][2] == features["quality"]
    assert training[1][6:9] == ["0", "2", "900.0"]
    report = client.get("/api/admin/analytics", headers=admin).json()
    assert report["served"] == 1 and report["includes_demo_data"] is False


def test_training_export_skips_finished_records_without_feature_snapshots(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    _, row = arrive(client, "9876543210")
    client.post(f"/api/admin/queue/{row['token']['id']}/start", headers=admin)
    client.post(f"/api/admin/queue/{row['token']['id']}/complete", headers=admin)

    with TestingSessionLocal() as db:
        prediction = db.query(PredictionRecord).filter_by(submission_id=row["id"]).one()
        prediction.feature_snapshot = None
        db.commit()

    training = client.get("/api/admin/reports/training-data.csv", headers=admin).text.splitlines()
    assert len(training) == 1


def test_demo_tools_are_off_unless_enabled(client, admin_user, monkeypatch):
    from app.core.config import settings

    admin = admin_headers(client)
    assert client.post("/api/admin/demo/rush", headers=admin, json={"count": 3}).status_code == 404
    assert client.post("/api/auth/demo").status_code == 404
    monkeypatch.setattr(settings, "demo_tools", True)
    assert client.post("/api/admin/demo/rush", headers=admin, json={"count": 3}).json()["added"] == 3
    assert len(client.get("/api/admin/control", headers=admin).json()["queue"]) >= 3
    assert client.post("/api/admin/demo/clear", headers=admin).json()["removed"] >= 3
    run_autopilot(30)  # Clearing also pauses the autopilot, so nothing comes back.
    assert client.get("/api/admin/control", headers=admin).json()["queue"] == []
    assert client.post("/api/admin/demo/rush", headers=admin, json={"count": 2}).json()["added"] == 2
    assert client.get("/api/admin/control", headers=admin).json()["autopilot"] is True


def test_simulated_drivers_cannot_sign_in_or_appear_as_farmers(client, admin_user):
    with TestingSessionLocal() as db:
        demo_service.add_arrivals(db, 2, seed=1)
        db.commit()
        mobile = db.query(User).join(Farmer).first().mobile
    assert client.post("/api/auth/login", json={"identifier": mobile, "password": "!"}).status_code == 401
    assert client.get("/api/admin/farmers", headers=admin_headers(client)).json() == []


def test_seeded_demo_farmer_is_not_exposed_as_a_registered_farmer(client, admin_user):
    with TestingSessionLocal() as db:
        seed_demo_farmer(db)
        db.commit()
        farmer_id = db.query(Farmer).join(User).filter(User.mobile == settings.demo_farmer_mobile).one().id

    admin = admin_headers(client)
    assert client.get("/api/admin/farmers", headers=admin).json() == []
    assert client.get(f"/api/admin/farmers/{farmer_id}", headers=admin).status_code == 404


def test_seeded_history_feeds_analytics_and_forecast(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    with TestingSessionLocal() as db:
        assert demo_service.seed_history(db, days=7) > 90
        db.commit()
    report = client.get("/api/admin/analytics?days=7", headers=admin).json()
    assert report["includes_demo_data"] is True and report["avg_wait"] > 0 and len(report["daily"]) == 7
    forecast = client.get("/api/public/forecast").json()
    assert forecast["best_hour"] is not None and forecast["hours"]


def run_autopilot(minutes=0.0):
    with TestingSessionLocal() as db:
        queue_service.tick(db, force=True, now=queue_service.utcnow() + timedelta(minutes=minutes), hook=demo_service.autopilot)


def test_autopilot_runs_simulated_traffic_and_tops_up_the_queue(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    run_autopilot()
    state = client.get("/api/admin/control", headers=admin).json()
    assert state["bays"][0]["token"]["status"] == "called" and state["kpis"]["waiting"] == 2
    run_autopilot(1)
    assert client.get("/api/admin/control", headers=admin).json()["bays"][0]["token"]["status"] == "unloading"
    run_autopilot(4)
    state = client.get("/api/admin/control", headers=admin).json()
    assert state["kpis"]["served_today"] == 1
    assert state["bays"][0]["token"]["status"] == "called"


def test_autopilot_leaves_real_vehicles_alone(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    _, row = arrive(client, "9876543210")
    run_autopilot(5)
    with TestingSessionLocal() as db:
        token = db.get(QueueToken, row["token"]["id"])
        assert token.status == "called" and token.unloading_record is None


def test_sped_up_demo_unloads_do_not_skew_eta_learning(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    for step in range(0, 40, 4):
        run_autopilot(step)
        run_autopilot(step + 1)
        run_autopilot(step + 3.5)
    with TestingSessionLocal() as db:
        tuning = queue_service.calibration(db)
    assert tuning["samples"] >= 5
    assert 0.9 <= tuning["speed_factor"] <= 1.3


def test_simulated_drivers_are_reused_instead_of_piling_up(client, admin_user):
    admin = admin_headers(client)
    add_bay(client, admin)
    for step in range(0, 80, 4):
        run_autopilot(step)
        run_autopilot(step + 1)
        run_autopilot(step + 3.5)
    with TestingSessionLocal() as db:
        assert db.query(Vehicle).count() < 12
