"""
Phase 3 domain services for T&J AutoHub:
- Attendance & leave reconciliation (daily clock-ins or exception-based leave logging)
- Job-card merit commission aggregation
- Capped damage deduction (default 20% monthly cap) with FIFO rollover across months
- Idempotent monthly payroll preview/generation & atomic payout with WhatsApp payslip
- Consumable stock deduction & restocking
"""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from typing import List

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .models import (
    AttendanceRecord,
    Branch,
    ConsumableItem,
    ConsumableUsage,
    DamageIncident,
    Employee,
    JobCard,
    JobCardActivityLog,
    JobCardService,
    PayrollRecord,
    SalaryAdvance,
    StockMovementLog,
    WhatsAppMessageLog,
)
from .push_services import actor_label, dispatch_push_notification, log_job_activity
from .services import _log_whatsapp, get_shop_settings


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


@transaction.atomic
def generate_monthly_payroll(
    *,
    year: int,
    month: int,
    working_days_in_month: int = 26,
    branch: Branch | None = None,
) -> List[PayrollRecord]:
    """
    Calculate (or refresh unpaid) PayrollRecords for all active employees for (year, month).
    Does NOT mutate DamageIncident.remaining_balance or SalaryAdvance.is_recovered until
    `mark_payroll_paid` is executed, so recalculating before payday stays idempotent.
    """
    if working_days_in_month <= 0:
        raise ValidationError("working_days_in_month must be positive.")

    month_start, month_end = _month_bounds(year, month)
    shop_cfg = get_shop_settings()
    cap_pct = shop_cfg.damage_deduction_cap_percent

    records: List[PayrollRecord] = []
    employees = Employee.objects.filter(is_active=True).order_by("name")
    if branch is not None:
        if branch.is_headquarters:
            employees = employees.filter(Q(branch=branch) | Q(branch__isnull=True))
        else:
            employees = employees.filter(branch=branch)

    for emp in employees:
        existing_paid = PayrollRecord.objects.filter(
            employee=emp, month=month_start, is_paid=True
        ).first()
        if existing_paid:
            records.append(existing_paid)
            continue

        logs = AttendanceRecord.objects.filter(
            employee=emp, date__gte=month_start, date__lte=month_end
        )
        present_cnt = logs.filter(status=AttendanceRecord.Status.PRESENT).count()
        half_cnt = logs.filter(status=AttendanceRecord.Status.HALF_DAY).count()
        paid_leave_cnt = logs.filter(status=AttendanceRecord.Status.PAID_LEAVE).count()
        unpaid_leave_cnt = logs.filter(status=AttendanceRecord.Status.UNPAID_LEAVE).count()

        allowed_paid = min(paid_leave_cnt, emp.paid_leave_quota)
        excess_unpaid = max(0, paid_leave_cnt - emp.paid_leave_quota)
        total_unpaid = unpaid_leave_cnt + excess_unpaid

        if present_cnt > 0:
            # Explicit daily attendance mode
            days_worked = Decimal(present_cnt) + (Decimal("0.5") * Decimal(half_cnt))
            paid_days = min(
                Decimal(working_days_in_month),
                days_worked + Decimal(allowed_paid),
            )
        else:
            # Exception-based leave mode (default full working days minus leaves/half-days)
            days_worked = max(
                Decimal("0.0"),
                Decimal(working_days_in_month)
                - (Decimal("0.5") * Decimal(half_cnt))
                - Decimal(paid_leave_cnt)
                - Decimal(unpaid_leave_cnt),
            )
            paid_days = max(
                Decimal("0.0"),
                Decimal(working_days_in_month)
                - (Decimal("0.5") * Decimal(half_cnt))
                - Decimal(total_unpaid),
            )

        daily_rate = emp.base_monthly_salary / Decimal(working_days_in_month)
        base_earned = (daily_rate * paid_days).quantize(Decimal("0.01"))

        # Merit commissions from completed/paid job cards assigned to this employee in this month
        comm_agg = JobCardService.objects.filter(
            job_card__assigned_employee=emp,
            job_card__checked_in_at__date__gte=month_start,
            job_card__checked_in_at__date__lte=month_end,
        ).filter(
            Q(job_card__status=JobCard.Status.DELIVERED)
            | Q(job_card__payment_status=JobCard.PaymentStatus.PAID)
        ).aggregate(total=Sum("commission_amount"))
        merit_commission = (comm_agg["total"] or Decimal("0.00")).quantize(Decimal("0.01"))

        gross_pay = base_earned + merit_commission

        # Salary advances issued up to month_end and not yet recovered
        adv_agg = SalaryAdvance.objects.filter(
            employee=emp,
            issued_date__lte=month_end,
            is_recovered=False,
        ).aggregate(total=Sum("amount"))
        pending_advances = (adv_agg["total"] or Decimal("0.00")).quantize(Decimal("0.01"))
        advance_deduction = min(gross_pay, pending_advances)

        available_after_advance = max(Decimal("0.00"), gross_pay - advance_deduction)

        # Capped damage deduction (default 20% of gross pay)
        pending_damage_agg = DamageIncident.objects.filter(
            employee=emp,
            approved_by_owner=True,
            is_waived=False,
            remaining_balance__gt=Decimal("0.00"),
            incident_date__lte=month_end,
        ).aggregate(total=Sum("remaining_balance"))
        pending_damage = (pending_damage_agg["total"] or Decimal("0.00")).quantize(
            Decimal("0.01")
        )

        monthly_cap = (gross_pay * cap_pct / Decimal("100.00")).quantize(Decimal("0.01"))
        damage_deduction = min(pending_damage, monthly_cap, available_after_advance)

        net_payout = max(
            Decimal("0.00"), gross_pay - advance_deduction - damage_deduction
        ).quantize(Decimal("0.01"))

        payroll, _ = PayrollRecord.objects.update_or_create(
            employee=emp,
            month=month_start,
            defaults={
                "branch": emp.branch or branch,
                "working_days_in_month": working_days_in_month,
                "days_worked": days_worked,
                "paid_leaves_taken": paid_leave_cnt,
                "unpaid_leaves_taken": total_unpaid,
                "base_earned": base_earned,
                "merit_commission": merit_commission,
                "advance_deduction": advance_deduction,
                "damage_deduction": damage_deduction,
                "net_payout": net_payout,
            },
        )
        records.append(payroll)

    return records


