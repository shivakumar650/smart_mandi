"""Durably dispatch opted-in farmer notifications to WhatsApp."""
import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.user import Farmer, Notification, QueueToken, User
from app.services.queue_service import TICK_SECONDS, tick, utcnow
from app.services.whatsapp_service import WhatsAppDeliveryError, normalize_recipient, send_update

logger = logging.getLogger("smart_mandi.whatsapp")
POLL_SECONDS = 5
MAX_ATTEMPTS = 5
SENDING_LEASE = timedelta(minutes=10)


def _claim_notification() -> tuple[int, str, str, str, dict, int] | None:
    now = utcnow()
    retry_ready = and_(
        Notification.whatsapp_status == "pending",
        or_(Notification.whatsapp_next_attempt_at.is_(None), Notification.whatsapp_next_attempt_at <= now),
    )
    stale_send = and_(
        Notification.whatsapp_status == "sending",
        Notification.whatsapp_started_at <= now - SENDING_LEASE,
    )
    with SessionLocal() as db:
        row = db.scalar(
            select(Notification)
            .where(or_(retry_ready, stale_send))
            .order_by(Notification.created_at, Notification.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if row is None:
            return None

        if row.whatsapp_status == "sending" and row.whatsapp_attempts >= MAX_ATTEMPTS:
            row.whatsapp_status = "failed"
            row.whatsapp_last_error = "Worker stopped during the final attempt; delivery status is unknown"
            row.whatsapp_started_at = None
            db.commit()
            return None

        farmer = db.get(Farmer, row.farmer_id)
        user = db.get(User, farmer.user_id) if farmer else None
        token = db.get(QueueToken, row.token_id) if row.token_id else None
        test_recipient_mismatch = False
        if settings.whatsapp_test_mode and user is not None and user.mobile:
            try:
                test_recipient_mismatch = (
                    normalize_recipient(user.mobile)
                    != normalize_recipient(settings.whatsapp_test_recipient)
                )
            except ValueError:
                test_recipient_mismatch = True
        if (
            not settings.whatsapp_configured
            or farmer is None
            or not farmer.whatsapp_opt_in
            or user is None
            or not user.mobile
            or test_recipient_mismatch
            or token is None
            or token.submission.is_demo
        ):
            row.whatsapp_status = "skipped"
            row.whatsapp_started_at = None
            db.commit()
            return None

        row.whatsapp_status = "sending"
        row.whatsapp_attempts += 1
        row.whatsapp_started_at = now
        db.commit()
        return (
            row.id,
            user.mobile,
            token.token_number,
            token.public_code,
            {"kind": row.kind, **(row.params or {})},
            row.whatsapp_attempts,
        )


def _finish(notification_id: int, *, status: str, message_id: str | None = None, error: str | None = None,
            retry_at: datetime | None = None) -> None:
    with SessionLocal() as db:
        row = db.get(Notification, notification_id)
        if row is None:
            logger.error("WhatsApp outbox notification %s disappeared", notification_id)
            return
        row.whatsapp_status = status
        row.whatsapp_message_id = message_id
        row.whatsapp_last_error = error[:1000] if error else None
        row.whatsapp_next_attempt_at = retry_at
        row.whatsapp_started_at = None
        db.commit()


def dispatch_one() -> bool:
    if not settings.whatsapp_enabled:
        return False
    claimed = _claim_notification()
    if claimed is None:
        return False
    notification_id, mobile, token_number, public_code, details, attempts = claimed
    try:
        message_id = send_update(
            mobile=mobile,
            token_number=token_number,
            public_code=public_code,
            kind=details.pop("kind"),
            params=details,
        )
    except WhatsAppDeliveryError as error:
        retry = error.retryable and attempts < MAX_ATTEMPTS
        retry_at = utcnow() + timedelta(seconds=min(30 * (2 ** (attempts - 1)), 900)) if retry else None
        _finish(
            notification_id,
            status="pending" if retry else "failed",
            error=str(error),
            retry_at=retry_at,
        )
        logger.warning("WhatsApp notification %s failed: %s", notification_id, error)
    except ValueError as error:
        _finish(notification_id, status="failed", error=str(error))
        logger.warning("WhatsApp notification %s has invalid data: %s", notification_id, error)
    except Exception:
        logger.exception("Unexpected WhatsApp dispatch failure for notification %s", notification_id)
        retry = attempts < MAX_ATTEMPTS
        retry_at = utcnow() + timedelta(seconds=min(30 * (2 ** (attempts - 1)), 900)) if retry else None
        _finish(
            notification_id,
            status="pending" if retry else "failed",
            error="Unexpected WhatsApp dispatch error",
            retry_at=retry_at,
        )
    else:
        _finish(notification_id, status="accepted", message_id=message_id)
        logger.info("WhatsApp notification %s accepted by Meta", notification_id)
    return True


def main() -> None:
    settings.validate_security_settings()
    logger.info("WhatsApp outbox worker started; delivery enabled=%s", settings.whatsapp_enabled)
    next_tick = 0.0
    while True:
        if time.monotonic() >= next_tick:
            try:
                with SessionLocal() as db:
                    tick(db)
            except Exception:
                logger.exception("Background queue tick failed")
            next_tick = time.monotonic() + TICK_SECONDS
        try:
            processed = dispatch_one()
        except Exception:
            logger.exception("WhatsApp outbox worker iteration failed")
            processed = False
        if not processed:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
