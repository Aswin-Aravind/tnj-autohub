from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics_services import get_executive_analytics
from .permissions import IsOwnerOrReadOnly, IsOwnerRole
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
    CashbookTransaction,
    ConsumableItem,
    ConsumableUsage,
    DamageIncident,
    Employee,
    Enquiry,
    Estimate,
    IntakePhoto,
    JobCard,
    OfferCampaign,
    PayrollRecord,
    PickupDropRequest,
    SalaryAdvance,
    ServiceItem,
    Vehicle,
    WarrantyRecord,
    WhatsAppMessageLog,
)
from .payroll_services import (
    generate_monthly_payroll,
    log_consumable_usage,
    mark_payroll_paid,
    restock_consumable,
)
from .phase5_services import (
    convert_estimate_to_job,
    create_estimate,
    get_cashbook_summary,
    get_home_dashboard_summary,
)
from .serializers import (
    AttendanceRecordSerializer,
    BayRecommendRequestSerializer,
    BaySerializer,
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
    PayrollGenerateRequestSerializer,
    PayrollRecordSerializer,
    PickupDropRequestSerializer,
    RestockRequestSerializer,
    SalaryAdvanceSerializer,
    ServiceItemSerializer,
    SettlePaymentRequestSerializer,
    ShopSettingsSerializer,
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


class BayViewSet(viewsets.ModelViewSet):
    """Shop wash/detailing bays with Min-Heap scheduling recommendations."""

    queryset = Bay.objects.all()
    serializer_class = BaySerializer
    permission_classes = [IsOwnerOrReadOnly]
    pagination_class = None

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

    queryset = Employee.objects.select_related("user").all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsOwnerOrReadOnly]
    pagination_class = None


class JobCardViewSet(viewsets.ReadOnlyModelViewSet):
    """Live Job Cards: intake check-in, Kanban transitions, detailing DAG, photos, and split-tender billing."""

    serializer_class = JobCardSerializer

    def get_queryset(self):
        qs = (
            JobCard.objects.select_related(
                "vehicle", "bay", "assigned_employee", "qc_inspector"
            )
            .prefetch_related("line_items__service", "photos", "warranties__service")
            .all()
        )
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
        return qs

    @extend_schema(request=JobCheckInRequestSerializer, responses={201: JobCardSerializer})
    def create(self, request):
        serializer = JobCheckInRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            job_card = create_job_card_checkin(**serializer.validated_data)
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
                job_card=job_card, **serializer.validated_data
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
                job_card, serializer.validated_data["target_stage"]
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
        updated = settle_job_payment(job_card=job_card, **serializer.validated_data)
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
        if photo.image:
            try:
                photo.image.close()
                photo.image.delete(save=False)
            except OSError:
                pass
        photo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WhatsAppMessageLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit log of automated invoices, stamp passes, ready alerts, and broadcasts."""

    queryset = WhatsAppMessageLog.objects.all()
    serializer_class = WhatsAppMessageLogSerializer
    permission_classes = [IsOwnerRole]


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    """Daily attendance & leave log (upserts cleanly per employee + date)."""

    queryset = AttendanceRecord.objects.select_related("employee").all()
    serializer_class = AttendanceRecordSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        month = self.request.query_params.get("month")
        if month and len(month) == 7:
            year_str, month_str = month.split("-")
            qs = qs.filter(date__year=int(year_str), date__month=int(month_str))
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record, created = AttendanceRecord.objects.update_or_create(
            employee=serializer.validated_data["employee"],
            date=serializer.validated_data["date"],
            defaults={
                "status": serializer.validated_data["status"],
                "notes": serializer.validated_data.get("notes", ""),
            },
        )
        out = self.get_serializer(record).data
        return Response(
            out,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SalaryAdvanceViewSet(viewsets.ModelViewSet):
    """Mid-month salary advances (khata draws) recovered on payroll payout."""

    queryset = SalaryAdvance.objects.select_related("employee").all()
    serializer_class = SalaryAdvanceSerializer
    permission_classes = [IsOwnerRole]


class DamageIncidentViewSet(viewsets.ModelViewSet):
    """Employee damage incidents with owner approval/waiver and rollover balances."""

    queryset = DamageIncident.objects.select_related("employee", "job_card").all()
    serializer_class = DamageIncidentSerializer
    permission_classes = [IsOwnerRole]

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


class PayrollRecordViewSet(viewsets.ReadOnlyModelViewSet):
    """Monthly payroll generation (with 20% damage cap) and payout execution."""

    queryset = PayrollRecord.objects.select_related("employee").all()
    serializer_class = PayrollRecordSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        month = self.request.query_params.get("month")
        if month and len(month) == 7:
            year_str, month_str = month.split("-")
            qs = qs.filter(month__year=int(year_str), month__month=int(month_str))
        return qs

    @extend_schema(
        request=PayrollGenerateRequestSerializer,
        responses=PayrollRecordSerializer(many=True),
    )
    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        serializer = PayrollGenerateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            records = generate_monthly_payroll(**serializer.validated_data)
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
    """Chemicals, ceramic vials, PPF rolls, and polishing pads inventory."""

    queryset = ConsumableItem.objects.all()
    serializer_class = ConsumableItemSerializer
    permission_classes = [IsOwnerRole]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("low_stock") == "true":
            from django.db.models import F

            qs = qs.filter(current_stock__lte=F("reorder_threshold"))
        return qs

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
            )
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages if hasattr(exc, "messages") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(ConsumableItemSerializer(updated).data)

    @extend_schema(
        request=LogConsumableUsageRequestSerializer,
        responses={201: ConsumableUsageSerializer},
    )
    @action(detail=False, methods=["post"], url_path="log-usage")
    def log_usage(self, request):
        serializer = LogConsumableUsageRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            usage = log_consumable_usage(**serializer.validated_data)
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

    queryset = ConsumableUsage.objects.select_related("consumable", "job_card").all()
    serializer_class = ConsumableUsageSerializer
    permission_classes = [IsOwnerRole]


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
    """Owner dashboard metrics: revenue split, bay utilization, loyalty liability, churn, and technician productivity."""

    permission_classes = [IsOwnerRole]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(get_executive_analytics())


class HomeDashboardView(APIView):
    """Home quick-action pulse counters for shop tablets and desktop."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(get_home_dashboard_summary())