@transaction.atomic
def mark_payroll_paid(payroll_id: int) -> PayrollRecord:
    """
    Finalize payout:
    - Marks SalaryAdvances recovered (when covered by advance_deduction)
    - Applies damage_deduction FIFO across approved DamageIncidents (rolling remainder forward)
    - Marks PayrollRecord paid and logs itemized WhatsApp payslip
    """
    payroll = PayrollRecord.objects.select_for_update().select_related("employee").get(
        pk=payroll_id
    )
    if payroll.is_paid:
        raise ValidationError("This payroll record is already marked as paid.")

    emp = payroll.employee
    month_end = _month_bounds(payroll.month.year, payroll.month.month)[1]

    # Recover advances up to advance_deduction
    adv_remaining = payroll.advance_deduction
    if adv_remaining > Decimal("0.00"):
        advances = SalaryAdvance.objects.select_for_update().filter(
            employee=emp,
            issued_date__lte=month_end,
            is_recovered=False,
        ).order_by("issued_date", "id")
        for adv in advances:
            if adv_remaining <= Decimal("0.00"):
                break
            if adv.amount <= adv_remaining:
                adv_remaining -= adv.amount
                adv.is_recovered = True
                adv.save(update_fields=["is_recovered"])
            else:
                # Partial advance recovery: reduce remaining advance amount
                adv.amount = (adv.amount - adv_remaining).quantize(Decimal("0.01"))
                adv_remaining = Decimal("0.00")
                adv.save(update_fields=["amount"])

    # Apply capped damage deduction FIFO across approved incidents
    dmg_remaining = payroll.damage_deduction
    if dmg_remaining > Decimal("0.00"):
        incidents = DamageIncident.objects.select_for_update().filter(
            employee=emp,
            approved_by_owner=True,
            is_waived=False,
            remaining_balance__gt=Decimal("0.00"),
            incident_date__lte=month_end,
        ).order_by("incident_date", "id")
        for inc in incidents:
            if dmg_remaining <= Decimal("0.00"):
                break
            deduct_here = min(inc.remaining_balance, dmg_remaining)
            inc.remaining_balance = (inc.remaining_balance - deduct_here).quantize(
                Decimal("0.01")
            )
            dmg_remaining -= deduct_here
            inc.save(update_fields=["remaining_balance"])

    payroll.is_paid = True
    payroll.paid_at = timezone.now()
    payroll.save(update_fields=["is_paid", "paid_at"])

    _log_whatsapp(
        recipient_phone=emp.phone,
        recipient_name=emp.name,
        message_type=WhatsAppMessageLog.MessageType.PAYSLIP,
        payload_text=(
            f"T&J AutoHub Payslip ({payroll.month:%b %Y}) for {emp.name}: "
            f"Days Worked: {payroll.days_worked}, Base: Rs.{payroll.base_earned}, "
            f"Merit Commission: Rs.{payroll.merit_commission}, "
            f"Advance Ded: Rs.{payroll.advance_deduction}, "
            f"Damage Ded: Rs.{payroll.damage_deduction} -> Net Paid: Rs.{payroll.net_payout}."
        ),
    )
    return payroll


