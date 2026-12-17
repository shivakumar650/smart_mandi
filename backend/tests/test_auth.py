def farmer_payload(mobile="9876543210"):
    return {
        "name": "Kiran Kumar",
        "mobile": mobile,
        "password": "farmer-password",
        "village": "Rampur",
        "district": "Nashik",
    }


def test_farmer_registration_and_login(client):
    created = client.post("/api/auth/register", json=farmer_payload())
    assert created.status_code == 201
    assert created.json()["role"] == "farmer"
    assert "hashed_password" not in created.json()

    login = client.post("/api/auth/login", json={"identifier": "9876543210", "password": "farmer-password"})
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"
    assert login.json()["user"]["mobile"] == "9876543210"


def test_duplicate_mobile_is_rejected(client):
    assert client.post("/api/auth/register", json=farmer_payload()).status_code == 201
    duplicate = client.post("/api/auth/register", json=farmer_payload())
    assert duplicate.status_code == 409


def test_registration_rejects_blank_profile_fields(client):
    payload = farmer_payload()
    payload["name"] = "  "
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 422


def test_invalid_login_is_rejected(client):
    client.post("/api/auth/register", json=farmer_payload())
    response = client.post("/api/auth/login", json={"identifier": "9876543210", "password": "wrong-password"})
    assert response.status_code == 401


def test_me_requires_valid_bearer_token(client):
    assert client.get("/api/auth/me").status_code == 401
    registered = client.post("/api/auth/register", json=farmer_payload()).json()
    token = client.post(
        "/api/auth/login",
        json={"identifier": registered["mobile"], "password": "farmer-password"},
    ).json()["access_token"]
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["role"] == "farmer"


def test_admin_email_login(client, admin_user):
    response = client.post(
        "/api/auth/login",
        json={"identifier": "operator@example.test", "password": "operator-password"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"


def test_repeated_failed_logins_are_throttled(client, monkeypatch):
    from app.api.auth import _attempts
    from app.core.config import settings

    monkeypatch.setattr(settings, "login_attempt_limit", 2)
    _attempts.clear()
    payload = {"identifier": "9876543210", "password": "wrong-password"}

    assert client.post("/api/auth/login", json=payload).status_code == 401
    assert client.post("/api/auth/login", json=payload).status_code == 401
    response = client.post("/api/auth/login", json=payload)

    assert response.status_code == 429
    assert response.headers["Retry-After"]