class EnquiryViewSet(viewsets.ModelViewSet):
    """Lead & customer inquiry follow-up pipeline."""

    queryset = Enquiry.objects.select_related("converted_job_card").all()
    serializer_class = EnquirySerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs


class CashbookTransactionViewSet(viewsets.ModelViewSet):
    """Daily shop Income & Expense cashbook across Cash, UPI, Card, and Bank."""

    queryset = CashbookTransaction.objects.select_related("employee", "job_card").all()
    serializer_class = CashbookTransactionSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        tx_type = self.request.query_params.get("tx_type")
        if tx_type:
            qs = qs.filter(tx_type=tx_type)
        return qs

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        return Response(get_cashbook_summary())


class EstimateViewSet(viewsets.ModelViewSet):
    """Price estimates / quotations convertible into live Job Cards."""

    queryset = Estimate.objects.select_related("converted_job_card").all()
    serializer_class = EstimateSerializer
    permission_classes = [IsOwnerRole]

    @extend_schema(
        request=EstimateCreateRequestSerializer,
        responses={201: EstimateSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = EstimateCreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            est = create_estimate(**serializer.validated_data)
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
                "vehicle", "bay", "assigned_employee", "qc_inspector"
            )
            .prefetch_related("line_items__service", "photos", "warranties__service")
            .get(pk=job.pk)
        )
        return Response(JobCardSerializer(job_full).data, status=status.HTTP_201_CREATED)


class PickupDropRequestViewSet(viewsets.ModelViewSet):
    """Door-to-door pickup and drop-off vehicle tracking."""

    queryset = PickupDropRequest.objects.select_related(
        "assigned_driver", "job_card"
    ).all()
    serializer_class = PickupDropRequestSerializer
    permission_classes = [IsOwnerRole]

    def get_queryset(self):
        qs = super().get_queryset()
        req_type = self.request.query_params.get("request_type")
        if req_type:
            qs = qs.filter(request_type=req_type)
        return qs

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