def _notify_if_low_stock(item: ConsumableItem, actor=None) -> None:
    if item.is_low_stock:
        dispatch_push_notification(
            title=f"Low Stock Alert: {item.name}",
            body=(
                f"Only {item.current_stock} {item.unit} left "
                f"(alert threshold {item.reorder_threshold} {item.unit}) — Updated by {actor_label(actor)}"
            ),
            event_type="LOW_STOCK",
            url="/",
            branch_id=item.branch_id,
            is_alert_or_billing=True,
        )


@transaction.atomic
def log_consumable_usage(
    *,
    consumable_id: int,
    job_card_id: int,
    quantity_used: Decimal,
    notes: str = "",
    activity_date=None,
    user=None,
) -> ConsumableUsage:
    if quantity_used <= Decimal("0.00"):
        raise ValidationError("quantity_used must be greater than zero.")
    event_date = activity_date or timezone.localdate()

    item = ConsumableItem.objects.select_for_update().get(pk=consumable_id)
    if item.item_type == ConsumableItem.ItemType.UTENSIL_TOOL:
        raise ValidationError(
            "Tools & Utensils cannot be deducted as job consumables. Use Damaged / Worn Out with a reason instead."
        )

    job_card = JobCard.objects.get(pk=job_card_id)

    if item.current_stock < quantity_used:
        raise ValidationError(
            f"Insufficient stock for {item.name}: available {item.current_stock} {item.unit}, "
            f"requested {quantity_used} {item.unit}."
        )

    item.current_stock = (item.current_stock - quantity_used).quantize(Decimal("0.01"))
    item.save(update_fields=["current_stock", "updated_at"])

    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    usage = ConsumableUsage.objects.create(
        consumable=item,
        job_card=job_card,
        quantity_used=quantity_used,
        activity_date=event_date,
        notes=notes[:255],
        performed_by=actor,
    )
    StockMovementLog.objects.create(
        item=item,
        change_type=StockMovementLog.ChangeType.USED,
        quantity_change=-quantity_used.quantize(Decimal("0.01")),
        balance_after=item.current_stock,
        job_card=job_card,
        activity_date=event_date,
        reason=notes.strip() or f"Used on {job_card.job_number} ({job_card.vehicle.registration_number})",
        performed_by=actor,
    )
    log_job_activity(
        job_card=job_card,
        action=JobCardActivityLog.Action.STOCK_USED,
        summary=f"Used {quantity_used} {item.unit} of {item.name}",
        user=actor,
    )
    _notify_if_low_stock(item, actor=actor)
    return usage


@transaction.atomic
def open_new_chemical_can(
    *,
    consumable_id: int,
    job_card_id: int | None = None,
    reason: str = "Opened new can / bottle",
    activity_date=None,
    user=None,
) -> StockMovementLog:
    item = ConsumableItem.objects.select_for_update().get(pk=consumable_id)
    if item.item_type != ConsumableItem.ItemType.CHEMICAL_BULK:
        raise ValidationError("'Opened New Can' is only for Bulk Chemical / Liquid items.")

    deduct_qty = item.can_size if item.can_size > Decimal("0.00") else Decimal("1.00")
    if item.current_stock < deduct_qty:
        raise ValidationError(
            f"Not enough stock in {item.name} to open a {deduct_qty} {item.unit} can "
            f"(available: {item.current_stock} {item.unit})."
        )

    item.current_stock = (item.current_stock - deduct_qty).quantize(Decimal("0.01"))
    item.save(update_fields=["current_stock", "updated_at"])

    job_card = JobCard.objects.filter(pk=job_card_id).first() if job_card_id else None
    event_date = activity_date or timezone.localdate()
    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    if job_card:
        ConsumableUsage.objects.create(
            consumable=item,
            job_card=job_card,
            quantity_used=deduct_qty,
            activity_date=event_date,
            notes=reason[:255],
            performed_by=actor,
        )
        log_job_activity(
            job_card=job_card,
            action=JobCardActivityLog.Action.STOCK_USED,
            summary=f"Opened new can: {deduct_qty} {item.unit} of {item.name}",
            user=actor,
        )

    log = StockMovementLog.objects.create(
        item=item,
        change_type=StockMovementLog.ChangeType.USED,
        quantity_change=-deduct_qty.quantize(Decimal("0.01")),
        balance_after=item.current_stock,
        job_card=job_card,
        activity_date=event_date,
        reason=reason.strip() or "Opened new can",
        performed_by=actor,
    )
    _notify_if_low_stock(item, actor=actor)
    return log


