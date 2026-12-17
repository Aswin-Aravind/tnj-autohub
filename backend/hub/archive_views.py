"""
Dated, Category-Sorted Records Vault & Super Admin Soft-Delete Retrieval API.
- Employee / Franchise Owner: CANNOT view soft-deleted records or restore anything (403 Forbidden).
- Super Admin (3 partners): Can filter dated records by category and restore any soft-deleted item/media.
"""

from __future__ import annotations

from datetime import datetime

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    CashbookTransaction,
    ConsumableItem,
    Enquiry,
    Estimate,
    IntakePhoto,
    JobCard,
    PayrollRecord,
    PickupDropRequest,
    StockMovementLog,
    SuperAdminAttendance,
    UserRoleProfile,
)
from .permissions import IsOwnerRole, IsSuperAdmin, get_hierarchy_role, scope_queryset_by_branch
from .push_services import actor_label


def _parse_date_range(request):
    date_from = request.query_params.get("date_from")
    date_to = request.query_params.get("date_to")
    df = None
    dt = None
    if date_from:
        try:
            df = datetime.strptime(date_from, "%Y-%m-%d").date()
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.strptime(date_to, "%Y-%m-%d").date()
        except ValueError:
            pass
    return df, dt


def _photo_url(field) -> str | None:
    if not field:
        return None
    try:
        return field.url
    except Exception:
        return None


