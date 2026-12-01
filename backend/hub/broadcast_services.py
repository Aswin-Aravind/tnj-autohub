"""
Phase 4 WhatsApp Broadcast Queue & Opt-Out Management for T&J AutoHub.

Combines:
- Cohort segmentation (ALL, LOYALTY_4_PLUS, CHURN_30_DAYS, DETAILING_CLIENTS)
- FIFO deque dispatch + SlidingWindowRateLimiter pacing
- Opt-out ("STOP" / "START") compliance
"""

from __future__ import annotations

import uuid
from collections import deque
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .dsa_engine import SlidingWindowRateLimiter
from .models import (
    OfferCampaign,
    ServiceItem,
    Vehicle,
    WhatsAppMessageLog,
)
from .services import get_shop_settings

ESTIMATED_META_MARKETING_COST_INR = Decimal("0.80")


def _render_offer_text(template_text: str, vehicle: Vehicle) -> str:
    return (
        template_text.replace("{owner_name}", vehicle.owner_name or "Valued Customer")
        .replace("{plate}", vehicle.registration_number)
    )


def resolve_campaign_vehicles(audience: str) -> list[Vehicle]:
    """Return deduplicated (by whatsapp_number) target Vehicles matching cohort criteria."""
    shop_cfg = get_shop_settings()
    qs = Vehicle.objects.exclude(whatsapp_number="").order_by("id")

    if audience == OfferCampaign.Audience.LOYALTY_4_PLUS:
        threshold = max(1, shop_cfg.loyalty_target_stamps - 1)
        qs = qs.filter(wash_stamps__gte=threshold)
    elif audience == OfferCampaign.Audience.CHURN_30_DAYS:
        cutoff = timezone.now() - timedelta(days=30)
        qs = qs.filter(
            Q(last_visit_at__lt=cutoff)
            | (Q(last_visit_at__isnull=True) & Q(created_at__lt=cutoff))
        )
    elif audience == OfferCampaign.Audience.DETAILING_CLIENTS:
        qs = qs.filter(
            job_cards__line_items__service__category=ServiceItem.Category.STAGED_DETAILING
        ).distinct()

    # Deduplicate by whatsapp_number so a customer with multiple vehicles gets 1 promo message
    seen_phones: dict[str, Vehicle] = {}
    opted_out_phones: set[str] = set(
        Vehicle.objects.filter(whatsapp_opted_out=True).values_list(
            "whatsapp_number", flat=True
        )
    )
    for v in qs:
        phone = v.whatsapp_number.strip()
        if not phone:
            continue
        if phone not in seen_phones:
            seen_phones[phone] = v
            if phone in opted_out_phones and not v.whatsapp_opted_out:
                v.whatsapp_opted_out = True
    return list(seen_phones.values())


def preview_campaign_audience(audience: str) -> dict:
    vehicles = resolve_campaign_vehicles(audience)
    opted_out = sum(1 for v in vehicles if v.whatsapp_opted_out)
    eligible = len(vehicles) - opted_out
    est_cost = (Decimal(eligible) * ESTIMATED_META_MARKETING_COST_INR).quantize(
        Decimal("0.01")
    )
    return {
        "audience": audience,
        "total_matched": len(vehicles),
        "eligible_recipients": eligible,
        "opted_out_excluded": opted_out,
        "estimated_cost_inr": est_cost,
    }


