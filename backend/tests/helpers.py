from io import BytesIO

from PIL import Image

_buffer = BytesIO()
Image.new("RGB", (64, 64), color=(90, 140, 55)).save(_buffer, format="JPEG")
JPEG_BYTES = _buffer.getvalue()


def auth(client, identifier, password):
    login = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def admin_headers(client):
    return auth(client, "operator@example.test", "operator-password")


def farmer_headers(client, mobile="9876543210"):
    response = client.post("/api/auth/register", json={"name": "Farmer Test", "mobile": mobile, "password": "farmer-password",
                                                       "village": "Rampur", "district": "Nashik"})
    assert response.status_code == 201, response.text
    return auth(client, mobile, "farmer-password")


def add_vehicle(client, headers, registration="MH15AB1234", capacity=150):
    response = client.post("/api/farmer/vehicles", headers=headers, json={"registration_number": registration, "vehicle_type": "Tractor", "capacity": capacity})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_bay(client, admin, name="Bay One", supported=("*",), capacity=500):
    response = client.post("/api/admin/bays", headers=admin, json={"bay_name": name, "supported_crop_types": list(supported), "max_capacity": capacity})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def submit(client, headers, vehicle_id, *, crop="wheat", quantity=40, booked_for=None, moisture=None):
    data = {"vehicle_id": vehicle_id, "crop_type": crop, "quantity": quantity}
    if booked_for:
        data["booked_for"] = booked_for
    if moisture is not None:
        data["moisture_reading"] = moisture
    return client.post("/api/farmer/submissions", headers=headers, data=data, files={"image": ("crop.jpg", JPEG_BYTES, "image/jpeg")})


def arrive(client, mobile, *, crop="wheat", quantity=40, moisture=None):
    headers = farmer_headers(client, mobile)
    vehicle_id = add_vehicle(client, headers, registration=f"HR{mobile[-6:]}")
    response = submit(client, headers, vehicle_id, crop=crop, quantity=quantity, moisture=moisture)
    assert response.status_code == 201, response.text
    return headers, response.json()