class RecordsArchiveView(APIView):
    """
    Fetch clean, dated, categorized shop records (Vehicle Photos, Customer Bills, Payroll Bills,
    Cashbook, Stock Movements, Super Admin Selfies) + Super Admin-only Deleted Vault retrieval.
    """

    permission_classes = [IsOwnerRole]

    def get(self, request):
        h_role = get_hierarchy_role(request.user)
        is_super = h_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN
        only_deleted = request.query_params.get("only_deleted", "false").lower() == "true"
        include_deleted = request.query_params.get("include_deleted", "false").lower() == "true"

        if (only_deleted or include_deleted) and not is_super:
            return Response(
                {"detail": "Only Super Admins can view or retrieve soft-deleted records."},
                status=status.HTTP_403_FORBIDDEN,
            )

        category = request.query_params.get("category", "ALL").upper()
        search = (request.query_params.get("search") or "").strip().lower()
        branch_param = request.query_params.get("branch_id")
        df, dt = _parse_date_range(request)

        def manager_for(model_cls):
            return model_cls.all_objects if (is_super and (only_deleted or include_deleted)) else model_cls.objects

        records: list[dict] = []

        # 1. Vehicle Photos
        if category in {"ALL", "VEHICLE_PHOTOS"}:
            qs = manager_for(IntakePhoto).select_related("job_card", "job_card__vehicle", "job_card__branch", "deleted_by")
            if only_deleted:
                qs = qs.filter(is_deleted=True)
            if not is_super:
                qs = qs.filter(job_card__in=scope_queryset_by_branch(JobCard.objects.all(), request.user))
            elif branch_param and branch_param not in {"ALL", ""}:
                qs = qs.filter(job_card__branch_id=int(branch_param))
            if df:
                qs = qs.filter(captured_at__date__gte=df)
            if dt:
                qs = qs.filter(captured_at__date__lte=dt)
            for p in qs.order_by("-captured_at")[:60]:
                plate = p.job_card.vehicle.registration_number
                if search and search not in plate.lower() and search not in p.panel_label.lower():
                    continue
                records.append({
                    "id": p.id,
                    "category": "VEHICLE_PHOTOS",
                    "category_label": "Vehicle Photo",
                    "date": p.captured_at.isoformat(),
                    "title": f"{plate} — {p.photo_stage} ({p.panel_label})",
                    "subtitle": f"{p.job_card.job_number} • {p.notes or 'No notes'}",
                    "file_url": _photo_url(p.image),
                    "branch_name": p.job_card.branch.name if p.job_card.branch else "HQ",
                    "is_deleted": p.is_deleted,
                    "deleted_at": p.deleted_at.isoformat() if p.deleted_at else None,
                    "deleted_by": actor_label(p.deleted_by) if p.deleted_by else None,
                })

        # 2. Customer Bills (Job Cards)
        if category in {"ALL", "CUSTOMER_BILLS"}:
            qs = manager_for(JobCard).select_related("vehicle", "branch", "deleted_by")
            qs = scope_queryset_by_branch(qs, request.user, branch_param)
            if only_deleted:
                qs = qs.filter(is_deleted=True)
            if df:
                qs = qs.filter(checked_in_at__date__gte=df)
            if dt:
                qs = qs.filter(checked_in_at__date__lte=dt)
            for j in qs.order_by("-checked_in_at")[:60]:
                plate = j.vehicle.registration_number
                if search and search not in plate.lower() and search not in j.job_number.lower() and search not in j.vehicle.owner_name.lower():
                    continue
                records.append({
                    "id": j.id,
                    "category": "CUSTOMER_BILLS",
                    "category_label": "Customer Bill",
                    "date": j.checked_in_at.isoformat(),
                    "title": f"{j.job_number} • {plate} ({j.vehicle.owner_name})",
                    "subtitle": f"Total Rs.{j.total_amount} • {j.get_payment_status_display()} • {j.get_status_display()}",
                    "file_url": None,
                    "branch_name": j.branch.name if j.branch else "HQ",
                    "is_deleted": j.is_deleted,
                    "deleted_at": j.deleted_at.isoformat() if j.deleted_at else None,
                    "deleted_by": actor_label(j.deleted_by) if j.deleted_by else None,
                })

        # 3. Payroll Bills
        if category in {"ALL", "PAYROLL_BILLS"}:
            qs = manager_for(PayrollRecord).select_related("employee", "branch", "deleted_by")
            qs = scope_queryset_by_branch(qs, request.user, branch_param)
            if only_deleted:
                qs = qs.filter(is_deleted=True)
            if df:
                qs = qs.filter(month__gte=df.replace(day=1))
            if dt:
                qs = qs.filter(month__lte=dt)
            for pr in qs.order_by("-month", "-generated_at")[:60]:
                if search and search not in pr.employee.name.lower():
                    continue
                records.append({
                    "id": pr.id,
                    "category": "PAYROLL_BILLS",
                    "category_label": "Payroll Bill",
                    "date": (pr.paid_at or pr.generated_at).isoformat(),
                    "title": f"{pr.employee.name} — {pr.month:%b %Y}",
                    "subtitle": f"Net Rs.{pr.net_payout} • {'Paid' if pr.is_paid else 'Pending'}",
                    "file_url": None,
                    "branch_name": pr.branch.name if pr.branch else "HQ",
                    "is_deleted": pr.is_deleted,
                    "deleted_at": pr.deleted_at.isoformat() if pr.deleted_at else None,
                    "deleted_by": actor_label(pr.deleted_by) if pr.deleted_by else None,
                })

        # 4. Cashbook Entries
        if category in {"ALL", "CASHBOOK"}:
            qs = manager_for(CashbookTransaction).select_related("branch", "deleted_by")
            qs = scope_queryset_by_branch(qs, request.user, branch_param)
            if only_deleted:
                qs = qs.filter(is_deleted=True)
            if df:
                qs = qs.filter(tx_date__gte=df)
            if dt:
                qs = qs.filter(tx_date__lte=dt)
            for tx in qs.order_by("-tx_date", "-created_at")[:60]:
                if search and search not in tx.description.lower():
                    continue
                records.append({
                    "id": tx.id,
                    "category": "CASHBOOK",
                    "category_label": "Cashbook Entry",
                    "date": tx.created_at.isoformat(),
                    "title": f"[{tx.tx_type}] Rs.{tx.amount} ({tx.get_payment_method_display()})",
                    "subtitle": f"{tx.tx_date} • {tx.description}",
                    "file_url": None,
                    "branch_name": tx.branch.name if tx.branch else "HQ",
                    "is_deleted": tx.is_deleted,
                    "deleted_at": tx.deleted_at.isoformat() if tx.deleted_at else None,
                    "deleted_by": actor_label(tx.deleted_by) if tx.deleted_by else None,
                })

        # 5. Stock Items & Movements
        if category in {"ALL", "STOCK_ITEMS", "STOCK_MOVEMENTS"}:
            if not only_deleted and category in {"ALL", "STOCK_MOVEMENTS"}:
                m_qs = StockMovementLog.objects.select_related("item", "job_card", "performed_by")
                if not is_super:
                    m_qs = m_qs.filter(item__in=scope_queryset_by_branch(ConsumableItem.objects.all(), request.user))
                elif branch_param and branch_param not in {"ALL", ""}:
                    m_qs = m_qs.filter(item__branch_id=int(branch_param))
                if df:
                    m_qs = m_qs.filter(created_at__date__gte=df)
                if dt:
                    m_qs = m_qs.filter(created_at__date__lte=dt)
                for m in m_qs.order_by("-created_at")[:60]:
                    if search and search not in m.item.name.lower() and search not in m.reason.lower():
                        continue
                    records.append({
                        "id": m.id,
                        "category": "STOCK_MOVEMENTS",
                        "category_label": "Stock Movement",
                        "date": m.created_at.isoformat(),
                        "title": f"{m.item.name} ({m.change_type}: {m.quantity_change} {m.item.unit})",
                        "subtitle": f"By {actor_label(m.performed_by)} • {m.reason or 'Logged'}",
                        "file_url": None,
                        "branch_name": m.item.branch.name if m.item.branch else "HQ",
                        "is_deleted": False,
                        "deleted_at": None,
                        "deleted_by": None,
                    })
            if is_super and (only_deleted or include_deleted or category == "STOCK_ITEMS"):
                s_qs = ConsumableItem.all_objects.select_related("branch", "deleted_by")
                if only_deleted:
                    s_qs = s_qs.filter(is_deleted=True)
                for it in s_qs[:60]:
                    if search and search not in it.name.lower() and search not in it.sku.lower():
                        continue
                    records.append({
                        "id": it.id,
                        "category": "STOCK_ITEMS",
                        "category_label": "Stock Item",
                        "date": it.updated_at.isoformat(),
                        "title": f"{it.name} ({it.sku})",
                        "subtitle": f"{it.current_stock} {it.unit} • {it.get_item_type_display()}",
                        "file_url": None,
                        "branch_name": it.branch.name if it.branch else "HQ",
                        "is_deleted": it.is_deleted,
                        "deleted_at": it.deleted_at.isoformat() if it.deleted_at else None,
                        "deleted_by": actor_label(it.deleted_by) if it.deleted_by else None,
                    })

        # 6. Super Admin Attendance Selfies (Super Admin only)
        if is_super and category in {"ALL", "ATTENDANCE_SELFIES"}:
            a_qs = manager_for(SuperAdminAttendance).select_related("user", "branch", "deleted_by")
            if only_deleted:
                a_qs = a_qs.filter(is_deleted=True)
            if branch_param and branch_param not in {"ALL", ""}:
                a_qs = a_qs.filter(branch_id=int(branch_param))
            if df:
                a_qs = a_qs.filter(server_ist_timestamp__date__gte=df)
            if dt:
                a_qs = a_qs.filter(server_ist_timestamp__date__lte=dt)
            for sa in a_qs.order_by("-server_ist_timestamp")[:60]:
                u_name = actor_label(sa.user)
                if search and search not in u_name.lower() and search not in sa.gps_status.lower():
                    continue
                records.append({
                    "id": sa.id,
                    "category": "ATTENDANCE_SELFIES",
                    "category_label": "Partner Selfie",
                    "date": sa.server_ist_timestamp.isoformat(),
                    "title": f"{u_name} — {sa.get_gps_status_display()}",
                    "subtitle": f"{sa.distance_meters:.0f}m from shop" if sa.distance_meters is not None else "GPS unavailable",
                    "file_url": _photo_url(sa.selfie),
                    "branch_name": sa.branch.name if sa.branch else "HQ",
                    "is_deleted": sa.is_deleted,
                    "deleted_at": sa.deleted_at.isoformat() if sa.deleted_at else None,
                    "deleted_by": actor_label(sa.deleted_by) if sa.deleted_by else None,
                })

        # 7. Quotes, Leads & Pickups when soft-deleted (Super Admin only)
        if is_super and only_deleted and category in {"ALL", "QUOTES", "LEADS", "PICKUPS"}:
            for cat_key, cls, label, date_attr, title_fn in [
                ("QUOTES", Estimate, "Price Quote", "created_at", lambda e: f"{e.estimate_number} ({e.owner_name})"),
                ("LEADS", Enquiry, "Customer Lead", "created_at", lambda e: f"{e.customer_name} ({e.interested_service})"),
                ("PICKUPS", PickupDropRequest, "Pickup / Drop", "scheduled_at", lambda p: f"{p.registration_number} ({p.request_type})"),
            ]:
                if category not in {"ALL", cat_key}:
                    continue
                for row in cls.all_objects.filter(is_deleted=True)[:40]:
                    records.append({
                        "id": row.id,
                        "category": cat_key,
                        "category_label": label,
                        "date": getattr(row, date_attr).isoformat(),
                        "title": title_fn(row),
                        "subtitle": "Soft-deleted record",
                        "file_url": None,
                        "branch_name": row.branch.name if row.branch else "HQ",
                        "is_deleted": True,
                        "deleted_at": row.deleted_at.isoformat() if row.deleted_at else None,
                        "deleted_by": actor_label(row.deleted_by) if row.deleted_by else None,
                    })

        records.sort(key=lambda r: r["date"], reverse=True)
        return Response({"count": len(records), "results": records[:120]})


class RestoreRecordView(APIView):
    """Super Admin-only endpoint to restore any soft-deleted photo, bill, or record."""

    permission_classes = [IsSuperAdmin]

    MODEL_MAP = {
        "VEHICLE_PHOTOS": IntakePhoto,
        "CUSTOMER_BILLS": JobCard,
        "PAYROLL_BILLS": PayrollRecord,
        "CASHBOOK": CashbookTransaction,
        "STOCK_ITEMS": ConsumableItem,
        "ATTENDANCE_SELFIES": SuperAdminAttendance,
        "QUOTES": Estimate,
        "LEADS": Enquiry,
        "PICKUPS": PickupDropRequest,
    }

    def post(self, request):
        category = (request.data.get("category") or "").upper()
        record_id = request.data.get("id")
        model_cls = self.MODEL_MAP.get(category)
        if not model_cls or not record_id:
            return Response(
                {"detail": "Valid category and record id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj = model_cls.all_objects.filter(pk=record_id, is_deleted=True).first()
        if not obj:
            return Response(
                {"detail": "Soft-deleted record not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        obj.restore()
        return Response(
            {"detail": f"Restored {category} #{record_id} cleanly.", "category": category, "id": obj.id}
        )
