"""Send WhatsApp queue updates through Meta's Cloud API."""
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from app.core.config import settings

IST = timezone(timedelta(hours=5, minutes=30))


class WhatsAppDeliveryError(Exception):
    def __init__(self, message: str, *, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def normalize_recipient(mobile: str) -> str:
    digits = re.sub(r"\D", "", mobile)
    if len(digits) == 10:
        digits = f"{settings.whatsapp_default_country_code}{digits}"
    elif len(digits) == 11 and digits.startswith("0"):
        digits = f"{settings.whatsapp_default_country_code}{digits[1:]}"
    if not 8 <= len(digits) <= 15:
        raise ValueError("The registered mobile number is not a valid international number")
    return digits


def _arrival_time(value: str | None) -> str:
    if not value:
        return "the booked hour"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("The booking time is invalid") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(IST).strftime("%d %b, %I:%M %p")


def update_text(kind: str, params: dict, *, include_tracking_link: bool = True) -> str:
    bay = str(params.get("bay") or "your assigned bay")
    minutes = params.get("minutes")
    if kind == "booked":
        return f"Arrival hour reserved for {_arrival_time(params.get('arrival_time'))}. Check in at the mandi to join the queue."
    if kind == "booking_reminder":
        return f"Your booked arrival hour at {_arrival_time(params.get('arrival_time'))} is coming up. Check in at the gate when you arrive."
    if kind == "checked_in":
        message = "You are checked in and in the live queue."
        if include_tracking_link:
            message += " Check the link for your current position."
        return message
    if kind == "approaching":
        return f"Your turn is about {minutes} minutes away. Please stay near {bay}."
    if kind == "called":
        return f"Your turn is now. Please go to {bay}."
    if kind == "completed":
        return f"Unloading is complete. It took about {minutes} minutes."
    if kind == "missed_call":
        return "The call was missed. Your token has returned to the queue with a priority penalty."
    if kind == "no_show":
        return "Your token or booking was closed as missed. Please contact mandi staff if you need help."
    raise ValueError(f"Unsupported WhatsApp notification kind: {kind}")


def send_update(
    *,
    mobile: str,
    token_number: str,
    public_code: str,
    kind: str,
    params: dict,
    transport: httpx.BaseTransport | None = None,
) -> str:
    if not settings.whatsapp_configured:
        raise RuntimeError("WhatsApp Cloud API is not configured")
    recipient = normalize_recipient(mobile)
    message = update_text(kind, params, include_tracking_link=not settings.whatsapp_test_mode)
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
    }
    if settings.whatsapp_test_mode:
        if recipient != normalize_recipient(settings.whatsapp_test_recipient):
            raise ValueError("Test mode can send only to WHATSAPP_TEST_RECIPIENT")
        payload.update({
            "type": "text",
            "text": {
                "preview_url": False,
                "body": f"Smart Mandi test update for {token_number}: {message}",
            },
        })
    else:
        track_url = f"{settings.public_app_url.rstrip('/')}/track/{quote(public_code)}"
        payload.update({
            "type": "template",
            "template": {
                "name": settings.whatsapp_template_name,
                "language": {"code": settings.whatsapp_template_language},
                "components": [{
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": token_number},
                        {"type": "text", "text": message},
                        {"type": "text", "text": track_url},
                    ],
                }],
            },
        })
    url = f"https://graph.facebook.com/{settings.whatsapp_graph_api_version}/{settings.whatsapp_phone_number_id}/messages"
    try:
        with httpx.Client(transport=transport, timeout=15) as client:
            response = client.post(
                url,
                headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
                json=payload,
            )
    except httpx.HTTPError as error:
        raise WhatsAppDeliveryError("Could not reach the WhatsApp Cloud API", retryable=True) from error

    if response.is_error:
        code = response.status_code
        retryable = code == 429 or code >= 500
        try:
            provider_code = response.json().get("error", {}).get("code")
        except (json.JSONDecodeError, AttributeError):
            provider_code = None
        suffix = f" (Meta error {provider_code})" if provider_code is not None else ""
        raise WhatsAppDeliveryError(f"WhatsApp Cloud API returned HTTP {code}{suffix}", retryable=retryable)

    try:
        message_id = response.json()["messages"][0]["id"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
        raise WhatsAppDeliveryError("WhatsApp Cloud API returned no message ID", retryable=True) from error
    if not isinstance(message_id, str) or not message_id:
        raise WhatsAppDeliveryError("WhatsApp Cloud API returned an invalid message ID", retryable=True)
    return message_id
