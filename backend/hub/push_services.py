"""
Module 3: Browser Web Push Notifications (VAPID + pywebpush) & Immutable JobCard Activity Logger.
- Async background dispatch so Job Card API requests never block or fail on slow push relays.
- Auto-deletes expired/invalid browser subscriptions (HTTP 404 / 410).
"""

from __future__ import annotations

import json
import logging
import threading
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone
from pywebpush import WebPushException, webpush

from .models import JobCard, JobCardActivityLog, PushSubscription

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def get_vapid_public_key() -> str:
    return (getattr(settings, "VAPID_PUBLIC_KEY", "") or "").strip()


def _vapid_configured() -> bool:
    pub = getattr(settings, "VAPID_PUBLIC_KEY", "")
    priv = getattr(settings, "VAPID_PRIVATE_KEY", "")
    return bool(pub and priv)


def _send_to_subscription_list(sub_ids: list[int], payload: dict) -> dict:
    if not sub_ids:
        return {"sent": 0, "removed": 0, "failed": 0, "skipped_reason": "No subscriptions"}

    if not _vapid_configured():
        return {
            "sent": 0,
            "removed": 0,
            "failed": 0,
            "skipped_reason": "VAPID keys not configured in .env",
        }

    priv_key = settings.VAPID_PRIVATE_KEY.strip()
    admin_email = (
        getattr(settings, "VAPID_ADMIN_EMAIL", "") or "mailto:owner@tnjautohub.local"
    ).strip()

    sent = 0
    removed = 0
    failed = 0
    encoded = json.dumps(payload)

    for sub in PushSubscription.objects.filter(id__in=sub_ids, is_active=True):
        sub_info = {
            "endpoint": sub.endpoint,
            "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
        }
        try:
            webpush(
                subscription_info=sub_info,
                data=encoded,
                vapid_private_key=priv_key,
                vapid_claims={"sub": admin_email},
                ttl=3600,
            )
            sent += 1
        except WebPushException as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code in (404, 410):
                sub.delete()
                removed += 1
            else:
                failed += 1
                logger.warning("WebPush failed for sub %s: %s", sub.id, exc)
        except Exception as exc:
            failed += 1
            logger.warning("Unexpected WebPush error for sub %s: %s", sub.id, exc)

    return {"sent": sent, "removed": removed, "failed": failed}


def dispatch_push_notification(
    *,
    title: str,
    body: str,
    event_type: str,
    url: str = "/",
    is_alert_or_billing: bool = False,
    sync: bool = False,
) -> dict | None:
    """Queue a Web Push payload to eligible Super Admin subscriptions."""
    qs = PushSubscription.objects.filter(is_active=True, user__is_active=True)
    if not is_alert_or_billing:
        qs = qs.filter(notification_mode=PushSubscription.NotificationMode.ALL_STAGES)

    sub_ids = list(qs.values_list("id", flat=True))
    ist_str = timezone.now().astimezone(IST).strftime("%I:%M %p IST")
    payload = {
        "title": title,
        "body": f"{body} ({ist_str})",
        "event_type": event_type,
        "url": url,
        "timestamp": timezone.now().isoformat(),
    }

    if sync:
        return _send_to_subscription_list(sub_ids, payload)

    if not sub_ids or not _vapid_configured():
        return None

    thread = threading.Thread(
        target=_send_to_subscription_list,
        args=(sub_ids, payload),
        daemon=True,
    )
    thread.start()
    return None


def send_test_push_to_user(user) -> dict:
    sub_ids = list(
        PushSubscription.objects.filter(user=user, is_active=True).values_list(
            "id", flat=True
        )
    )
    ist_str = timezone.now().astimezone(IST).strftime("%d-%b %I:%M %p IST")
    payload = {
        "title": "T&J AutoHub Alert Test",
        "body": f"Phone lock-screen alerts are active! ({ist_str})",
        "event_type": "TEST_ALERT",
        "url": "/",
        "timestamp": timezone.now().isoformat(),
    }
    return _send_to_subscription_list(sub_ids, payload)


def log_job_activity(
    *,
    job_card: JobCard,
    action: str,
    summary: str,
    from_status: str = "",
    to_status: str = "",
    user=None,
) -> JobCardActivityLog:
    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    return JobCardActivityLog.objects.create(
        job_card=job_card,
        action=action,
        from_status=from_status or "",
        to_status=to_status or "",
        summary=summary[:255],
        performed_by=actor,
    )


def actor_label(user) -> str:
    if not user or not getattr(user, "is_authenticated", False):
        return "System"
    emp = getattr(user, "employee_profile", None)
    if emp:
        return emp.name
    return user.get_full_name().strip() or user.username