@transaction.atomic
def dispatch_offer_campaign(
    *,
    campaign_id: int,
    rate_limiter: Optional[SlidingWindowRateLimiter] = None,
) -> OfferCampaign:
    """
    Enqueue cohort recipients into a FIFO deque and dispatch through SlidingWindowRateLimiter.
    Recipients exceeding the current minute's quota are persisted as QUEUED for paced follow-up.
    """
    campaign = OfferCampaign.objects.select_for_update().get(pk=campaign_id)
    shop_cfg = get_shop_settings()
    limiter = rate_limiter or SlidingWindowRateLimiter(
        max_requests=shop_cfg.whatsapp_rate_limit_per_min,
        window_seconds=60.0,
    )

    vehicles = resolve_campaign_vehicles(campaign.target_audience)
    fifo_queue: deque[Vehicle] = deque(vehicles)

    sent_now = 0
    skipped_now = 0
    queued_now = 0
    is_simulated = getattr(settings, "WHATSAPP_MODE", "SIMULATED") == "SIMULATED"

    while fifo_queue:
        vehicle = fifo_queue.popleft()
        payload = _render_offer_text(campaign.message_text, vehicle)

        if vehicle.whatsapp_opted_out:
            WhatsAppMessageLog.objects.create(
                recipient_phone=vehicle.whatsapp_number,
                recipient_name=vehicle.owner_name,
                message_type=WhatsAppMessageLog.MessageType.OFFER,
                campaign=campaign,
                payload_text=payload,
                status=WhatsAppMessageLog.DeliveryStatus.SKIPPED_OPT_OUT,
            )
            skipped_now += 1
            continue

        if limiter.allow():
            delivery_status = (
                WhatsAppMessageLog.DeliveryStatus.SIMULATED
                if is_simulated
                else WhatsAppMessageLog.DeliveryStatus.SENT
            )
            WhatsAppMessageLog.objects.create(
                recipient_phone=vehicle.whatsapp_number,
                recipient_name=vehicle.owner_name,
                message_type=WhatsAppMessageLog.MessageType.OFFER,
                campaign=campaign,
                payload_text=payload,
                status=delivery_status,
                provider_message_id=f"offer-{uuid.uuid4().hex[:10]}",
            )
            sent_now += 1
        else:
            WhatsAppMessageLog.objects.create(
                recipient_phone=vehicle.whatsapp_number,
                recipient_name=vehicle.owner_name,
                message_type=WhatsAppMessageLog.MessageType.OFFER,
                campaign=campaign,
                payload_text=payload,
                status=WhatsAppMessageLog.DeliveryStatus.QUEUED,
            )
            queued_now += 1

    campaign.total_recipients = len(vehicles)
    campaign.sent_count = sent_now
    campaign.skipped_opt_out_count = skipped_now
    campaign.status = (
        OfferCampaign.Status.QUEUED if queued_now > 0 else OfferCampaign.Status.COMPLETED
    )
    campaign.dispatched_at = timezone.now()
    campaign.save()
    return campaign


@transaction.atomic
def process_queued_campaign_messages(
    *,
    campaign_id: int,
    rate_limiter: Optional[SlidingWindowRateLimiter] = None,
) -> OfferCampaign:
    """Process any remaining QUEUED logs for a campaign through the rate limiter."""
    campaign = OfferCampaign.objects.select_for_update().get(pk=campaign_id)
    shop_cfg = get_shop_settings()
    limiter = rate_limiter or SlidingWindowRateLimiter(
        max_requests=shop_cfg.whatsapp_rate_limit_per_min,
        window_seconds=60.0,
    )
    is_simulated = getattr(settings, "WHATSAPP_MODE", "SIMULATED") == "SIMULATED"

    queued_logs = deque(
        WhatsAppMessageLog.objects.select_for_update()
        .filter(campaign=campaign, status=WhatsAppMessageLog.DeliveryStatus.QUEUED)
        .order_by("id")
    )

    still_queued = 0
    while queued_logs:
        log = queued_logs.popleft()
        if limiter.allow():
            log.status = (
                WhatsAppMessageLog.DeliveryStatus.SIMULATED
                if is_simulated
                else WhatsAppMessageLog.DeliveryStatus.SENT
            )
            log.provider_message_id = f"offer-{uuid.uuid4().hex[:10]}"
            log.save(update_fields=["status", "provider_message_id"])
            campaign.sent_count += 1
        else:
            still_queued += 1

    campaign.status = (
        OfferCampaign.Status.QUEUED if still_queued > 0 else OfferCampaign.Status.COMPLETED
    )
    campaign.save(update_fields=["sent_count", "status"])
    return campaign


@transaction.atomic
def handle_whatsapp_opt_out(*, whatsapp_number: str, keyword: str = "STOP") -> dict:
    """Handle incoming STOP/START customer replies to maintain Meta phone quality rating."""
    clean_phone = whatsapp_number.strip()
    opt_out = keyword.strip().upper() in {"STOP", "UNSUBSCRIBE", "OPT_OUT"}
    updated = Vehicle.objects.filter(whatsapp_number=clean_phone).update(
        whatsapp_opted_out=opt_out
    )
    return {
        "whatsapp_number": clean_phone,
        "opted_out": opt_out,
        "vehicles_updated": updated,
    }

