import json

import httpx
import pytest

from app.core.config import settings
from app.notification_worker import dispatch_one
from app.services.whatsapp_service import normalize_recipient, send_update
from tests.conftest import TestingSessionLocal
from tests.helpers import add_bay, add_vehicle, admin_headers, farmer_headers, submit


def configure_whatsapp(monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_test_mode", False)
    monkeypatch.setattr(settings, "whatsapp_test_recipient", "")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "phone-number-id")
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-token")
    monkeypatch.setattr(settings, "whatsapp_template_name", "smart_mandi_update")
    monkeypatch.setattr(settings, "whatsapp_template_language", "en_US")
    monkeypatch.setattr(settings, "whatsapp_graph_api_version", "v27.0")
    monkeypatch.setattr(settings, "public_app_url", "https://mandi.example")


def test_template_sender_posts_expected_body_to_meta(monkeypatch):
    configure_whatsapp(monkeypatch)
    captured = {}

    def handle(request):
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers["Authorization"]
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.test"}]})

    message_id = send_update(
        mobile="9876543210",
        token_number="MND-2026-0001",
        public_code="A2BCDE",
        kind="called",
        params={"bay": "Bay One"},
        transport=httpx.MockTransport(handle),
    )

    assert message_id == "wamid.test"
    assert captured["url"] == "https://graph.facebook.com/v27.0/phone-number-id/messages"
    assert captured["authorization"] == "Bearer test-token"
    assert captured["body"]["to"] == "919876543210"
    assert captured["body"]["template"]["components"][0]["parameters"][0]["text"] == "MND-2026-0001"
    assert captured["body"]["template"]["components"][0]["parameters"][2]["text"] == "https://mandi.example/track/A2BCDE"


def test_sandbox_sender_sends_a_text_update_without_a_template(monkeypatch):
    configure_whatsapp(monkeypatch)
    monkeypatch.setattr(settings, "whatsapp_test_mode", True)
    monkeypatch.setattr(settings, "whatsapp_test_recipient", "+91 98765-43210")
    captured = {}

    def handle(request):
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.sandbox"}]})

    message_id = send_update(
        mobile="9876543210",
        token_number="MND-2026-0001",
        public_code="A2BCDE",
        kind="checked_in",
        params={"bay": "Bay One"},
        transport=httpx.MockTransport(handle),
    )

    assert message_id == "wamid.sandbox"
    assert captured["body"]["type"] == "text"
    assert "You are checked in and in the live queue." in captured["body"]["text"]["body"]
    assert "Check the link" not in captured["body"]["text"]["body"]
    assert "template" not in captured["body"]


def test_recipient_number_validation():
    assert normalize_recipient("+91 98765-43210") == "919876543210"
    with pytest.raises(ValueError, match="valid international number"):
        normalize_recipient("123")


def test_enabled_whatsapp_requires_an_explicit_approved_template(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "jwt_secret_key", "test-secret-with-more-than-32-characters")
    monkeypatch.setattr(settings, "whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_test_mode", False)
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "phone-number-id")
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-token")
    monkeypatch.setattr(settings, "whatsapp_template_name", "")
    monkeypatch.setattr(settings, "whatsapp_template_language", "")

    with pytest.raises(ValueError, match="WHATSAPP_TEMPLATE_NAME"):
        settings.validate_security_settings()


def test_sandbox_configuration_needs_no_template_or_public_url(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "jwt_secret_key", "test-secret-with-more-than-32-characters")
    monkeypatch.setattr(settings, "whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_test_mode", True)
    monkeypatch.setattr(settings, "whatsapp_test_recipient", "+91 98765-43210")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "test-phone-number-id")
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-token")
    monkeypatch.setattr(settings, "whatsapp_template_name", "")
    monkeypatch.setattr(settings, "whatsapp_template_language", "")
    monkeypatch.setattr(settings, "public_app_url", "http://localhost:5173")

    settings.validate_security_settings()
    assert settings.whatsapp_configured is True


