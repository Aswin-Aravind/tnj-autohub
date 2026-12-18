"""
Core transactional domain services for T&J AutoHub:
- Plate Trie synchronization
- Min-Heap bay recommendation
- Atomic vehicle check-in with vehicle-locked 5+1 loyalty redemption
- Kanban workflow transitions with QC gate & detailing DAG validation
- Split-tender billing, warranty issuance, and WhatsApp notification logging
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, List, Optional

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .dsa_engine import (
    BayCandidate,
    BaySchedulerMinHeap,
    DetailingStageDAG,
    PlateAutocompleteTrie,
    plate_trie,
)
from .models import (
    Bay,
    Branch,
    Employee,
    JobCard,
    JobCardActivityLog,
    JobCardService,
    ServiceItem,
    ServicePrice,
    ShopSettings,
    Vehicle,
    WarrantyRecord,
    WhatsAppMessageLog,
)
from .push_services import actor_label, dispatch_push_notification, log_job_activity


def get_shop_settings() -> ShopSettings:
    obj, _ = ShopSettings.objects.get_or_create(
        id=1,
        defaults={
            "shop_name": "T&J AutoHub",
            "location": "Kappela Junction, Ayamkudy",
            "loyalty_target_stamps": 5,
            "damage_deduction_cap_percent": Decimal("20.00"),
            "whatsapp_rate_limit_per_min": 30,
        },
    )
    return obj


def _vehicle_to_trie_payload(vehicle: Vehicle) -> dict:
    return {
        "id": vehicle.id,
        "registration_number": vehicle.registration_number,
        "owner_name": vehicle.owner_name,
        "whatsapp_number": vehicle.whatsapp_number,
        "vehicle_class": vehicle.vehicle_class,
        "make_model": vehicle.make_model,
        "color": vehicle.color,
        "wash_stamps": vehicle.wash_stamps,
        "total_visits": vehicle.total_visits,
    }


def sync_plate_trie() -> None:
    vehicles = Vehicle.objects.all().only(
        "id",
        "registration_number",
        "owner_name",
        "whatsapp_number",
        "vehicle_class",
        "make_model",
        "color",
        "wash_stamps",
        "total_visits",
    )
    plate_trie.load_bulk(
        (v.registration_number, _vehicle_to_trie_payload(v)) for v in vehicles
    )


def ensure_trie_loaded() -> None:
    if not plate_trie.is_loaded:
        sync_plate_trie()


def upsert_vehicle_in_trie(vehicle: Vehicle) -> None:
    ensure_trie_loaded()
    plate_trie.insert(vehicle.registration_number, _vehicle_to_trie_payload(vehicle))


def _determine_bay_requirements(services: Iterable[ServiceItem]) -> tuple[str, bool, bool]:
    codes = {s.code for s in services}
    categories = {s.category for s in services}
    requires_lift = "underbody-coating" in codes
    requires_ir = "ceramic-coating" in codes

    if "ceramic-coating" in codes or "ppf-coating" in codes:
        preferred_type = Bay.BayType.COATING
    elif ServiceItem.Category.STAGED_DETAILING in categories:
        preferred_type = Bay.BayType.DETAILING
    else:
        preferred_type = Bay.BayType.WASH
    return preferred_type, requires_lift, requires_ir


def recommend_bay_for_services(services: Iterable[ServiceItem], now=None) -> Optional[Bay]:
    now = now or timezone.now()
    preferred_type, requires_lift, requires_ir = _determine_bay_requirements(services)
    active_bays = list(Bay.objects.filter(is_active=True))
    candidates = [
        BayCandidate(
            bay_id=b.id,
            name=b.name,
            bay_type=b.bay_type,
            has_hydraulic_lift=b.has_hydraulic_lift,
            has_ir_curing_lamp=b.has_ir_curing_lamp,
            busy_until=b.busy_until,
        )
        for b in active_bays
    ]
    chosen = BaySchedulerMinHeap.select_best_bay(
        bays=candidates,
        now=now,
        preferred_bay_type=preferred_type,
        requires_lift=requires_lift,
        requires_ir_lamp=requires_ir,
    )
    if not chosen:
        return None
    return next((b for b in active_bays if b.id == chosen.bay_id), None)


def _generate_job_number(target_date: Optional[date] = None) -> str:
    d = target_date or timezone.localdate()
    today_prefix = d.strftime("%Y%m%d")
    base = f"TNJ-{today_prefix}-"
    existing_count = JobCard.objects.filter(job_number__startswith=base).count() + 1
    candidate = f"{base}{existing_count:04d}"
    while JobCard.objects.filter(job_number=candidate).exists():
        existing_count += 1
        candidate = f"{base}{existing_count:04d}"
    return candidate


def _log_whatsapp(
    recipient_phone: str,
    recipient_name: str,
    message_type: str,
    payload_text: str,
    job_card: Optional[JobCard] = None,
    opted_out: bool = False,
) -> WhatsAppMessageLog:
    if opted_out:
        status = WhatsAppMessageLog.DeliveryStatus.SKIPPED_OPT_OUT
    elif getattr(settings, "WHATSAPP_MODE", "SIMULATED") == "SIMULATED":
        status = WhatsAppMessageLog.DeliveryStatus.SIMULATED
    else:
        status = WhatsAppMessageLog.DeliveryStatus.QUEUED

    return WhatsAppMessageLog.objects.create(
        recipient_phone=recipient_phone,
        recipient_name=recipient_name,
        message_type=message_type,
        job_card=job_card,
        payload_text=payload_text,
        status=status,
        provider_message_id=f"sim-{uuid.uuid4().hex[:10]}" if status == WhatsAppMessageLog.DeliveryStatus.SIMULATED else "",
    )


@transaction.atomic
def create_job_card_checkin(
    *,
    registration_number: str,
    owner_name: str,
    whatsapp_number: str,
    vehicle_class: str,
    service_ids: List[int],
    make_model: str = "",
    color: str = "",
    bay_id: Optional[int] = None,
    assigned_employee_id: Optional[int] = None,
    intake_notes: str = "",
    belongings_notes: str = "",
    belongings_acknowledged: bool = False,
    advance_paid: Decimal = Decimal("0.00"),
    extra_discount: Decimal = Decimal("0.00"),
    branch_id: Optional[int] = None,
    activity_date: Optional[date] = None,
    actor=None,
) -> JobCard:
    if not service_ids:
        raise ValidationError("Select at least one service to create a Job Card.")

    normalized_plate = PlateAutocompleteTrie.normalize_plate(registration_number)
    if not normalized_plate:
        raise ValidationError("Vehicle registration number is required.")

    shop_cfg = get_shop_settings()
    now = timezone.now()
    target_date = activity_date or timezone.localdate()
    if activity_date and activity_date != timezone.localdate():
        from datetime import datetime as _dt
        from zoneinfo import ZoneInfo

        local_time = timezone.localtime(now).time()
        checked_in_dt = timezone.make_aware(
            _dt.combine(activity_date, local_time), ZoneInfo("Asia/Kolkata")
        )
    else:
        checked_in_dt = now

    vehicle = Vehicle.objects.select_for_update().filter(
        registration_number=normalized_plate
    ).first()
    if vehicle is None:
        vehicle = Vehicle.objects.create(
            registration_number=normalized_plate,
            owner_name=owner_name,
            whatsapp_number=whatsapp_number,
            vehicle_class=vehicle_class,
            make_model=make_model,
            color=color,
        )
    else:
        vehicle.owner_name = owner_name or vehicle.owner_name
        vehicle.whatsapp_number = whatsapp_number or vehicle.whatsapp_number
        vehicle.vehicle_class = vehicle_class or vehicle.vehicle_class
        if make_model:
            vehicle.make_model = make_model
        if color:
            vehicle.color = color
        vehicle.save()

    services = list(ServiceItem.objects.filter(id__in=service_ids, is_active=True))
    if len(services) != len(set(service_ids)):
        raise ValidationError("One or more selected services were not found or inactive.")

    prices_by_svc = {
        sp.service_id: sp
        for sp in ServicePrice.objects.filter(
            service_id__in=[s.id for s in services],
            vehicle_class=vehicle.vehicle_class,
        )
    }
    missing = [s.name for s in services if s.id not in prices_by_svc]
    if missing:
        raise ValidationError(
            f"Missing {vehicle.vehicle_class} pricing for: {', '.join(missing)}"
        )

    bay = (
        Bay.objects.filter(id=bay_id, is_active=True).first()
        if bay_id
        else recommend_bay_for_services(services, now=now)
    )
    employee = (
        Employee.objects.filter(id=assigned_employee_id, is_active=True).first()
        if assigned_employee_id
        else None
    )

    total_minutes = sum(prices_by_svc[s.id].estimated_minutes for s in services)
    est_completion = now + timedelta(minutes=total_minutes)

    has_detailing = any(
        s.category == ServiceItem.Category.STAGED_DETAILING for s in services
    )

    # Check vehicle-locked 5+1 loyalty redemption eligibility
    can_redeem_loyalty = vehicle.wash_stamps >= shop_cfg.loyalty_target_stamps
    loyalty_applied = False
    subtotal = Decimal("0.00")
    loyalty_discount = Decimal("0.00")

    line_payloads = []
    for svc in services:
        sp = prices_by_svc[svc.id]
        unit_price = sp.price
        subtotal += unit_price

        is_free_line = False
        line_discount = Decimal("0.00")
        if can_redeem_loyalty and not loyalty_applied and svc.is_loyalty_stamp_eligible:
            is_free_line = True
            line_discount = unit_price
            loyalty_discount += unit_price
            loyalty_applied = True

        net_line = max(Decimal("0.00"), unit_price - line_discount)
        comm_pct = (
            employee.default_commission_percent
            if employee and employee.default_commission_percent > sp.technician_commission_percent
            else sp.technician_commission_percent
        )
        commission_amount = (net_line * comm_pct / Decimal("100.00")).quantize(
            Decimal("0.01")
        )
        line_payloads.append(
            {
                "service": svc,
                "unit_price": unit_price,
                "discount_amount": line_discount,
                "commission_amount": commission_amount,
                "is_loyalty_free": is_free_line,
            }
        )

    if loyalty_applied:
        # Reset vehicle stamps immediately inside transaction to prevent double redemption
        vehicle.wash_stamps = 0
        vehicle.save(update_fields=["wash_stamps"])

    total_amount = max(Decimal("0.00"), subtotal - loyalty_discount - extra_discount)
    if advance_paid >= total_amount and total_amount > 0:
        payment_status = JobCard.PaymentStatus.PAID
    elif advance_paid > 0:
        payment_status = JobCard.PaymentStatus.PARTIAL
    elif total_amount == Decimal("0.00"):
        payment_status = JobCard.PaymentStatus.PAID
    else:
        payment_status = JobCard.PaymentStatus.PENDING

    branch = (
        Branch.objects.filter(id=branch_id, is_active=True).first()
        if branch_id
        else (bay.branch if bay and bay.branch else Branch.objects.filter(is_headquarters=True).first())
    )

    job_card = JobCard.objects.create(
        branch=branch,
        job_number=_generate_job_number(target_date),
        vehicle=vehicle,
        bay=bay,
        assigned_employee=employee,
        status=JobCard.Status.CHECKED_IN,
        current_detailing_stage="WASH_DECON" if has_detailing else "",
        intake_notes=intake_notes,
        belongings_notes=belongings_notes,
        belongings_acknowledged=belongings_acknowledged,
        is_free_loyalty_wash=loyalty_applied,
        subtotal=subtotal,
        loyalty_discount=loyalty_discount,
        extra_discount=extra_discount,
        total_amount=total_amount,
        advance_paid=advance_paid,
        payment_status=payment_status,
        estimated_completion_at=est_completion,
        checked_in_at=checked_in_dt,
    )

    JobCardService.objects.bulk_create(
        [JobCardService(job_card=job_card, **item) for item in line_payloads]
    )

    if bay is not None:
        bay.busy_until = max(bay.busy_until, est_completion) if bay.busy_until else est_completion
        bay.save(update_fields=["busy_until"])

    upsert_vehicle_in_trie(vehicle)

    by_name = actor_label(actor)
    svc_names = ", ".join(s.name for s in services[:3])
    log_job_activity(
        job_card=job_card,
        action=JobCardActivityLog.Action.CHECKED_IN,
        to_status=JobCard.Status.CHECKED_IN,
        summary=f"Checked in by {by_name} ({svc_names})",
        user=actor,
    )
    dispatch_push_notification(
        title=f"New Job Card: {vehicle.registration_number}",
        body=f"Checked in by {by_name} — {svc_names}",
        event_type="JOB_CREATED",
        url="/",
        branch_id=job_card.branch_id,
        is_alert_or_billing=True,
    )
    return job_card


ALLOWED_KANBAN_TRANSITIONS = {
    JobCard.Status.CHECKED_IN: {JobCard.Status.IN_BAY, JobCard.Status.CANCELLED},
    JobCard.Status.IN_BAY: {JobCard.Status.FINAL_QC, JobCard.Status.CANCELLED},
    JobCard.Status.FINAL_QC: {JobCard.Status.READY, JobCard.Status.IN_BAY, JobCard.Status.CANCELLED},
    JobCard.Status.READY: {JobCard.Status.DELIVERED, JobCard.Status.FINAL_QC},
    JobCard.Status.DELIVERED: set(),
    JobCard.Status.CANCELLED: set(),
}


def _issue_warranties_if_needed(job_card: JobCard) -> None:
    today = timezone.localdate()
    existing_service_ids = set(
        job_card.warranties.values_list("service_id", flat=True)
    )
    for line in job_card.line_items.select_related("service"):
        svc = line.service
        if svc.requires_warranty and svc.id not in existing_service_ids:
            months = svc.default_warranty_months or 12
            valid_until = today + timedelta(days=30 * months)
            WarrantyRecord.objects.create(
                vehicle=job_card.vehicle,
                job_card=job_card,
                service=svc,
                certificate_code=f"TNJ-WAR-{job_card.id}-{svc.id}-{uuid.uuid4().hex[:4].upper()}",
                valid_from=today,
                valid_until=valid_until,
            )


def _award_wash_stamp_if_eligible(job_card: JobCard, vehicle: Vehicle) -> bool:
    if job_card.is_free_loyalty_wash or job_card.loyalty_stamp_awarded:
        return False
    has_stamp_service = job_card.line_items.filter(
        service__is_loyalty_stamp_eligible=True
    ).exists()
    if not has_stamp_service:
        return False

    shop_cfg = get_shop_settings()
    if vehicle.wash_stamps < shop_cfg.loyalty_target_stamps:
        vehicle.wash_stamps += 1
        vehicle.save(update_fields=["wash_stamps"])
    job_card.loyalty_stamp_awarded = True
    job_card.save(update_fields=["loyalty_stamp_awarded"])
    return True


@transaction.atomic
def transition_job_status(
    *,
    job_card: JobCard,
    target_status: str,
    qc_passed: Optional[bool] = None,
    qc_inspector_id: Optional[int] = None,
    bay_id: Optional[int] = None,
    assigned_employee_id: Optional[int] = None,
    actor=None,
) -> JobCard:
    job_card = JobCard.objects.select_for_update().get(pk=job_card.pk)
    vehicle = Vehicle.objects.select_for_update().get(pk=job_card.vehicle_id)
    now = timezone.now()
    prev_status = job_card.status

    if target_status != job_card.status:
        allowed = ALLOWED_KANBAN_TRANSITIONS.get(job_card.status, set())
        if target_status not in allowed:
            raise ValidationError(
                f"Invalid transition from {job_card.status} to {target_status}."
            )

    if qc_passed is not None:
        job_card.qc_passed = qc_passed
    if qc_inspector_id is not None:
        job_card.qc_inspector = Employee.objects.filter(id=qc_inspector_id).first()
    if bay_id is not None:
        job_card.bay = Bay.objects.filter(id=bay_id, is_active=True).first()
    if assigned_employee_id is not None:
        job_card.assigned_employee = Employee.objects.filter(
            id=assigned_employee_id, is_active=True
        ).first()

    if target_status in {JobCard.Status.READY, JobCard.Status.DELIVERED} and not job_card.qc_passed:
        raise ValidationError("Final QC sign-off is required before marking Ready or Delivered.")

    if target_status == JobCard.Status.CANCELLED and job_card.is_free_loyalty_wash:
        shop_cfg = get_shop_settings()
        vehicle.wash_stamps = shop_cfg.loyalty_target_stamps
        vehicle.save(update_fields=["wash_stamps"])

    if target_status == JobCard.Status.READY and job_card.status != JobCard.Status.READY:
        job_card.completed_at = now
        if job_card.bay:
            job_card.bay.busy_until = None
            job_card.bay.save(update_fields=["busy_until"])
        _log_whatsapp(
            recipient_phone=vehicle.whatsapp_number,
            recipient_name=vehicle.owner_name,
            message_type=WhatsAppMessageLog.MessageType.READY_ALERT,
            payload_text=(
                f"Hi {vehicle.owner_name}, your vehicle {vehicle.registration_number} "
                f"(Job {job_card.job_number}) has passed Final QC at T&J AutoHub and is READY for pickup!"
            ),
            job_card=job_card,
            opted_out=vehicle.whatsapp_opted_out,
        )

    if target_status == JobCard.Status.DELIVERED and job_card.status != JobCard.Status.DELIVERED:
        job_card.delivered_at = now
        if job_card.bay and job_card.bay.busy_until:
            job_card.bay.busy_until = None
            job_card.bay.save(update_fields=["busy_until"])
        vehicle.total_visits += 1
        vehicle.last_visit_at = now
        vehicle.save(update_fields=["total_visits", "last_visit_at"])
        _issue_warranties_if_needed(job_card)
        if job_card.payment_status == JobCard.PaymentStatus.PAID:
            _award_wash_stamp_if_eligible(job_card, vehicle)

    job_card.status = target_status
    job_card.save()
    upsert_vehicle_in_trie(vehicle)

    by_name = actor_label(actor)
    stage_display = job_card.get_status_display()
    log_job_activity(
        job_card=job_card,
        action=JobCardActivityLog.Action.STATUS_CHANGED,
        from_status=prev_status,
        to_status=target_status,
        summary=f"Moved {prev_status} -> {stage_display} by {by_name}",
        user=actor,
    )
    if target_status in {JobCard.Status.READY, JobCard.Status.DELIVERED}:
        title = (
            f"Ready for Pickup: {vehicle.registration_number}"
            if target_status == JobCard.Status.READY
            else f"Vehicle Delivered: {vehicle.registration_number}"
        )
        dispatch_push_notification(
            title=title,
            body=f"{vehicle.registration_number} moved to {stage_display} — Updated by {by_name}",
            event_type="JOB_READY_DELIVERED",
            url="/",
            branch_id=job_card.branch_id,
            is_alert_or_billing=True,
        )
    else:
        dispatch_push_notification(
            title=f"Stage Update: {vehicle.registration_number}",
            body=f"{vehicle.registration_number} moved to {stage_display} — Updated by {by_name}",
            event_type="JOB_STAGE_CHANGED",
            url="/",
            branch_id=job_card.branch_id,
            is_alert_or_billing=False,
        )

    return job_card


@transaction.atomic
def advance_detailing_stage(
    job_card: JobCard, target_stage: str, actor=None
) -> JobCard:
    job_card = JobCard.objects.select_for_update().get(pk=job_card.pk)
    prev_stage = job_card.current_detailing_stage
    if not DetailingStageDAG.can_transition(job_card.current_detailing_stage, target_stage):
        valid = DetailingStageDAG.valid_next_stages(job_card.current_detailing_stage)
        raise ValidationError(
            f"Cannot jump from '{job_card.current_detailing_stage or 'START'}' to '{target_stage}'. "
            f"Valid next stages: {valid}"
        )
    job_card.current_detailing_stage = target_stage
    job_card.save(update_fields=["current_detailing_stage"])

    by_name = actor_label(actor)
    stage_label = DetailingStageDAG.LABELS.get(target_stage, target_stage)
    log_job_activity(
        job_card=job_card,
        action=JobCardActivityLog.Action.DETAILING_STAGE,
        from_status=prev_stage,
        to_status=target_stage,
        summary=f"Detailing stage -> {stage_label} by {by_name}",
        user=actor,
    )
    dispatch_push_notification(
        title=f"Detailing Progress: {job_card.vehicle.registration_number}",
        body=f"{job_card.vehicle.registration_number} moved to {stage_label} — Updated by {by_name}",
        event_type="DETAILING_STAGE",
        url="/",
        branch_id=job_card.branch_id,
        is_alert_or_billing=False,
    )
    return job_card


@transaction.atomic
def settle_job_payment(
    *,
    job_card: JobCard,
    cash_paid: Decimal = Decimal("0.00"),
    upi_paid: Decimal = Decimal("0.00"),
    card_paid: Decimal = Decimal("0.00"),
    extra_discount: Optional[Decimal] = None,
    actor=None,
) -> JobCard:
    job_card = JobCard.objects.select_for_update().get(pk=job_card.pk)
    vehicle = Vehicle.objects.select_for_update().get(pk=job_card.vehicle_id)
    shop_cfg = get_shop_settings()

    if extra_discount is not None:
        job_card.extra_discount = max(Decimal("0.00"), extra_discount)
        job_card.total_amount = max(
            Decimal("0.00"),
            job_card.subtotal - job_card.loyalty_discount - job_card.extra_discount,
        )

    job_card.cash_paid = max(Decimal("0.00"), cash_paid)
    job_card.upi_paid = max(Decimal("0.00"), upi_paid)
    job_card.card_paid = max(Decimal("0.00"), card_paid)

    total_paid = (
        job_card.advance_paid
        + job_card.cash_paid
        + job_card.upi_paid
        + job_card.card_paid
    )

    if total_paid >= job_card.total_amount:
        job_card.payment_status = JobCard.PaymentStatus.PAID
    elif total_paid > Decimal("0.00"):
        job_card.payment_status = JobCard.PaymentStatus.PARTIAL
    else:
        job_card.payment_status = JobCard.PaymentStatus.PENDING

    job_card.save()

    if job_card.payment_status == JobCard.PaymentStatus.PAID:
        stamp_awarded = _award_wash_stamp_if_eligible(job_card, vehicle)
        vehicle.refresh_from_db()

        _log_whatsapp(
            recipient_phone=vehicle.whatsapp_number,
            recipient_name=vehicle.owner_name,
            message_type=WhatsAppMessageLog.MessageType.INVOICE,
            payload_text=(
                f"T&J AutoHub Invoice ({job_card.job_number}) for {vehicle.registration_number}: "
                f"Subtotal Rs.{job_card.subtotal}, Loyalty Discount Rs.{job_card.loyalty_discount}, "
                f"Net Paid Rs.{job_card.total_amount}. Thank you for visiting Kappela Junction, Ayamkudy!"
            ),
            job_card=job_card,
            opted_out=vehicle.whatsapp_opted_out,
        )

        if stamp_awarded or job_card.is_free_loyalty_wash:
            if job_card.is_free_loyalty_wash:
                stamp_msg = (
                    f"Congratulations {vehicle.owner_name}! You redeemed your FREE 6th wash on "
                    f"{vehicle.registration_number}. Your loyalty card starts fresh at 0/{shop_cfg.loyalty_target_stamps} stamps."
                )
            elif vehicle.wash_stamps >= shop_cfg.loyalty_target_stamps:
                stamp_msg = (
                    f"Loyalty Update ({vehicle.registration_number}): {vehicle.wash_stamps}/{shop_cfg.loyalty_target_stamps} stamps! "
                    f"Your NEXT Full Body Wash is FREE (valid for {vehicle.registration_number} only)."
                )
            else:
                stamp_msg = (
                    f"Loyalty Update ({vehicle.registration_number}): Wash {vehicle.wash_stamps} of "
                    f"{shop_cfg.loyalty_target_stamps} completed! Valid for {vehicle.registration_number} only."
                )
            _log_whatsapp(
                recipient_phone=vehicle.whatsapp_number,
                recipient_name=vehicle.owner_name,
                message_type=WhatsAppMessageLog.MessageType.STAMP_PASS,
                payload_text=stamp_msg,
                job_card=job_card,
                opted_out=vehicle.whatsapp_opted_out,
            )

    upsert_vehicle_in_trie(vehicle)
    by_name = actor_label(actor)
    log_job_activity(
        job_card=job_card,
        action=JobCardActivityLog.Action.PAYMENT_SETTLED,
        to_status=job_card.payment_status,
        summary=f"Payment settled ({job_card.payment_status}) Rs.{job_card.total_amount} by {by_name}",
        user=actor,
    )
    if job_card.payment_status == JobCard.PaymentStatus.PAID:
        dispatch_push_notification(
            title=f"Invoice Paid: {vehicle.registration_number}",
            body=f"Rs.{job_card.total_amount} collected — Updated by {by_name}",
            event_type="PAYMENT_PAID",
            url="/",
            branch_id=job_card.branch_id,
            is_alert_or_billing=True,
        )
    return job_card

