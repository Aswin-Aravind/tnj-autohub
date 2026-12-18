"""
Phase 5 services for T&J AutoHub:
- Price Estimate creation & one-click conversion to JobCard
- Shop Cashbook live balances (combining Job Card collections + manual Income/Expense)
- Home Quick-Actions dashboard summary
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import List, Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from .models import (
    Branch,
    CashbookTransaction,
    Enquiry,
    Estimate,
    JobCard,
    PickupDropRequest,
    ServiceItem,
    ServicePrice,
    Vehicle,
    WarrantyRecord,
)
from .services import create_job_card_checkin


def _generate_estimate_number() -> str:
    prefix = f"EST-{timezone.localdate().strftime('%Y%m%d')}-"
    cnt = Estimate.objects.filter(estimate_number__startswith=prefix).count() + 1
    candidate = f"{prefix}{cnt:04d}"
    while Estimate.objects.filter(estimate_number=candidate).exists():
        cnt += 1
        candidate = f"{prefix}{cnt:04d}"
    return candidate


@transaction.atomic
def create_estimate(
    *,
    owner_name: str,
    whatsapp_number: str,
    vehicle_class: str,
    service_ids: List[int],
    registration_number: str = "",
    make_model: str = "",
    discount_amount: Decimal = Decimal("0.00"),
    notes: str = "",
    valid_until=None,
    branch: Branch | None = None,
) -> Estimate:
    if not service_ids:
        raise ValidationError("Select at least one service for the estimate.")

    services = list(ServiceItem.objects.filter(id__in=service_ids, is_active=True))
    if len(services) != len(set(service_ids)):
        raise ValidationError("One or more selected services were not found.")

    prices_by_svc = {
        sp.service_id: sp.price
        for sp in ServicePrice.objects.filter(
            service_id__in=[s.id for s in services], vehicle_class=vehicle_class
        )
    }
    missing = [s.name for s in services if s.id not in prices_by_svc]
    if missing:
        raise ValidationError(f"Missing {vehicle_class} pricing for: {', '.join(missing)}")

    subtotal = sum(prices_by_svc[s.id] for s in services)
    discount = max(Decimal("0.00"), discount_amount)
    total = max(Decimal("0.00"), subtotal - discount)

    return Estimate.objects.create(
        branch=branch or Branch.objects.filter(is_headquarters=True).first(),
        estimate_number=_generate_estimate_number(),
        registration_number=registration_number.upper().replace(" ", "").replace("-", ""),
        owner_name=owner_name,
        whatsapp_number=whatsapp_number,
        vehicle_class=vehicle_class,
        make_model=make_model,
        service_ids=list(service_ids),
        subtotal=subtotal,
        discount_amount=discount,
        total_amount=total,
        notes=notes,
        valid_until=valid_until or (timezone.localdate() + timedelta(days=14)),
        status=Estimate.Status.SENT,
    )


@transaction.atomic
def convert_estimate_to_job(
    *,
    estimate_id: int,
    registration_number: Optional[str] = None,
    bay_id: Optional[int] = None,
    assigned_employee_id: Optional[int] = None,
    advance_paid: Decimal = Decimal("0.00"),
) -> JobCard:
    est = Estimate.objects.select_for_update().get(pk=estimate_id)
    if est.status == Estimate.Status.CONVERTED and est.converted_job_card_id:
        raise ValidationError("Estimate is already converted to a Job Card.")

    plate = (registration_number or est.registration_number or "").strip()
    if not plate:
        raise ValidationError(
            "Vehicle registration number is required to convert an Estimate into a Job Card."
        )

    job = create_job_card_checkin(
        registration_number=plate,
        owner_name=est.owner_name,
        whatsapp_number=est.whatsapp_number,
        vehicle_class=est.vehicle_class,
        make_model=est.make_model,
        service_ids=est.service_ids,
        bay_id=bay_id,
        assigned_employee_id=assigned_employee_id,
        intake_notes=est.notes,
        advance_paid=advance_paid,
        extra_discount=est.discount_amount,
        branch_id=est.branch_id,
    )
    est.registration_number = job.vehicle.registration_number
    est.status = Estimate.Status.CONVERTED
    est.converted_job_card = job
    est.save(update_fields=["registration_number", "status", "converted_job_card"])
    return job


def _scope_branch_q(qs, branch: Branch | None):
    if branch is None:
        return qs
    if branch.is_headquarters:
        return qs.filter(Q(branch=branch) | Q(branch__isnull=True))
    return qs.filter(branch=branch)


def get_cashbook_summary(
    branch: Branch | None = None,
    target_date=None,
    date_from=None,
    date_to=None,
) -> dict:
    active_jobs = _scope_branch_q(JobCard.objects.exclude(status=JobCard.Status.CANCELLED), branch)
    if target_date:
        active_jobs = active_jobs.filter(
            Q(delivered_at__date=target_date)
            | Q(delivered_at__isnull=True, checked_in_at__date=target_date)
        )
    else:
        if date_from:
            active_jobs = active_jobs.filter(
                Q(delivered_at__date__gte=date_from)
                | Q(delivered_at__isnull=True, checked_in_at__date__gte=date_from)
            )
        if date_to:
            active_jobs = active_jobs.filter(
                Q(delivered_at__date__lte=date_to)
                | Q(delivered_at__isnull=True, checked_in_at__date__lte=date_to)
            )

    job_agg = active_jobs.aggregate(
        cash=Sum("cash_paid"),
        upi=Sum("upi_paid"),
        card=Sum("card_paid"),
        advance=Sum("advance_paid"),
    )
    job_cash = (job_agg["cash"] or Decimal("0.00")) + (job_agg["advance"] or Decimal("0.00"))
    job_upi = job_agg["upi"] or Decimal("0.00")
    job_card = job_agg["card"] or Decimal("0.00")
    total_job_income = job_cash + job_upi + job_card

    scoped_tx = _scope_branch_q(CashbookTransaction.objects.all(), branch)
    if target_date:
        scoped_tx = scoped_tx.filter(tx_date=target_date)
    else:
        if date_from:
            scoped_tx = scoped_tx.filter(tx_date__gte=date_from)
        if date_to:
            scoped_tx = scoped_tx.filter(tx_date__lte=date_to)

    # Single grouped query instead of 8 separate aggregate queries
    grouped = scoped_tx.values("tx_type", "payment_method").annotate(total=Sum("amount"))
    tx_sums = {
        (row["tx_type"], row["payment_method"]): (row["total"] or Decimal("0.00"))
        for row in grouped
    }

    def _get(tx_type: str, method: str) -> Decimal:
        return tx_sums.get((tx_type, method), Decimal("0.00"))

    inc_cash = _get(CashbookTransaction.TxType.INCOME, CashbookTransaction.PaymentMethod.CASH)
    inc_upi = _get(CashbookTransaction.TxType.INCOME, CashbookTransaction.PaymentMethod.UPI)
    inc_card = _get(CashbookTransaction.TxType.INCOME, CashbookTransaction.PaymentMethod.CARD)
    inc_bank = _get(CashbookTransaction.TxType.INCOME, CashbookTransaction.PaymentMethod.BANK)

    exp_cash = _get(CashbookTransaction.TxType.EXPENSE, CashbookTransaction.PaymentMethod.CASH)
    exp_upi = _get(CashbookTransaction.TxType.EXPENSE, CashbookTransaction.PaymentMethod.UPI)
    exp_card = _get(CashbookTransaction.TxType.EXPENSE, CashbookTransaction.PaymentMethod.CARD)
    exp_bank = _get(CashbookTransaction.TxType.EXPENSE, CashbookTransaction.PaymentMethod.BANK)

    cash_bal = (job_cash + inc_cash - exp_cash).quantize(Decimal("0.01"))
    upi_bal = (job_upi + inc_upi - exp_upi).quantize(Decimal("0.01"))
    card_bal = (job_card + inc_card - exp_card).quantize(Decimal("0.01"))
    bank_bal = (inc_bank - exp_bank).quantize(Decimal("0.01"))

    total_manual_income = (inc_cash + inc_upi + inc_card + inc_bank).quantize(Decimal("0.01"))
    total_expense = (exp_cash + exp_upi + exp_card + exp_bank).quantize(Decimal("0.01"))

    return {
        "total_job_income": total_job_income.quantize(Decimal("0.01")),
        "total_manual_income": total_manual_income,
        "total_income": (total_job_income + total_manual_income).quantize(Decimal("0.01")),
        "total_expense": total_expense,
        "available_balance": (cash_bal + upi_bal + card_bal + bank_bal).quantize(Decimal("0.01")),
        "cash_balance": cash_bal,
        "upi_balance": upi_bal,
        "card_balance": card_bal,
        "bank_balance": bank_bal,
    }


def get_home_dashboard_summary(branch: Branch | None = None, target_date=None) -> dict:
    from .models import AttendanceRecord, ConsumableItem, StockMovementLog

    target_date = target_date or timezone.localdate()
    today = timezone.localdate()

    non_cancelled = _scope_branch_q(
        JobCard.objects.exclude(status=JobCard.Status.CANCELLED), branch
    )
    job_counts = non_cancelled.aggregate(
        date_checkins=Count("id", filter=Q(checked_in_at__date=target_date)),
        date_deliveries=Count(
            "id", filter=Q(status=JobCard.Status.DELIVERED, delivered_at__date=target_date)
        ),
        active_jobs=Count("id", filter=~Q(status=JobCard.Status.DELIVERED)),
        in_progress_jobs=Count(
            "id", filter=Q(status__in=[JobCard.Status.IN_BAY, JobCard.Status.FINAL_QC])
        ),
        delivered_jobs=Count("id", filter=Q(status=JobCard.Status.DELIVERED)),
        pending_bills=Count("id", filter=~Q(payment_status=JobCard.PaymentStatus.PAID)),
    )

    scoped_enquiries = _scope_branch_q(Enquiry.objects.all(), branch)
    enq_counts = scoped_enquiries.aggregate(
        open_enquiries=Count("id", filter=Q(status__in=[Enquiry.Status.NEW, Enquiry.Status.CONTACTED])),
        date_enquiries=Count(
            "id", filter=Q(follow_up_date=target_date) | Q(created_at__date=target_date)
        ),
    )

    scoped_pickups = _scope_branch_q(PickupDropRequest.objects.all(), branch)
    pickup_counts = scoped_pickups.aggregate(
        pending_pickups=Count(
            "id",
            filter=Q(status__in=[PickupDropRequest.Status.SCHEDULED, PickupDropRequest.Status.IN_TRANSIT]),
        ),
        date_pickups=Count("id", filter=Q(scheduled_at__date=target_date)),
    )

    scoped_stock = _scope_branch_q(ConsumableItem.objects.all(), branch)
    low_stock_count = scoped_stock.filter(current_stock__lte=F("reorder_threshold")).count()

    stock_movements_qs = StockMovementLog.objects.filter(activity_date=target_date)
    if branch is not None:
        if branch.is_headquarters:
            stock_movements_qs = stock_movements_qs.filter(
                Q(item__branch=branch) | Q(item__branch__isnull=True)
            )
        else:
            stock_movements_qs = stock_movements_qs.filter(item__branch=branch)
    date_stock_movements = stock_movements_qs.count()

    cash_summary = get_cashbook_summary(branch=branch, target_date=target_date)
    att_qs = _scope_branch_q(AttendanceRecord.objects.filter(date=target_date), branch)
    date_attendance_present = att_qs.filter(
        status__in=[AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.HALF_DAY]
    ).count()

    active_warranties = WarrantyRecord.objects.filter(
        valid_until__gte=today, job_card__in=non_cancelled
    ).count()

    return {
        "selected_date": target_date.isoformat(),
        "today_jobs": job_counts["date_checkins"],
        "date_checkins": job_counts["date_checkins"],
        "date_deliveries": job_counts["date_deliveries"],
        "date_enquiries": enq_counts["date_enquiries"],
        "date_pickups": pickup_counts["date_pickups"],
        "date_stock_movements": date_stock_movements,
        "date_income": cash_summary["total_income"],
        "date_expense": cash_summary["total_expense"],
        "date_attendance_present": date_attendance_present,
        "active_jobs": job_counts["active_jobs"],
        "in_progress_jobs": job_counts["in_progress_jobs"],
        "delivered_jobs": job_counts["delivered_jobs"],
        "pending_bills": job_counts["pending_bills"],
        "open_enquiries": enq_counts["open_enquiries"],
        "pending_pickups": pickup_counts["pending_pickups"],
        "active_warranties": active_warranties,
        "low_stock_items": low_stock_count,
        "total_vehicles": Vehicle.objects.count(),
    }