def test_sandbox_configuration_is_rejected_in_production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "jwt_secret_key", "a-production-secret-with-more-than-32-characters")
    monkeypatch.setattr(settings, "whatsapp_enabled", True)
    monkeypatch.setattr(settings, "whatsapp_test_mode", True)
    monkeypatch.setattr(settings, "whatsapp_test_recipient", "+91 98765-43210")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "test-phone-number-id")
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-token")
    monkeypatch.setattr(settings, "demo_tools", False)

    with pytest.raises(ValueError, match="WHATSAPP_TEST_MODE must be false in production"):
        settings.validate_security_settings()


def test_farmer_opt_in_enqueues_and_worker_sends_without_real_network(client, admin_user, monkeypatch):
    configure_whatsapp(monkeypatch)
    headers = farmer_headers(client)
    prefs_url = "/api/farmer/notifications/preferences"

    assert client.get(prefs_url, headers=headers).json()["enabled"] is False
    enabled = client.put(prefs_url, headers=headers, json={"enabled": True})
    assert enabled.status_code == 200 and enabled.json()["enabled"] is True

    add_bay(client, admin_headers(client))
    vehicle_id = add_vehicle(client, headers)
    submission = submit(client, headers, vehicle_id)
    assert submission.status_code == 201, submission.text
    pending = client.get("/api/farmer/notifications", headers=headers).json()
    assert pending[0]["whatsapp_status"] == "pending"

    sent = {}
    def fake_send(**details):
        sent.update(details)
        return "wamid.mocked"

    monkeypatch.setattr("app.notification_worker.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.notification_worker.send_update", fake_send)
    assert dispatch_one() is True
    accepted = client.get("/api/farmer/notifications", headers=headers).json()
    assert accepted[0]["whatsapp_status"] == "accepted"
    assert sent["mobile"] == "9876543210"
    assert sent["kind"] == "called"

    disabled = client.put(prefs_url, headers=headers, json={"enabled": False})
    assert disabled.status_code == 200 and disabled.json()["enabled"] is False


def test_opt_out_cancels_waiting_whatsapp_notifications(client, admin_user, monkeypatch):
    configure_whatsapp(monkeypatch)
    headers = farmer_headers(client)
    prefs_url = "/api/farmer/notifications/preferences"
    assert client.put(prefs_url, headers=headers, json={"enabled": True}).status_code == 200
    add_bay(client, admin_headers(client))
    assert submit(client, headers, add_vehicle(client, headers)).status_code == 201

    assert client.put(prefs_url, headers=headers, json={"enabled": False}).status_code == 200
    rows = client.get("/api/farmer/notifications", headers=headers).json()
    assert rows[0]["whatsapp_status"] == "skipped"


def test_sandbox_worker_sends_only_to_the_allowlisted_test_recipient(client, admin_user, monkeypatch):
    configure_whatsapp(monkeypatch)
    monkeypatch.setattr(settings, "whatsapp_test_mode", True)
    monkeypatch.setattr(settings, "whatsapp_test_recipient", "+91 98765-43210")
    monkeypatch.setattr(settings, "whatsapp_template_name", "")
    monkeypatch.setattr(settings, "whatsapp_template_language", "")
    monkeypatch.setattr("app.notification_worker.SessionLocal", TestingSessionLocal)

    recipient_headers = farmer_headers(client)
    other_headers = farmer_headers(client, "9876543211")
    prefs_url = "/api/farmer/notifications/preferences"
    assert client.put(prefs_url, headers=recipient_headers, json={"enabled": True}).status_code == 200
    assert client.put(prefs_url, headers=other_headers, json={"enabled": True}).status_code == 200

    admin = admin_headers(client)
    add_bay(client, admin, name="Bay One")
    add_bay(client, admin, name="Bay Two")
    assert submit(client, recipient_headers, add_vehicle(client, recipient_headers)).status_code == 201
    assert submit(client, other_headers, add_vehicle(client, other_headers, "MH15AB9999")).status_code == 201

    sent = []

    def fake_send(**details):
        sent.append(details["mobile"])
        return "wamid.sandbox"

    monkeypatch.setattr("app.notification_worker.send_update", fake_send)
    assert dispatch_one() is True
    assert dispatch_one() is False
    assert sent == ["9876543210"]
    recipient_rows = client.get("/api/farmer/notifications", headers=recipient_headers).json()
    other_rows = client.get("/api/farmer/notifications", headers=other_headers).json()
    assert recipient_rows[0]["whatsapp_status"] == "accepted"
    assert other_rows[0]["whatsapp_status"] == "skipped"