@transaction.atomic
def report_damaged_utensil(
    *,
    consumable_id: int,
    quantity_damaged: Decimal,
    reason: str,
    activity_date=None,
    user=None,
) -> StockMovementLog:
    if quantity_damaged <= Decimal("0.00"):
        raise ValidationError("Damaged quantity must be greater than zero.")
    if not reason or not reason.strip():
        raise ValidationError("A short reason is mandatory when marking tools damaged or worn out.")

    item = ConsumableItem.objects.select_for_update().get(pk=consumable_id)
    if item.current_stock < quantity_damaged:
        raise ValidationError(
            f"Cannot deduct {quantity_damaged} {item.unit}; only {item.current_stock} {item.unit} in active count."
        )

    item.current_stock = (item.current_stock - quantity_damaged).quantize(Decimal("0.01"))
    item.save(update_fields=["current_stock", "updated_at"])

    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    log = StockMovementLog.objects.create(
        item=item,
        change_type=StockMovementLog.ChangeType.DAMAGED,
        quantity_change=-quantity_damaged.quantize(Decimal("0.01")),
        balance_after=item.current_stock,
        activity_date=activity_date or timezone.localdate(),
        reason=reason.strip(),
        performed_by=actor,
    )
    _notify_if_low_stock(item, actor=actor)
    return log


@transaction.atomic
def restock_consumable(
    *,
    consumable_id: int,
    quantity_added: Decimal,
    reason: str = "Restocked by Super Admin",
    activity_date=None,
    user=None,
) -> ConsumableItem:
    if quantity_added <= Decimal("0.00"):
        raise ValidationError("quantity_added must be greater than zero.")
    item = ConsumableItem.objects.select_for_update().get(pk=consumable_id)
    item.current_stock = (item.current_stock + quantity_added).quantize(Decimal("0.01"))
    item.save(update_fields=["current_stock", "updated_at"])

    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    StockMovementLog.objects.create(
        item=item,
        change_type=StockMovementLog.ChangeType.IN,
        quantity_change=quantity_added.quantize(Decimal("0.01")),
        balance_after=item.current_stock,
        activity_date=activity_date or timezone.localdate(),
        reason=reason.strip() or "Restocked",
        performed_by=actor,
    )
    return item


@transaction.atomic
def adjust_consumable_stock(
    *,
    consumable_id: int,
    new_quantity: Decimal,
    reason: str,
    activity_date=None,
    user=None,
) -> ConsumableItem:
    if new_quantity < Decimal("0.00"):
        raise ValidationError("Stock count cannot be negative.")
    if not reason or not reason.strip():
        raise ValidationError("Reason is required for manual stock adjustment.")
    item = ConsumableItem.objects.select_for_update().get(pk=consumable_id)
    delta = (new_quantity - item.current_stock).quantize(Decimal("0.01"))
    item.current_stock = new_quantity.quantize(Decimal("0.01"))
    item.save(update_fields=["current_stock", "updated_at"])

    actor = user if (user and getattr(user, "is_authenticated", False)) else None
    StockMovementLog.objects.create(
        item=item,
        change_type=StockMovementLog.ChangeType.ADJUSTED,
        quantity_change=delta,
        balance_after=item.current_stock,
        activity_date=activity_date or timezone.localdate(),
        reason=reason.strip(),
        performed_by=actor,
    )
    _notify_if_low_stock(item, actor=actor)
    return item

