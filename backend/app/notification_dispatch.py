"""Start notification workflows from durable work already in the database."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import or_, select, update

from . import leases
from .automation_budget import reserve
from .config import settings
from .customer_mail import expire_claims, stamp
from .db import SessionLocal
from .errors import ApiError
from .models import Alert, WorkerLease, notices

log = logging.getLogger("autorax.notifications")


def dispatch_due():
    token = settings.n8n_webhook_token
    if not token or settings.autorax_mode != "standard":
        return
    now = datetime.now(timezone.utc)
    clock = stamp(now)
    telegram_pending = select(Alert.alert_id).where(
        Alert.channel == "telegram",
        or_(Alert.status == "pending", (Alert.status == "sending") & (Alert.lease_expires_at <= now)),
        or_(Alert.next_attempt_at.is_(None), Alert.next_attempt_at <= now))
    mail_pending = select(notices.c.id).where(
        notices.c.state == "pending",
        or_(notices.c.mail_next_attempt_at.is_(None), notices.c.mail_next_attempt_at <= clock))

    for kind, url, queue in (
        ("telegram", settings.n8n_telegram_dispatch_webhook_url, telegram_pending),
        ("email", settings.n8n_customer_email_webhook_url, mail_pending),
    ):
        if not url.startswith("https://"):
            continue
        resource = f"notifications:{kind}"
        with SessionLocal() as db:
            if kind == "email":
                expire_claims(db, clock)
                db.commit()
            if db.scalar(queue.limit(1)) is None:
                continue
            try:
                owner = leases.claim(db, resource)
            except ApiError as exc:
                if exc.code != "batch_in_progress":
                    raise
                continue
            if not reserve(2):
                leases.release(db, resource, owner)
                return
            try:
                response = httpx.post(url, json={}, headers={"X-AutoraX-Webhook-Token": token},
                                      timeout=8, follow_redirects=False)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                # A timed-out webhook may still run. Leave its cooldown and budget reservation in place.
                log.warning("%s workflow dispatch unavailable (%s)", kind, type(exc).__name__)
                continue
            db.execute(update(WorkerLease).where(WorkerLease.resource == resource, WorkerLease.owner == owner)
                       .values(expires_at=datetime.now(timezone.utc) + timedelta(seconds=90)))
            db.commit()


async def run(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(dispatch_due)
        except Exception:
            log.error("Notification dispatch could not complete a database sweep.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
        except TimeoutError:
            continue
