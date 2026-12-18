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
from django.db import close_old_connections, transaction
from django.utils import timezone
from pywebpush import WebPushException, webpush

from .models import Branch, JobCard, JobCardActivityLog, PushSubscription, UserRoleProfile
from .permissions import get_hierarchy_role, get_user_branch

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def _clean_vapid_key(raw: str) -> str:
    cleaned = (raw or "").strip().strip('"').strip("'").strip("<>").strip()
    if "paste_generated" in cleaned.lower():
        return ""
    return cleaned


def get_vapid_public_key() -> str:
    return _clean_vapid_key(getattr(settings, "VAPID_PUBLIC_KEY", ""))


def _get_vapid_admin_email() -> str:
    raw = (
        getattr(settings, "VAPID_ADMIN_EMAIL", "") or "mailto:owner@tnjautohub.local"
    ).strip().strip('"').strip("'").strip("<>").strip()
    if not raw or "your_email" in raw.lower():
        return "mailto:owner@tnjautohub.local"
    if not raw.lower().startswith("mailto:"):
        return f"mailto:{raw}"
    return raw


def _vapid_configured() -> bool:
    pub = get_vapid_public_key()
    priv = _clean_vapid_key(getattr(settings, "VAPID_PRIVATE_KEY", ""))
    return bool(pub and priv)


def _send_to_subscription_list(subs_data: list[dict], payload: dict) -> dict:
    if not subs_data:
        return {"sent": 0, "removed": 0, "failed": 0, "skipped_reason": "No subscriptions"}

    if not _vapid_configured():
        return {
            "sent": 0,
            "removed": 0,
            "failed": 0,
            "skipped_reason": "VAPID keys not configured in .env",
        }

    priv_key = _clean_vapid_key(getattr(settings, "VAPID_PRIVATE_KEY", ""))
    admin_email = _get_vapid_admin_email()

    sent = 0
    removed = 0
    failed = 0
    encoded = json.dumps(payload)

    for sub in subs_data:
        sub_info = {
            "endpoint": sub["endpoint"],
            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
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
                try:
                    PushSubscription.objects.filter(id=sub["id"]).delete()
                    removed += 1
                except Exception:
                    pass
            else:
                failed += 1
                logger.warning("WebPush failed for sub %s: %s", sub["id"], exc)
        except Exception as exc:
            failed += 1
            logger.warning("Unexpected WebPush error for sub %s: %s", sub["id"], exc)

    close_old_connections()
    return {"sent": sent, "removed": removed, "failed": failed}


def _get_eligible_subscriptions(
    *, is_alert_or_billing: bool, branch_id: int | None
) -> list[dict]:
    """
    Resolve all active device subscriptions matching branch & notification rules:
    - SUPER_ADMIN (HQ_ONLY default): receives HQ events (or branch_id=None).
    - SUPER_ADMIN (ALL_BRANCHES): receives events from ALL branches (HQ + Franchises).
    - FRANCHISE_OWNER (ASSIGNED_BRANCH): receives ONLY events from their own branch.
    """
    qs = PushSubscription.objects.filter(is_active=True, user__is_active=True).select_related(
        "user", "user__role_profile", "user__role_profile__branch", "branch"
    )
    if not is_alert_or_billing:
        qs = qs.filter(notification_mode=PushSubscription.NotificationMode.ALL_STAGES)

    target_branch = Branch.objects.filter(id=branch_id).first() if branch_id else None
    is_hq_event = target_branch is None or target_branch.is_headquarters

    eligible: list[dict] = []
    for sub in qs:
        h_role = get_hierarchy_role(sub.user)
        if h_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            if sub.branch_scope == PushSubscription.BranchScope.ALL_BRANCHES or is_hq_event:
                eligible.append(
                    {
                        "id": sub.id,
                        "endpoint": sub.endpoint,
                        "p256dh": sub.p256dh,
                        "auth": sub.auth,
                    }
                )
        elif h_role == UserRoleProfile.HierarchyRole.FRANCHISE_OWNER:
            owner_branch_id = sub.branch_id or (
                get_user_branch(sub.user).id if get_user_branch(sub.user) else None
            )
            if owner_branch_id and branch_id and owner_branch_id == branch_id:
                eligible.append(
                    {
                        "id": sub.id,
                        "endpoint": sub.endpoint,
                        "p256dh": sub.p256dh,
                        "auth": sub.auth,
                    }
                )
    return eligible


def dispatch_push_notification(
    *,
    title: str,
    body: str,
    event_type: str,
    url: str = "/",
    branch_id: int | None = None,
    is_alert_or_billing: bool = False,
    sync: bool = False,
) -> dict | None:
    """Queue a Web Push payload to all eligible devices across Super Admins & Franchise Owners."""
    subs_data = _get_eligible_subscriptions(
        is_alert_or_billing=is_alert_or_billing,
        branch_id=branch_id,
    )
    branch_tag = ""
    if branch_id:
        br = Branch.objects.filter(id=branch_id).only("code", "is_headquarters").first()
        if br and not br.is_headquarters:
            branch_tag = f"[{br.code}] "

    ist_str = timezone.now().astimezone(IST).strftime("%I:%M %p IST")
    payload = {
        "title": f"{branch_tag}{title}",
        "body": f"{body} ({ist_str})",
        "event_type": event_type,
        "url": url,
        "timestamp": timezone.now().isoformat(),
    }

    if sync:
        return _send_to_subscription_list(subs_data, payload)

    if not subs_data or not _vapid_configured():
        return None

    def _spawn():
        thread = threading.Thread(
            target=_send_to_subscription_list,
            args=(subs_data, payload),
            daemon=True,
        )
        thread.start()

    transaction.on_commit(_spawn)
    return None


def send_test_push_to_user(user) -> dict:
    subs_data = list(
        PushSubscription.objects.filter(user=user, is_active=True).values(
            "id", "endpoint", "p256dh", "auth"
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
    return _send_to_subscription_list(subs_data, payload)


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
