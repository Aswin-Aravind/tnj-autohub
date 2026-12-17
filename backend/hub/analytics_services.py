"""
Owner Executive Analytics service for T&J AutoHub:
- Express Wash vs. Staged Detailing revenue split
- Tender breakdown (Cash / UPI / Card / Advance)
- Loyalty free-wash liability (vehicles at 4+ and 5 stamps)
- Bay utilization & average turnaround time
- 30+ day churn vehicle list
- Technician productivity & consumable cost percentage
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from .models import (
    Bay,
    ConsumableItem,
    ConsumableUsage,
    Employee,
    JobCard,
    JobCardService,
    ServiceItem,
    Vehicle,
)
from .services import get_shop_settings


def get_executive_analytics(branch=None) -> dict:
    now = timezone.now()
    shop_cfg = get_shop_settings()
    target = shop_cfg.loyalty_target_stamps

    active_jobs = JobCard.objects.exclude(status=JobCard.Status.CANCELLED)
    if branch is not None:
        if branch.is_headquarters:
            active_jobs = active_jobs.filter(Q(branch=branch) | Q(branch__isnull=True))
        else:
            active_jobs = active_jobs.filter(branch=branch)
    completed_or_paid = active_jobs.filter(
        Q(status=JobCard.Status.DELIVERED) | Q(payment_status=JobCard.PaymentStatus.PAID)
    )

    # Gross & net revenue split across categories
    category_totals = {
        ServiceItem.Category.EXPRESS_WASH: Decimal("0.00"),
        ServiceItem.Category.STAGED_DETAILING: Decimal("0.00"),
        ServiceItem.Category.ADDON: Decimal("0.00"),
    }
    line_qs = JobCardService.objects.filter(job_card__in=completed_or_paid).select_related(
        "service"
    )
    for line in line_qs:
        net = max(Decimal("0.00"), line.unit_price - line.discount_amount)
        cat = line.service.category
        category_totals[cat] = category_totals.get(cat, Decimal("0.00")) + net

    gross_revenue = sum(category_totals.values(), Decimal("0.00"))

    # Tender breakdown
    tender_agg = completed_or_paid.aggregate(
        cash=Sum("cash_paid"),
        upi=Sum("upi_paid"),
        card=Sum("card_paid"),
        advance=Sum("advance_paid"),
    )

    # Average turnaround minutes for completed jobs
    turnaround_jobs = active_jobs.filter(completed_at__isnull=False)
    durations = [
        (j.completed_at - j.checked_in_at).total_seconds() / 60.0
        for j in turnaround_jobs
        if j.completed_at >= j.checked_in_at
    ]
    avg_turnaround_mins = round(sum(durations) / len(durations), 1) if durations else 0.0

    # Bay utilization snapshot
    bay_qs = Bay.objects.filter(is_active=True)
    if branch is not None:
        if branch.is_headquarters:
            bay_qs = bay_qs.filter(Q(branch=branch) | Q(branch__isnull=True))
        else:
            bay_qs = bay_qs.filter(branch=branch)
    total_bays = bay_qs.count()
    busy_bays = bay_qs.filter(busy_until__gt=now).count()
    utilization_pct = round((busy_bays / total_bays) * 100.0, 1) if total_bays else 0.0

    # Loyalty redemption liability
    vehicles_near_free = Vehicle.objects.filter(
        wash_stamps=max(1, target - 1)
    ).count()
    vehicles_ready_free = Vehicle.objects.filter(wash_stamps__gte=target).count()
    free_washes_redeemed = active_jobs.filter(is_free_loyalty_wash=True).count()

    # Consumables cost percentage
    consumable_cost = Decimal("0.00")
    usage_qs = ConsumableUsage.objects.filter(job_card__in=active_jobs).select_related("consumable")
    for usage in usage_qs:
        consumable_cost += usage.quantity_used * usage.consumable.cost_per_unit
    consumable_cost = consumable_cost.quantize(Decimal("0.01"))
    consumable_cost_pct = (
        round(float((consumable_cost / gross_revenue) * Decimal("100.0")), 2)
        if gross_revenue > 0
        else 0.0
    )
    stock_qs = ConsumableItem.objects.all()
    if branch is not None:
        if branch.is_headquarters:
            stock_qs = stock_qs.filter(Q(branch=branch) | Q(branch__isnull=True))
        else:
            stock_qs = stock_qs.filter(branch=branch)
    low_stock_count = stock_qs.filter(
        current_stock__lte=F("reorder_threshold")
    ).count()

    # 30-day churn risk vehicles
    cutoff_30d = now - timedelta(days=30)
    churn_vehicles = list(
        Vehicle.objects.filter(
            Q(last_visit_at__lt=cutoff_30d)
            | (Q(last_visit_at__isnull=True) & Q(created_at__lt=cutoff_30d))
        )
        .order_by("last_visit_at")[:15]
        .values(
            "id",
            "registration_number",
            "owner_name",
            "whatsapp_number",
            "wash_stamps",
            "last_visit_at",
            "whatsapp_opted_out",
        )
    )

    # Technician productivity
    tech_stats = []
    for emp in Employee.objects.filter(is_active=True).order_by("name"):
        emp_jobs = completed_or_paid.filter(assigned_employee=emp)
        comm = (
            JobCardService.objects.filter(job_card__in=emp_jobs).aggregate(
                total=Sum("commission_amount")
            )["total"]
            or Decimal("0.00")
        )
        tech_stats.append(
            {
                "employee_id": emp.id,
                "name": emp.name,
                "role": emp.role,
                "jobs_completed": emp_jobs.count(),
                "commission_earned": comm.quantize(Decimal("0.01")),
            }
        )

    return {
        "revenue": {
            "total_revenue": gross_revenue.quantize(Decimal("0.01")),
            "express_wash_revenue": category_totals[
                ServiceItem.Category.EXPRESS_WASH
            ].quantize(Decimal("0.01")),
            "staged_detailing_revenue": category_totals[
                ServiceItem.Category.STAGED_DETAILING
            ].quantize(Decimal("0.01")),
            "addon_revenue": category_totals[ServiceItem.Category.ADDON].quantize(
                Decimal("0.01")
            ),
            "cash_total": (tender_agg["cash"] or Decimal("0.00")).quantize(Decimal("0.01")),
            "upi_total": (tender_agg["upi"] or Decimal("0.00")).quantize(Decimal("0.01")),
            "card_total": (tender_agg["card"] or Decimal("0.00")).quantize(Decimal("0.01")),
            "advance_total": (tender_agg["advance"] or Decimal("0.00")).quantize(
                Decimal("0.01")
            ),
        },
        "operations": {
            "total_jobs": active_jobs.count(),
            "active_jobs_in_shop": active_jobs.exclude(
                status=JobCard.Status.DELIVERED
            ).count(),
            "delivered_jobs": active_jobs.filter(status=JobCard.Status.DELIVERED).count(),
            "total_bays": total_bays,
            "busy_bays": busy_bays,
            "bay_utilization_percent": utilization_pct,
            "avg_turnaround_minutes": avg_turnaround_mins,
        },
        "loyalty": {
            "target_stamps": target,
            "vehicles_at_4_stamps": vehicles_near_free,
            "vehicles_ready_for_free_wash": vehicles_ready_free,
            "free_washes_redeemed": free_washes_redeemed,
        },
        "consumables": {
            "total_consumable_cost": consumable_cost,
            "consumable_cost_percent": consumable_cost_pct,
            "low_stock_items": low_stock_count,
        },
        "churn_vehicles": churn_vehicles,
        "technician_productivity": tech_stats,
    }

