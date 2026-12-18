from datetime import datetime as _dt

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone


def _parse_date_param(raw: str | None):
    if not raw:
        return None
    try:
        return _dt.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics_services import get_executive_analytics
from .attendance_services import (
    IST,
    mark_employee_attendance,
    submit_super_admin_selfie,
)
from .permissions import (
    IsOwnerOrReadOnly,
    IsOwnerRole,
    IsSuperAdmin,
    IsSuperAdminOrReadOnly,
    get_hierarchy_role,
    get_user_branch,
    scope_queryset_by_branch,
)
from .push_services import (
    actor_label,
    dispatch_push_notification,
    get_vapid_public_key,
    log_job_activity,
    send_test_push_to_user,
)
from .broadcast_services import (
    dispatch_offer_campaign,
    handle_whatsapp_opt_out,
    preview_campaign_audience,
    process_queued_campaign_messages,
)
from .dsa_engine import PlateAutocompleteTrie, plate_trie
from .models import (
    AttendanceRecord,
    Bay,
    Branch,
    CashbookTransaction,
    ConsumableItem,
    ConsumableUsage,
    DamageIncident,
    Employee,
    Enquiry,
    Estimate,
    IntakePhoto,
    JobCard,
    JobCardActivityLog,
    OfferCampaign,
    PayrollRecord,
    PickupDropRequest,
    PushSubscription,
    SalaryAdvance,
    ServiceItem,
    StockMovementLog,
    SuperAdminAttendance,
    UserRoleProfile,
    Vehicle,
    WarrantyRecord,
    WhatsAppMessageLog,
)
from .payroll_services import (
    adjust_consumable_stock,
    generate_monthly_payroll,
    log_consumable_usage,
    mark_payroll_paid,
    open_new_chemical_can,
    report_damaged_utensil,
    restock_consumable,
)
from .phase5_services import (
    convert_estimate_to_job,
    create_estimate,
    get_cashbook_summary,
    get_home_dashboard_summary,
)
from .serializers import (
    AdjustStockRequestSerializer,
    AttendanceRecordSerializer,
    BayRecommendRequestSerializer,
    BaySerializer,
    BranchSerializer,
    CashbookTransactionSerializer,
    ConsumableItemSerializer,
    ConsumableUsageSerializer,
    DamageIncidentSerializer,
    DetailingStageRequestSerializer,
    EmployeeSerializer,
    EnquirySerializer,
    EstimateConvertRequestSerializer,
    EstimateCreateRequestSerializer,
    EstimateSerializer,
    IntakePhotoSerializer,
    JobCardSerializer,
    JobCheckInRequestSerializer,
    JobTransitionRequestSerializer,
    LogConsumableUsageRequestSerializer,
    OfferCampaignSerializer,
    OpenCanRequestSerializer,
    PayrollGenerateRequestSerializer,
    PayrollRecordSerializer,
    PickupDropRequestSerializer,
    PushSubscriptionSerializer,
    ReportDamagedUtensilSerializer,
    RestockRequestSerializer,
    SalaryAdvanceSerializer,
    ServiceItemSerializer,
    SettlePaymentRequestSerializer,
    ShopSettingsSerializer,
    StockMovementLogSerializer,
    SuperAdminAttendanceSerializer,
    VehicleSerializer,
    WarrantyTrackerSerializer,
    WhatsAppMessageLogSerializer,
    WhatsAppOptOutRequestSerializer,
)
from .services import (
    advance_detailing_stage,
    create_job_card_checkin,
    ensure_trie_loaded,
    get_shop_settings,
    recommend_bay_for_services,
    settle_job_payment,
    transition_job_status,
    upsert_vehicle_in_trie,
)
from .vehicle_catalog import classify_vehicle, get_catalog_payload


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Lightweight health check endpoint for T&J AutoHub API."""
    return Response({"status": "ok", "service": "tnj-autohub-api"})


class ShopSettingsView(APIView):
    """Read or update shop-wide loyalty and damage deduction cap settings."""

    permission_classes = [IsOwnerOrReadOnly]

    @extend_schema(responses=ShopSettingsSerializer)
    def get(self, request):
        return Response(ShopSettingsSerializer(get_shop_settings()).data)

    @extend_schema(request=ShopSettingsSerializer, responses=ShopSettingsSerializer)
    def put(self, request):
        cfg = get_shop_settings()
        serializer = ShopSettingsSerializer(cfg, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class VehicleViewSet(viewsets.ModelViewSet):
    """Vehicle ledger with in-memory Trie plate autocomplete and plate-first lookup."""

    queryset = Vehicle.objects.prefetch_related("warranties__service").all()
    serializer_class = VehicleSerializer

    def perform_create(self, serializer):
        vehicle = serializer.save()
        upsert_vehicle_in_trie(vehicle)

    def perform_update(self, serializer):
        vehicle = serializer.save()
        upsert_vehicle_in_trie(vehicle)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="q",
                type=str,
                location=OpenApiParameter.QUERY,
                required=True,
                description="Plate prefix (e.g. KL07)",
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @action(detail=False, methods=["get"], url_path="autocomplete")
    def autocomplete(self, request):
        query = request.query_params.get("q", "")
        ensure_trie_loaded()
        target = get_shop_settings().loyalty_target_stamps
        matches = plate_trie.search_prefix(query, limit=10)
        for m in matches:
            m["free_wash_eligible"] = m.get("wash_stamps", 0) >= target
        return Response({"query": query, "results": matches})

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="plate",
                type=str,
                location=OpenApiParameter.QUERY,
                required=True,
                description="Full registration number (e.g. KL07AB1234)",
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @action(detail=False, methods=["get"], url_path="by-plate")
    def by_plate(self, request):
        raw_plate = request.query_params.get("plate", "")
        normalized = PlateAutocompleteTrie.normalize_plate(raw_plate)
        if not normalized:
            return Response(
                {"detail": "Query parameter 'plate' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        vehicle = get_object_or_404(
            Vehicle.objects.prefetch_related("warranties__service"),
            registration_number=normalized,
        )
        recent_jobs = JobCard.objects.filter(vehicle=vehicle).prefetch_related(
            "line_items__service"
        )[:10]
        return Response(
            {
                "vehicle": VehicleSerializer(vehicle).data,
                "recent_jobs": JobCardSerializer(recent_jobs, many=True).data,
            }
        )

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=["get"], url_path="catalog")
    def catalog(self, request):
        vehicle_type = request.query_params.get("type", "ALL")
        query = request.query_params.get("q", "")
        brand = request.query_params.get("brand", "")
        fetch_live = request.query_params.get("fetch_live", "0") == "1"
        return Response(
            get_catalog_payload(
                vehicle_type=vehicle_type,
                query=query,
                brand=brand,
                fetch_live=fetch_live,
            )
        )

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=["get"], url_path="classify")
    def classify(self, request):
        brand = request.query_params.get("brand", "")
        model = request.query_params.get("model", "")
        make_model = request.query_params.get("make_model", "")
        fetch_live = request.query_params.get("fetch_live", "1") != "0"
        return Response(
            classify_vehicle(
                brand=brand,
                model=model,
                make_model=make_model,
                fetch_live=fetch_live,
            )
        )


class ServiceItemViewSet(viewsets.ReadOnlyModelViewSet):
    """T&J AutoHub service catalog with vehicle-class tiered pricing."""

    queryset = ServiceItem.objects.filter(is_active=True).prefetch_related("prices")
    serializer_class = ServiceItemSerializer
    pagination_class = None


class BranchViewSet(viewsets.ModelViewSet):
    """Studio & Franchise branches: Super Admins manage all; branch users see their own branch."""

    queryset = Branch.objects.all()
    serializer_class = BranchSerializer
    permission_classes = [IsSuperAdminOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        qs = Branch.objects.filter(is_active=True)
        if get_hierarchy_role(self.request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            return Branch.objects.all()
        user_branch = get_user_branch(self.request.user)
        if user_branch:
            return qs.filter(id=user_branch.id)
        return qs.filter(is_headquarters=True)


class BayViewSet(viewsets.ModelViewSet):
    """Shop wash/detailing bays with Min-Heap scheduling recommendations."""

    queryset = Bay.objects.all()
    serializer_class = BaySerializer
    permission_classes = [IsOwnerOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        qs = Bay.objects.select_related("branch").all()
        branch_param = self.request.query_params.get("branch_id")
        return scope_queryset_by_branch(qs, self.request.user, branch_param)

    def perform_create(self, serializer):
        branch = serializer.validated_data.get("branch") or get_user_branch(self.request.user)
        serializer.save(branch=branch)

    @extend_schema(request=BayRecommendRequestSerializer, responses=BaySerializer)
    @action(
        detail=False,
        methods=["post"],
        url_path="recommend",
        permission_classes=[IsAuthenticated],
    )
    def recommend(self, request):
        serializer = BayRecommendRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services = list(
            ServiceItem.objects.filter(
                id__in=serializer.validated_data["service_ids"], is_active=True
            )
        )
        if not services:
            return Response(
                {"detail": "No valid active services provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        bay = recommend_bay_for_services(services)
        if bay is None:
            return Response(
                {"detail": "No matching active bays available."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(BaySerializer(bay).data)


class EmployeeViewSet(viewsets.ModelViewSet):
    """Shop staff and certified detailing specialists."""

    queryset = Employee.objects.select_related("user", "branch").all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsOwnerOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        qs = Employee.objects.select_related("user", "branch").all()
        branch_param = self.request.query_params.get("branch_id")
        return scope_queryset_by_branch(qs, self.request.user, branch_param)

    def perform_create(self, serializer):
        branch = serializer.validated_data.get("branch") or get_user_branch(self.request.user)
        serializer.save(branch=branch)


class JobCardViewSet(viewsets.ModelViewSet):
    """Live Job Cards: intake check-in, Kanban transitions, detailing progress, photos, activity log & soft-delete."""

    serializer_class = JobCardSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_permissions(self):
        if self.action == "destroy":
            return [IsOwnerRole()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = (
            JobCard.objects.select_related(
                "vehicle", "bay", "branch", "assigned_employee", "qc_inspector"
            )
            .prefetch_related(
                "line_items__service",
                "photos",
                "warranties__service",
                "activity_logs__performed_by",
            )
            .all()
        )
        branch_param = self.request.query_params.get("branch_id")
        qs = scope_queryset_by_branch(qs, self.request.user, branch_param)

        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        payment_filter = self.request.query_params.get("payment_status")
        if payment_filter:
            qs = qs.filter(payment_status=payment_filter)
        if self.request.query_params.get("active_only") == "true":
            qs = qs.exclude(
                status__in=[JobCard.Status.DELIVERED, JobCard.Status.CANCELLED]
            )
        date_val = _parse_date_param(self.request.query_params.get("date"))
        date_from = _parse_date_param(self.request.query_params.get("date_from"))
        date_to = _parse_date_param(self.request.query_params.get("date_to"))
        date_field = self.request.query_params.get("date_field", "activity")
        if date_val:
            if date_field == "checked_in":
                qs = qs.filter(checked_in_at__date=date_val)
            elif date_field == "delivered":
                qs = qs.filter(delivered_at__date=date_val)
            else:
                qs = qs.filter(
                    Q(checked_in_at__date=date_val)
                    | Q(delivered_at__date=date_val)
                    | Q(completed_at__date=date_val)
                )
        else:
            if date_from:
                qs = qs.filter(
                    Q(checked_in_at__date__gte=date_from)
                    | Q(delivered_at__date__gte=date_from)
                )
            if date_to:
                qs = qs.filter(
                    Q(checked_in_at__date__lte=date_to)
                    | Q(delivered_at__date__lte=date_to)
                )
        return qs

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(request=JobCheckInRequestSerializer, responses={201: JobCardSerializer})
    def create(self, request):
        serializer = JobCheckInRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        user_branch = get_user_branch(request.user)
        if get_hierarchy_role(request.user) != UserRoleProfile.HierarchyRole.SUPER_ADMIN and user_branch:
            data["branch_id"] = user_branch.id
        try:
            job_card = create_job_card_checkin(**data, actor=request.user)
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        job_card = self.get_queryset().get(pk=job_card.pk)
        return Response(JobCardSerializer(job_card).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=JobTransitionRequestSerializer, responses=JobCardSerializer)
    @action(detail=True, methods=["post"], url_path="transition")
    def transition(self, request, pk=None):
        job_card = self.get_object()
        serializer = JobTransitionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = transition_job_status(
                job_card=job_card, **serializer.validated_data, actor=request.user
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        updated = self.get_queryset().get(pk=updated.pk)
        return Response(JobCardSerializer(updated).data)

    @extend_schema(request=DetailingStageRequestSerializer, responses=JobCardSerializer)
    @action(detail=True, methods=["post"], url_path="detailing-stage")
    def detailing_stage(self, request, pk=None):
        job_card = self.get_object()
        serializer = DetailingStageRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = advance_detailing_stage(
                job_card, serializer.validated_data["target_stage"], actor=request.user
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        updated = self.get_queryset().get(pk=updated.pk)
        return Response(JobCardSerializer(updated).data)

    @extend_schema(request=SettlePaymentRequestSerializer, responses=JobCardSerializer)
    @action(detail=True, methods=["post"], url_path="settle-payment")
    def settle_payment(self, request, pk=None):
        job_card = self.get_object()
        serializer = SettlePaymentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = settle_job_payment(
            job_card=job_card, **serializer.validated_data, actor=request.user
        )
        updated = self.get_queryset().get(pk=updated.pk)
        return Response(JobCardSerializer(updated).data)

    @extend_schema(request=IntakePhotoSerializer, responses={201: IntakePhotoSerializer})
    @action(
        detail=True,
        methods=["post"],
        url_path="photos",
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def upload_photo(self, request, pk=None):
        job_card = self.get_object()
        serializer = IntakePhotoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        photo = IntakePhoto.objects.create(job_card=job_card, **serializer.validated_data)
        log_job_activity(
            job_card=job_card,
            action=JobCardActivityLog.Action.PHOTO_ADDED,
            summary=f"Uploaded {photo.photo_stage} photo ({photo.panel_label}) by {actor_label(request.user)}",
            user=request.user,
        )
        return Response(
            IntakePhotoSerializer(photo).data, status=status.HTTP_201_CREATED
        )

    @action(
        detail=True,
        methods=["delete"],
        url_path=r"photos/(?P<photo_id>\d+)",
    )
    def delete_photo(self, request, pk=None, photo_id=None):
        job_card = self.get_object()
        photo = job_card.photos.filter(id=photo_id).first()
        if photo is None:
            return Response(
                {"detail": "Photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        photo.soft_delete(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WhatsAppMessageLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit log of automated invoices, stamp passes, ready alerts, and broadcasts."""

    queryset = WhatsAppMessageLog.objects.all()
    serializer_class = WhatsAppMessageLogSerializer
    permission_classes = [IsOwnerRole]


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    """Daily attendance & leave log with silent marker tracking and >24h edit audit trail."""

    queryset = AttendanceRecord.objects.select_related("employee", "marked_by").prefetch_related("edit_logs__edited_by").all()
    serializer_class = AttendanceRecordSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        branch_param = self.request.query_params.get("branch_id")
        qs = scope_queryset_by_branch(qs, self.request.user, branch_param)
        month = self.request.query_params.get("month")
        if month and len(month) == 7:
            year_str, month_str = month.split("-")
            qs = qs.filter(date__year=int(year_str), date__month=int(month_str))
        target_date = self.request.query_params.get("date")
        if target_date:
            qs = qs.filter(date=target_date)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        emp_qs = scope_queryset_by_branch(Employee.objects.all(), request.user)
        emp = emp_qs.filter(id=serializer.validated_data["employee"].id).first()
        if not emp:
            return Response(
                {"detail": "Employee not found in your branch."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            record, created = mark_employee_attendance(
                employee=emp,
                target_date=serializer.validated_data["date"],
                new_status=serializer.validated_data["status"],
                notes=serializer.validated_data.get("notes", ""),
                edit_reason=serializer.validated_data.get("edit_reason", ""),
                marked_by=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        out = self.get_serializer(record).data
        return Response(
            out,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="daily-sheet")
    def daily_sheet(self, request):
        date_str = request.query_params.get("date")
        today_ist = timezone.now().astimezone(IST).date()
        target_date = today_ist
        if date_str:
            from datetime import datetime as _dt

            try:
                target_date = _dt.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                return Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        branch_param = request.query_params.get("branch_id")
        emp_qs = scope_queryset_by_branch(
            Employee.objects.filter(is_active=True).order_by("name"),
            request.user,
            branch_param,
        )
        existing_map = {
            r.employee_id: r
            for r in AttendanceRecord.objects.select_related("marked_by")
            .prefetch_related("edit_logs__edited_by")
            .filter(date=target_date, employee__in=emp_qs)
        }
        is_over_24h = (today_ist - target_date).days >= 2
        rows = []
        for emp in emp_qs:
            rec = existing_map.get(emp.id)
            rec_over_24 = is_over_24h or (
                rec is not None
                and rec.created_at is not None
                and (timezone.now() - rec.created_at).total_seconds() > 86400
            )
            rows.append(
                {
                    "employee_id": emp.id,
                    "employee_name": emp.name,
                    "employee_role": emp.get_role_display(),
                    "record_id": rec.id if rec else None,
                    "status": rec.status if rec else None,
                    "notes": rec.notes if rec else "",
                    "marked_by_name": actor_label(rec.marked_by) if (rec and rec.marked_by) else None,
                    "marked_at": rec.marked_at.isoformat() if rec else None,
                    "requires_edit_reason": rec_over_24,
                    "edit_logs": (
                        [
                            {
                                "id": log.id,
                                "previous_status": log.previous_status,
                                "new_status": log.new_status,
                                "edit_reason": log.edit_reason,
                                "edited_by": log.edited_by_id,
                                "edited_by_name": actor_label(log.edited_by),
                                "edited_at": log.edited_at.isoformat(),
                            }
                            for log in rec.edit_logs.all()
                        ]
                        if rec
                        else []
                    ),
                }
            )
        return Response(
            {
                "date": target_date.isoformat(),
                "today_ist": today_ist.isoformat(),
                "is_over_24h": is_over_24h,
                "employees": rows,
            }
        )


class SuperAdminAttendanceViewSet(viewsets.ModelViewSet):
    """Super Admin live-camera selfie attendance with IST watermark, hash duplicate blocker & GPS check."""

    queryset = SuperAdminAttendance.objects.select_related("user", "branch").all()
    serializer_class = SuperAdminAttendanceSerializer
    permission_classes = [IsSuperAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        user_id = self.request.query_params.get("user_id")
        if user_id:
            qs = qs.filter(user_id=int(user_id))
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        if date_from:
            qs = qs.filter(server_ist_timestamp__date__gte=date_from)
        if date_to:
            qs = qs.filter(server_ist_timestamp__date__lte=date_to)
        return qs

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    def create(self, request, *args, **kwargs):
        image_file = request.FILES.get("selfie")
        if not image_file:
            return Response(
                {"detail": "Live camera selfie image is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        lat_raw = request.data.get("latitude")
        lng_raw = request.data.get("longitude")
        lat_val = None
        lng_val = None
        if lat_raw not in (None, "", "null", "undefined") and lng_raw not in (None, "", "null", "undefined"):
            try:
                from decimal import Decimal as _D

                lat_val = _D(str(lat_raw)).quantize(_D("0.000001"))
                lng_val = _D(str(lng_raw)).quantize(_D("0.000001"))
            except Exception:
                return Response(
                    {"detail": "Invalid GPS coordinates provided."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        branch_id = request.data.get("branch_id")
        try:
            record = submit_super_admin_selfie(
                user=request.user,
                image_file=image_file,
                latitude=lat_val,
                longitude=lng_val,
                branch_id=int(branch_id) if branch_id else None,
                notes=request.data.get("notes", ""),
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            SuperAdminAttendanceSerializer(record).data,
            status=status.HTTP_201_CREATED,
        )


class SalaryAdvanceViewSet(viewsets.ModelViewSet):
    """Mid-month salary advances (khata draws) recovered on payroll payout."""

    queryset = SalaryAdvance.objects.select_related("employee", "branch").all()
    serializer_class = SalaryAdvanceSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(created_at__date=date_val)
        return qs

    def perform_create(self, serializer):
        emp = serializer.validated_data["employee"]
        serializer.save(branch=emp.branch or get_user_branch(self.request.user))


class DamageIncidentViewSet(viewsets.ModelViewSet):
    """Employee damage incidents with owner approval/waiver, rollover balances & Super Admin alert."""

    queryset = DamageIncident.objects.select_related("employee", "job_card", "branch").all()
    serializer_class = DamageIncidentSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(created_at__date=date_val)
        return qs

    def perform_create(self, serializer):
        emp = serializer.validated_data["employee"]
        inc = serializer.save(branch=emp.branch or get_user_branch(self.request.user))
        dispatch_push_notification(
            title=f"Damage Logged: {inc.employee.name}",
            body=f"Rs.{inc.damage_cost} — {inc.description[:80]} (Logged by {actor_label(self.request.user)})",
            event_type="DAMAGE_LOGGED",
            url="/",
            branch_id=inc.branch_id,
            is_alert_or_billing=True,
        )
        if inc.job_card:
            log_job_activity(
                job_card=inc.job_card,
                action=JobCardActivityLog.Action.DAMAGE_LOGGED,
                summary=f"Damage logged on {inc.employee.name} (Rs.{inc.damage_cost})",
                user=self.request.user,
            )

    @extend_schema(request=None, responses=DamageIncidentSerializer)
    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        incident = self.get_object()
        incident.approved_by_owner = True
        incident.is_waived = False
        incident.save(update_fields=["approved_by_owner", "is_waived"])
        return Response(DamageIncidentSerializer(incident).data)

    @extend_schema(request=None, responses=DamageIncidentSerializer)
    @action(detail=True, methods=["post"], url_path="waive")
    def waive(self, request, pk=None):
        incident = self.get_object()
        incident.is_waived = True
        incident.save(update_fields=["is_waived"])
        return Response(DamageIncidentSerializer(incident).data)


class PayrollRecordViewSet(viewsets.ModelViewSet):
    """Monthly payroll generation (with 20% damage cap), payout execution & soft-delete."""

    queryset = PayrollRecord.objects.select_related("employee", "branch").all()
    serializer_class = PayrollRecordSerializer
    permission_classes = [IsOwnerRole]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        month = self.request.query_params.get("month")
        if month and len(month) == 7:
            year_str, month_str = month.split("-")
            qs = qs.filter(month__year=int(year_str), month__month=int(month_str))
        return qs

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(
        request=PayrollGenerateRequestSerializer,
        responses=PayrollRecordSerializer(many=True),
    )
    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        serializer = PayrollGenerateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        branch = get_user_branch(request.user)
        if get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            b_param = request.query_params.get("branch_id")
            branch = Branch.objects.filter(id=int(b_param)).first() if (b_param and b_param.isdigit()) else None
        try:
            records = generate_monthly_payroll(
                **serializer.validated_data, branch=branch
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(PayrollRecordSerializer(records, many=True).data)

    @extend_schema(request=None, responses=PayrollRecordSerializer)
    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        payroll = self.get_object()
        try:
            updated = mark_payroll_paid(payroll.id)
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(PayrollRecordSerializer(updated).data)


class ConsumableItemViewSet(viewsets.ModelViewSet):
    """3-Mode Inventory: Staff can log usage/can-open/damaged tools; only Super Admins manage master items & restocks."""

    queryset = ConsumableItem.objects.select_related("default_service", "branch").all()
    serializer_class = ConsumableItemSerializer
    pagination_class = None

    def get_permissions(self):
        if self.action in {"list", "retrieve", "log_usage", "open_can", "report_damaged"}:
            return [IsAuthenticated()]
        return [IsSuperAdmin()]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        item_type = self.request.query_params.get("item_type")
        if item_type:
            qs = qs.filter(item_type=item_type)
        if self.request.query_params.get("low_stock") == "true":
            qs = qs.filter(current_stock__lte=F("reorder_threshold"))
        return qs

    def perform_create(self, serializer):
        branch = serializer.validated_data.get("branch") or get_user_branch(self.request.user) or Branch.objects.filter(is_headquarters=True).first()
        activity_date = _parse_date_param(self.request.data.get("activity_date")) or timezone.localdate()
        item = serializer.save(branch=branch)
        StockMovementLog.objects.create(
            item=item,
            change_type=StockMovementLog.ChangeType.IN,
            quantity_change=item.current_stock,
            balance_after=item.current_stock,
            activity_date=activity_date,
            reason="Opening stock registered by Super Admin",
            performed_by=self.request.user,
        )

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(request=RestockRequestSerializer, responses=ConsumableItemSerializer)
    @action(detail=True, methods=["post"], url_path="restock")
    def restock(self, request, pk=None):
        item = self.get_object()
        serializer = RestockRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = restock_consumable(
                consumable_id=item.id,
                quantity_added=serializer.validated_data["quantity_added"],
                reason=serializer.validated_data.get("reason", "Restocked"),
                activity_date=serializer.validated_data.get("activity_date"),
                user=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(ConsumableItemSerializer(updated).data)

    @extend_schema(request=AdjustStockRequestSerializer, responses=ConsumableItemSerializer)
    @action(detail=True, methods=["post"], url_path="adjust")
    def adjust(self, request, pk=None):
        item = self.get_object()
        serializer = AdjustStockRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = adjust_consumable_stock(
                consumable_id=item.id,
                new_quantity=serializer.validated_data["new_quantity"],
                reason=serializer.validated_data["reason"],
                activity_date=serializer.validated_data.get("activity_date"),
                user=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(ConsumableItemSerializer(updated).data)

    @extend_schema(request=OpenCanRequestSerializer, responses={201: StockMovementLogSerializer})
    @action(detail=True, methods=["post"], url_path="open-can")
    def open_can(self, request, pk=None):
        item = self.get_object()
        serializer = OpenCanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            log = open_new_chemical_can(
                consumable_id=item.id,
                job_card_id=serializer.validated_data.get("job_card_id"),
                reason=serializer.validated_data.get("reason", "Opened new can"),
                activity_date=serializer.validated_data.get("activity_date"),
                user=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(StockMovementLogSerializer(log).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReportDamagedUtensilSerializer, responses={201: StockMovementLogSerializer})
    @action(detail=True, methods=["post"], url_path="report-damaged")
    def report_damaged(self, request, pk=None):
        item = self.get_object()
        serializer = ReportDamagedUtensilSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            log = report_damaged_utensil(
                consumable_id=item.id,
                quantity_damaged=serializer.validated_data["quantity_damaged"],
                reason=serializer.validated_data["reason"],
                activity_date=serializer.validated_data.get("activity_date"),
                user=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(StockMovementLogSerializer(log).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=LogConsumableUsageRequestSerializer,
        responses={201: ConsumableUsageSerializer},
    )
    @action(detail=False, methods=["post"], url_path="log-usage")
    def log_usage(self, request):
        serializer = LogConsumableUsageRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            usage = log_consumable_usage(
                **serializer.validated_data,
                user=request.user,
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            ConsumableUsageSerializer(usage).data, status=status.HTTP_201_CREATED
        )


class ConsumableUsageViewSet(viewsets.ReadOnlyModelViewSet):
    """Recent consumable usage entries linked to job cards."""

    queryset = ConsumableUsage.objects.select_related(
        "consumable", "job_card", "job_card__vehicle", "performed_by"
    ).all()
    serializer_class = ConsumableUsageSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        branch = get_user_branch(self.request.user)
        if get_hierarchy_role(self.request.user) != UserRoleProfile.HierarchyRole.SUPER_ADMIN and branch:
            qs = qs.filter(Q(job_card__branch=branch) | Q(job_card__branch__isnull=True))
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(activity_date=date_val)
        return qs


class StockMovementLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Immutable audit log of every stock IN, USED, DAMAGED, or ADJUSTED event."""

    queryset = StockMovementLog.objects.select_related(
        "item", "job_card", "job_card__vehicle", "performed_by"
    ).all()
    serializer_class = StockMovementLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        branch = get_user_branch(self.request.user)
        if get_hierarchy_role(self.request.user) != UserRoleProfile.HierarchyRole.SUPER_ADMIN and branch:
            qs = qs.filter(Q(item__branch=branch) | Q(item__branch__isnull=True))
        item_id = self.request.query_params.get("item_id")
        if item_id:
            qs = qs.filter(item_id=int(item_id))
        change_type = self.request.query_params.get("change_type")
        if change_type:
            qs = qs.filter(change_type=change_type)
        date_val = _parse_date_param(self.request.query_params.get("date"))
        date_from = _parse_date_param(self.request.query_params.get("date_from"))
        date_to = _parse_date_param(self.request.query_params.get("date_to"))
        if date_val:
            qs = qs.filter(activity_date=date_val)
        else:
            if date_from:
                qs = qs.filter(activity_date__gte=date_from)
            if date_to:
                qs = qs.filter(activity_date__lte=date_to)
        return qs


class OfferCampaignViewSet(viewsets.ModelViewSet):
    """WhatsApp Bulk Offer Broadcast Campaigns with audience segmentation and FIFO rate-limited queue."""

    queryset = OfferCampaign.objects.prefetch_related("logs").all()
    serializer_class = OfferCampaignSerializer
    permission_classes = [IsOwnerRole]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="audience",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Audience cohort (ALL, LOYALTY_4_PLUS, CHURN_30_DAYS, DETAILING_CLIENTS)",
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @action(detail=False, methods=["get"], url_path="preview-audience")
    def preview_audience(self, request):
        audience = request.query_params.get("audience", OfferCampaign.Audience.ALL)
        return Response(preview_campaign_audience(audience))

    @extend_schema(request=None, responses=OfferCampaignSerializer)
    @action(detail=True, methods=["post"], url_path="dispatch")
    def dispatch_campaign(self, request, pk=None):
        campaign = self.get_object()
        updated = dispatch_offer_campaign(campaign_id=campaign.id)
        return Response(OfferCampaignSerializer(updated).data)

    @extend_schema(request=None, responses=OfferCampaignSerializer)
    @action(detail=True, methods=["post"], url_path="process-queued")
    def process_queued(self, request, pk=None):
        campaign = self.get_object()
        updated = process_queued_campaign_messages(campaign_id=campaign.id)
        return Response(OfferCampaignSerializer(updated).data)


class WhatsAppOptOutView(APIView):
    """Handle customer STOP/START opt-out replies for Meta WhatsApp compliance."""

    permission_classes = [IsOwnerRole]

    @extend_schema(
        request=WhatsAppOptOutRequestSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        serializer = WhatsAppOptOutRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(handle_whatsapp_opt_out(**serializer.validated_data))


class ExecutiveAnalyticsView(APIView):
    """Owner dashboard metrics scoped by branch for Franchise Owners, global for Super Admins."""

    permission_classes = [IsOwnerRole]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        branch = get_user_branch(request.user)
        if get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            b_param = request.query_params.get("branch_id")
            branch = Branch.objects.filter(id=int(b_param)).first() if (b_param and b_param.isdigit()) else None
        return Response(get_executive_analytics(branch=branch))


class HomeDashboardView(APIView):
    """Home quick-action pulse counters scoped to active branch."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        branch = get_user_branch(request.user)
        if get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            b_param = request.query_params.get("branch_id")
            branch = Branch.objects.filter(id=int(b_param)).first() if (b_param and b_param.isdigit()) else None
        target_date = _parse_date_param(request.query_params.get("date"))
        return Response(get_home_dashboard_summary(branch=branch, target_date=target_date))


class EnquiryViewSet(viewsets.ModelViewSet):
    """Lead & customer inquiry follow-up pipeline (soft-delete protected)."""

    queryset = Enquiry.objects.select_related("converted_job_card", "branch").all()
    serializer_class = EnquirySerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        date_val = _parse_date_param(self.request.query_params.get("date"))
        date_from = _parse_date_param(self.request.query_params.get("date_from"))
        date_to = _parse_date_param(self.request.query_params.get("date_to"))
        if date_val:
            qs = qs.filter(Q(follow_up_date=date_val) | Q(created_at__date=date_val))
        else:
            if date_from:
                qs = qs.filter(
                    Q(follow_up_date__gte=date_from) | Q(created_at__date__gte=date_from)
                )
            if date_to:
                qs = qs.filter(
                    Q(follow_up_date__lte=date_to) | Q(created_at__date__lte=date_to)
                )
        return qs

    def perform_create(self, serializer):
        serializer.save(branch=get_user_branch(self.request.user))

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)


class CashbookTransactionViewSet(viewsets.ModelViewSet):
    """Daily shop Income & Expense cashbook (branch-scoped + soft-delete protected)."""

    queryset = CashbookTransaction.objects.select_related("employee", "job_card", "branch").all()
    serializer_class = CashbookTransactionSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        tx_type = self.request.query_params.get("tx_type")
        if tx_type:
            qs = qs.filter(tx_type=tx_type)
        date_val = _parse_date_param(self.request.query_params.get("date"))
        date_from = _parse_date_param(self.request.query_params.get("date_from"))
        date_to = _parse_date_param(self.request.query_params.get("date_to"))
        if date_val:
            qs = qs.filter(tx_date=date_val)
        else:
            if date_from:
                qs = qs.filter(tx_date__gte=date_from)
            if date_to:
                qs = qs.filter(tx_date__lte=date_to)
        return qs

    def perform_create(self, serializer):
        serializer.save(branch=get_user_branch(self.request.user))

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        branch = get_user_branch(request.user)
        if get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            b_param = request.query_params.get("branch_id")
            branch = Branch.objects.filter(id=int(b_param)).first() if (b_param and b_param.isdigit()) else None
        target_date = _parse_date_param(request.query_params.get("date"))
        date_from = _parse_date_param(request.query_params.get("date_from"))
        date_to = _parse_date_param(request.query_params.get("date_to"))
        return Response(
            get_cashbook_summary(
                branch=branch,
                target_date=target_date,
                date_from=date_from,
                date_to=date_to,
            )
        )


class EstimateViewSet(viewsets.ModelViewSet):
    """Price estimates / quotations convertible into live Job Cards."""

    queryset = Estimate.objects.select_related("converted_job_card", "branch").all()
    serializer_class = EstimateSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(created_at__date=date_val)
        return qs

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(
        request=EstimateCreateRequestSerializer,
        responses={201: EstimateSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = EstimateCreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            est = create_estimate(
                **serializer.validated_data,
                branch=get_user_branch(request.user),
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(EstimateSerializer(est).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=EstimateConvertRequestSerializer,
        responses={201: JobCardSerializer},
    )
    @action(detail=True, methods=["post"], url_path="convert")
    def convert(self, request, pk=None):
        est = self.get_object()
        serializer = EstimateConvertRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            job = convert_estimate_to_job(
                estimate_id=est.id, **serializer.validated_data
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        job_full = (
            JobCard.objects.select_related(
                "vehicle", "bay", "branch", "assigned_employee", "qc_inspector"
            )
            .prefetch_related("line_items__service", "photos", "warranties__service", "activity_logs__performed_by")
            .get(pk=job.pk)
        )
        return Response(JobCardSerializer(job_full).data, status=status.HTTP_201_CREATED)


class PickupDropRequestViewSet(viewsets.ModelViewSet):
    """Door-to-door pickup and drop-off vehicle tracking."""

    queryset = PickupDropRequest.objects.select_related(
        "assigned_driver", "job_card", "branch"
    ).all()
    serializer_class = PickupDropRequestSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = scope_queryset_by_branch(
            super().get_queryset(),
            self.request.user,
            self.request.query_params.get("branch_id"),
        )
        req_type = self.request.query_params.get("request_type")
        if req_type:
            qs = qs.filter(request_type=req_type)
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(scheduled_at__date=date_val)
        return qs

    def perform_create(self, serializer):
        serializer.save(branch=get_user_branch(self.request.user))

    def perform_destroy(self, instance):
        instance.soft_delete(self.request.user)

    @extend_schema(request=None, responses=PickupDropRequestSerializer)
    @action(detail=True, methods=["post"], url_path="complete")
    def mark_complete(self, request, pk=None):
        req = self.get_object()
        req.status = PickupDropRequest.Status.COMPLETED
        req.save(update_fields=["status"])
        return Response(PickupDropRequestSerializer(req).data)


class WarrantyTrackerViewSet(viewsets.ReadOnlyModelViewSet):
    """Ceramic & PPF warranty certificates and expiry tracking."""

    queryset = WarrantyRecord.objects.select_related(
        "vehicle", "job_card", "service"
    ).order_by("valid_until")
    serializer_class = WarrantyTrackerSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        branch = get_user_branch(self.request.user)
        if get_hierarchy_role(self.request.user) != UserRoleProfile.HierarchyRole.SUPER_ADMIN and branch:
            qs = qs.filter(Q(job_card__branch=branch) | Q(job_card__branch__isnull=True))
        date_val = _parse_date_param(self.request.query_params.get("date"))
        if date_val:
            qs = qs.filter(activity_date=date_val)
        return qs


class VapidPublicKeyView(APIView):
    """Return configured VAPID public key for Super Admins & Franchise Owners."""

    permission_classes = [IsOwnerRole]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        key = get_vapid_public_key()
        return Response({"public_key": key, "configured": bool(key)})


class PushSubscriptionViewSet(viewsets.ModelViewSet):
    """Multi-device browser push subscription CRUD (Super Admins & Franchise Owners)."""

    queryset = PushSubscription.objects.select_related("user", "branch").all()
    serializer_class = PushSubscriptionSerializer
    permission_classes = [IsOwnerRole]
    pagination_class = None

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def _resolve_scope(self, request, requested_scope: str | None):
        if get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            scope = (
                requested_scope
                if requested_scope
                in {
                    PushSubscription.BranchScope.HQ_ONLY,
                    PushSubscription.BranchScope.ALL_BRANCHES,
                }
                else PushSubscription.BranchScope.HQ_ONLY
            )
            return scope, None
        return PushSubscription.BranchScope.ASSIGNED_BRANCH, get_user_branch(request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        endpoint = serializer.validated_data["endpoint"]
        scope, branch = self._resolve_scope(
            request, serializer.validated_data.get("branch_scope")
        )
        sub, created = PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": request.user,
                "branch": branch,
                "branch_scope": scope,
                "p256dh": serializer.validated_data["p256dh"],
                "auth": serializer.validated_data["auth"],
                "device_label": serializer.validated_data.get("device_label", ""),
                "notification_mode": serializer.validated_data.get(
                    "notification_mode", PushSubscription.NotificationMode.ALL_STAGES
                ),
                "is_active": True,
            },
        )
        return Response(
            PushSubscriptionSerializer(sub).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def perform_update(self, serializer):
        scope, branch = self._resolve_scope(
            self.request,
            serializer.validated_data.get("branch_scope", serializer.instance.branch_scope),
        )
        serializer.save(branch_scope=scope, branch=branch)


class TestPushView(APIView):
    """Send an immediate test lock-screen push notification to the signed-in Owner/Super Admin."""

    permission_classes = [IsOwnerRole]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        result = send_test_push_to_user(request.user)
        return Response(result)
