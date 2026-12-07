import asyncio
import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from html import escape
from ssl import create_default_context
from uuid import UUID, uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from weconnect_contracts.notifications import NotificationFinished, NotificationRef

from app.core.settings import Settings
from app.modules.audit import record_audit
from app.modules.auth.sessions import lock_user
from app.modules.notifications.models import Notification, NotificationDelivery
from app.modules.outbox import enqueue
from app.modules.users.models import AccountStatus, Role

logger = logging.getLogger(__name__)
IN_FLIGHT = "SMTP_IN_FLIGHT"


def submit(settings: Settings, notification: Notification, address: str) -> tuple[str, str | None]:
    if not settings.smtp_host:
        return "FAILED", "SMTP_NOT_CONFIGURED"
    if settings.smtp_host != "mailpit" and not settings.smtp_starttls:
        return "FAILED", "SMTP_TLS_REQUIRED"

    message = EmailMessage()
    try:
        message["From"] = settings.smtp_from
        message["To"] = address
        message["Subject"] = notification.title
        message["Message-ID"] = f"<{notification.id}@weconnect.local>"
    except ValueError:
        return "FAILED", "SMTP_INVALID_HEADER"

    context = f"{notification.device_name} · {notification.rule_name}"
    message.set_content(f"{notification.message}\n\n{context}")
    message.add_alternative(
        f"<p>{escape(notification.message)}</p><p>{escape(context)}</p>", subtype="html"
    )
    smtp = smtplib.SMTP(timeout=5)
    submitting = False
    try:
        code, reply = smtp.connect(settings.smtp_host, settings.smtp_port)
        if code != 220:
            raise smtplib.SMTPConnectError(code, reply)
        if settings.smtp_starttls:
            smtp.starttls(context=create_default_context())
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.ehlo_or_helo_if_needed()
        submitting = True
        smtp.send_message(message)
        return "ACCEPTED", None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException) as error:
        if isinstance(error, smtplib.SMTPRecipientsRefused):
            code = next(iter(error.recipients.values()))[0]
        else:
            code = error.smtp_code
        return ("RETRY_PENDING" if 400 <= code < 500 else "FAILED", f"SMTP_{code}")
    except (smtplib.SMTPException, OSError):
        if submitting:
            return "FAILED", "SMTP_RESULT_AMBIGUOUS"
        return "RETRY_PENDING", "SMTP_UNAVAILABLE"
    finally:
        smtp.close()


def finish(
    db: AsyncSession,
    delivery: NotificationDelivery,
    notification: Notification,
    status: str,
    error: str | None,
) -> None:
    now = datetime.now(UTC)
    delivery.status = status
    delivery.last_error = error
    delivery.updated_at = now
    delivery.next_attempt_at = now + timedelta(seconds=15 * delivery.attempts)
    record_audit(
        db,
        actor_id=None,
        action=f"notification.{status.lower()}",
        subject="notification",
        resource_id=notification.id,
        result="SUCCESS" if status == "ACCEPTED" else "FAILED",
        correlation_id=notification.id,
    )
    if status in ("ACCEPTED", "FAILED"):
        enqueue(
            db,
            NotificationFinished(
                event_id=uuid4(),
                timestamp=now,
                correlation_id=notification.id,
                event_type="notification.sent" if status == "ACCEPTED" else "notification.failed",
                payload=NotificationRef(
                    recipient_id=notification.recipient_id, notification_id=notification.id
                ),
            ),
        )


async def claim(db: AsyncSession) -> UUID | None:
    now = datetime.now(UTC)
    row = (
        await db.execute(
            select(NotificationDelivery, Notification)
            .join(Notification, Notification.id == NotificationDelivery.notification_id)
            .where(
                NotificationDelivery.channel == "EMAIL",
                NotificationDelivery.status.in_(("PENDING", "RETRY_PENDING")),
                NotificationDelivery.next_attempt_at <= now,
            )
            .order_by(NotificationDelivery.next_attempt_at)
            .limit(1)
            .with_for_update(of=NotificationDelivery, skip_locked=True)
        )
    ).first()
    if row is None:
        return None
    delivery, notification = row
    if delivery.last_error == IN_FLIGHT:
        finish(db, delivery, notification, "FAILED", "SMTP_RESULT_AMBIGUOUS")
        return None
    delivery.attempts += 1
    delivery.updated_at = now
    delivery.next_attempt_at = now + timedelta(seconds=60)
    delivery.last_error = IN_FLIGHT
    return delivery.notification_id


async def deliver_one(engine: AsyncEngine, settings: Settings) -> bool:
    async with AsyncSession(engine) as db, db.begin():
        identifier = await claim(db)
    if identifier is None:
        return False
    async with AsyncSession(engine) as db, db.begin():
        notification = await db.get(Notification, identifier)
        delivery = await db.get(NotificationDelivery, (identifier, "EMAIL"), with_for_update=True)
        if delivery.last_error != IN_FLIGHT:
            return True
        owner = await lock_user(db, notification.recipient_id)
        if (
            owner is None
            or owner.role != Role.CLIENT
            or owner.status != AccountStatus.ACTIVE
            or not owner.email_verified
            or owner.email != delivery.requested_email
        ):
            status, error = "FAILED", "RECIPIENT_UNAVAILABLE"
        else:
            status, error = await asyncio.to_thread(submit, settings, notification, owner.email)
            if status == "RETRY_PENDING" and delivery.attempts >= 3:
                status = "FAILED"
        finish(db, delivery, notification, status, error)
    return True


async def consume(engine: AsyncEngine, settings: Settings, redis: Redis) -> None:
    cursor = "$"
    while True:
        try:
            if await deliver_one(engine, settings):
                continue
            events = await redis.xread({"core.notifications": cursor}, block=1000, count=20)
            if events:
                cursor = events[-1][1][-1][0]
        except (SQLAlchemyError, RedisError, OSError) as error:
            logger.warning("notification_consumer_retry reason=%s", type(error).__name__)
            await asyncio.sleep(1)
