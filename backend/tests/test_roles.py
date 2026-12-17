from fastapi import Depends

from app.api.deps import require_admin, require_farmer
from app.main import app
from app.models.user import User


def test_role_dependencies_forbid_farmer_from_admin_and_allow_farmer(client):
    @app.get("/_test/farmer")
    def farmer_route(user: User = Depends(require_farmer)):
        return {"id": user.id}

    @app.get("/_test/admin")
    def admin_route(user: User = Depends(require_admin)):
        return {"id": user.id}

    client.post("/api/auth/register", json={
        "name": "Test Farmer", "mobile": "9876543210", "password": "farmer-password",
        "village": "Rampur", "district": "Nashik",
    })
    token = client.post("/api/auth/login", json={
        "identifier": "9876543210", "password": "farmer-password",
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    try:
        assert client.get("/_test/farmer", headers=headers).status_code == 200
        assert client.get("/_test/admin", headers=headers).status_code == 403
    finally:
        app.router.routes[:] = [route for route in app.router.routes if not getattr(route, "path", "").startswith("/_test/")]

