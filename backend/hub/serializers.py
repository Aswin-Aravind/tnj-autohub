from decimal import Decimal
from rest_framework import serializers

from .dsa_engine import DetailingStageDAG
from .validators import validate_indian_plate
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
    JobCardService,
    OfferCampaign,
    PayrollRecord,
    PickupDropRequest,
    SalaryAdvance,
    ServiceItem,
    ServicePrice,
    ShopSettings,
    Vehicle,
    WarrantyRecord,
    WhatsAppMessageLog,
)


class ShopSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShopSettings
        fields = [
            "id",
            "shop_name",
            "location",
            "loyalty_target_stamps",
            "damage_deduction_cap_percent",
            "whatsapp_rate_limit_per_min",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]


class ServicePriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServicePrice
        fields = [
            "id",
            "vehicle_class",
            "price",
            "estimated_minutes",
            "technician_commission_percent",
        ]


class ServiceItemSerializer(serializers.ModelSerializer):
    prices = ServicePriceSerializer(many=True, read_only=True)

    class Meta:
        model = ServiceItem
        fields = [
            "id",
            "code",
            "name",
            "category",
            "is_loyalty_stamp_eligible",
            "requires_warranty",
            "default_warranty_months",
            "description",
            "is_active",
            "prices",
        ]


class BaySerializer(serializers.ModelSerializer):
    is_available_now = serializers.SerializerMethodField()

    class Meta:
        model = Bay
        fields = [
            "id",
            "name",
            "bay_type",
            "has_hydraulic_lift",
            "has_ir_curing_lamp",
            "is_active",
            "busy_until",
            "is_available_now",
        ]

    def get_is_available_now(self, obj: Bay) -> bool:
        from django.utils import timezone

        return obj.busy_until is None or obj.busy_until <= timezone.now()


class BayRecommendRequestSerializer(serializers.Serializer):
    service_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )


class EmployeeSerializer(serializers.ModelSerializer):
    login_username = serializers.CharField(
        source="user.username", read_only=True, default=None
    )

    class Meta:
        model = Employee
        fields = [
            "id",
            "name",
            "phone",
            "login_username",
            "role",
            "skills",
            "base_monthly_salary",
            "default_commission_percent",
            "paid_leave_quota",
            "upi_id",
            "is_active",
            "joined_on",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request:
            from .permissions import get_user_role

            if get_user_role(request.user) != "OWNER":
                data.pop("base_monthly_salary", None)
                data.pop("default_commission_percent", None)
                data.pop("paid_leave_quota", None)
                data.pop("upi_id", None)
        return data


class WarrantyRecordSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)

    class Meta:
        model = WarrantyRecord
        fields = [
            "id",
            "service",
            "service_name",
            "certificate_code",
            "product_serial",
            "valid_from",
            "valid_until",
        ]


class VehicleSerializer(serializers.ModelSerializer):
    free_wash_eligible = serializers.SerializerMethodField()
    warranties = WarrantyRecordSerializer(many=True, read_only=True)

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "registration_number",
            "make_model",
            "color",
            "vehicle_class",
            "owner_name",
            "whatsapp_number",
            "whatsapp_opted_out",
            "wash_stamps",
            "free_wash_eligible",
            "total_visits",
            "last_visit_at",
            "created_at",
            "warranties",
        ]
        read_only_fields = ["id", "total_visits", "last_visit_at", "created_at"]

    def get_free_wash_eligible(self, obj: Vehicle) -> bool:
        from .services import get_shop_settings

        return obj.wash_stamps >= get_shop_settings().loyalty_target_stamps


class JobCardServiceSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)
    service_code = serializers.CharField(source="service.code", read_only=True)
    category = serializers.CharField(source="service.category", read_only=True)

    class Meta:
        model = JobCardService
        fields = [
            "id",
            "service",
            "service_code",
            "service_name",
            "category",
            "unit_price",
            "discount_amount",
            "commission_amount",
            "is_loyalty_free",
        ]


class IntakePhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = IntakePhoto
        fields = [
            "id",
            "job_card",
            "image",
            "photo_stage",
            "panel_label",
            "notes",
            "captured_at",
        ]
        read_only_fields = ["id", "job_card", "captured_at"]


class JobCardSerializer(serializers.ModelSerializer):
    vehicle_detail = VehicleSerializer(source="vehicle", read_only=True)
    bay_name = serializers.CharField(source="bay.name", read_only=True, default=None)
    assigned_employee_name = serializers.CharField(
        source="assigned_employee.name", read_only=True, default=None
    )
    qc_inspector_name = serializers.CharField(
        source="qc_inspector.name", read_only=True, default=None
    )
    line_items = JobCardServiceSerializer(many=True, read_only=True)
    photos = IntakePhotoSerializer(many=True, read_only=True)
    warranties = WarrantyRecordSerializer(many=True, read_only=True)
    next_detailing_stages = serializers.SerializerMethodField()
    balance_due = serializers.SerializerMethodField()

    class Meta:
        model = JobCard
        fields = [
            "id",
            "job_number",
            "vehicle",
            "vehicle_detail",
            "bay",
            "bay_name",
            "assigned_employee",
            "assigned_employee_name",
            "status",
            "current_detailing_stage",
            "next_detailing_stages",
            "intake_notes",
            "belongings_notes",
            "belongings_acknowledged",
            "qc_passed",
            "qc_inspector",
            "qc_inspector_name",
            "is_free_loyalty_wash",
            "loyalty_stamp_awarded",
            "subtotal",
            "loyalty_discount",
            "extra_discount",
            "total_amount",
            "advance_paid",
            "cash_paid",
            "upi_paid",
            "card_paid",
            "balance_due",
            "payment_status",
            "estimated_completion_at",
            "checked_in_at",
            "completed_at",
            "delivered_at",
            "line_items",
            "photos",
            "warranties",
        ]

    def get_next_detailing_stages(self, obj: JobCard) -> list[dict[str, str]]:
        if not obj.current_detailing_stage:
            return []
        return [
            {"code": s, "label": DetailingStageDAG.LABELS.get(s, s)}
            for s in DetailingStageDAG.valid_next_stages(obj.current_detailing_stage)
        ]

    def get_balance_due(self, obj: JobCard) -> Decimal:
        paid = obj.advance_paid + obj.cash_paid + obj.upi_paid + obj.card_paid
        return max(Decimal("0.00"), obj.total_amount - paid)


class JobCheckInRequestSerializer(serializers.Serializer):
    registration_number = serializers.CharField(max_length=20)
    owner_name = serializers.CharField(max_length=100)
    whatsapp_number = serializers.CharField(max_length=15)
    vehicle_class = serializers.ChoiceField(
        choices=Vehicle.VehicleClass.choices, default=Vehicle.VehicleClass.HATCHBACK
    )
    make_model = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    color = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    service_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )
    bay_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    assigned_employee_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    intake_notes = serializers.CharField(required=False, allow_blank=True, default="")
    belongings_notes = serializers.CharField(required=False, allow_blank=True, default="")
    belongings_acknowledged = serializers.BooleanField(required=False, default=False)
    advance_paid = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )
    extra_discount = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )

    def validate_registration_number(self, value: str) -> str:
        try:
            return validate_indian_plate(value)
        except Exception as exc:
            msg = exc.messages[0] if hasattr(exc, "messages") else str(exc)
            raise serializers.ValidationError(msg)


class JobTransitionRequestSerializer(serializers.Serializer):
    target_status = serializers.ChoiceField(choices=JobCard.Status.choices)
    qc_passed = serializers.BooleanField(required=False)
    qc_inspector_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    bay_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    assigned_employee_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class DetailingStageRequestSerializer(serializers.Serializer):
    target_stage = serializers.ChoiceField(
        choices=[(k, v) for k, v in DetailingStageDAG.LABELS.items()]
    )


class SettlePaymentRequestSerializer(serializers.Serializer):
    cash_paid = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )
    upi_paid = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )
    card_paid = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )
    extra_discount = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )


class WhatsAppMessageLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = WhatsAppMessageLog
        fields = [
            "id",
            "recipient_phone",
            "recipient_name",
            "message_type",
            "campaign",
            "job_card",
            "payload_text",
            "status",
            "provider_message_id",
            "created_at",
        ]


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name", read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = ["id", "employee", "employee_name", "date", "status", "notes"]
        validators = []


class SalaryAdvanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name", read_only=True)

    class Meta:
        model = SalaryAdvance
        fields = [
            "id",
            "employee",
            "employee_name",
            "amount",
            "reason",
            "issued_date",
            "is_recovered",
        ]
        read_only_fields = ["id", "is_recovered"]


class DamageIncidentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name", read_only=True)
    job_number = serializers.CharField(
        source="job_card.job_number", read_only=True, default=None
    )

    class Meta:
        model = DamageIncident
        fields = [
            "id",
            "employee",
            "employee_name",
            "job_card",
            "job_number",
            "description",
            "damage_cost",
            "remaining_balance",
            "incident_date",
            "approved_by_owner",
            "is_waived",
            "created_at",
        ]
        read_only_fields = ["id", "remaining_balance", "created_at"]


class PayrollRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name", read_only=True)
    employee_role = serializers.CharField(source="employee.role", read_only=True)
    employee_upi = serializers.CharField(source="employee.upi_id", read_only=True)

    class Meta:
        model = PayrollRecord
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_role",
            "employee_upi",
            "month",
            "working_days_in_month",
            "days_worked",
            "paid_leaves_taken",
            "unpaid_leaves_taken",
            "base_earned",
            "merit_commission",
            "advance_deduction",
            "damage_deduction",
            "net_payout",
            "is_paid",
            "paid_at",
            "generated_at",
        ]


class PayrollGenerateRequestSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2020, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)
    working_days_in_month = serializers.IntegerField(
        min_value=1, max_value=31, required=False, default=26
    )


class ConsumableItemSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = ConsumableItem
        fields = [
            "id",
            "name",
            "sku",
            "unit",
            "current_stock",
            "reorder_threshold",
            "cost_per_unit",
            "is_low_stock",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]


class ConsumableUsageSerializer(serializers.ModelSerializer):
    consumable_name = serializers.CharField(source="consumable.name", read_only=True)
    unit = serializers.CharField(source="consumable.unit", read_only=True)
    job_number = serializers.CharField(source="job_card.job_number", read_only=True)

    class Meta:
        model = ConsumableUsage
        fields = [
            "id",
            "consumable",
            "consumable_name",
            "unit",
            "job_card",
            "job_number",
            "quantity_used",
            "logged_at",
        ]


class RestockRequestSerializer(serializers.Serializer):
    quantity_added = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )


class LogConsumableUsageRequestSerializer(serializers.Serializer):
    consumable_id = serializers.IntegerField(min_value=1)
    job_card_id = serializers.IntegerField(min_value=1)
    quantity_used = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )


class OfferCampaignSerializer(serializers.ModelSerializer):
    queued_count = serializers.SerializerMethodField()

    class Meta:
        model = OfferCampaign
        fields = [
            "id",
            "title",
            "template_name",
            "message_text",
            "target_audience",
            "status",
            "total_recipients",
            "sent_count",
            "skipped_opt_out_count",
            "queued_count",
            "created_at",
            "dispatched_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "total_recipients",
            "sent_count",
            "skipped_opt_out_count",
            "created_at",
            "dispatched_at",
        ]

    def get_queued_count(self, obj: OfferCampaign) -> int:
        return obj.logs.filter(status=WhatsAppMessageLog.DeliveryStatus.QUEUED).count()


class WhatsAppOptOutRequestSerializer(serializers.Serializer):
    whatsapp_number = serializers.CharField(max_length=15)
    keyword = serializers.CharField(max_length=20, required=False, default="STOP")


class EnquirySerializer(serializers.ModelSerializer):
    converted_job_number = serializers.CharField(
        source="converted_job_card.job_number", read_only=True, default=None
    )

    class Meta:
        model = Enquiry
        fields = [
            "id",
            "customer_name",
            "phone",
            "vehicle_plate",
            "vehicle_class",
            "interested_service",
            "notes",
            "status",
            "follow_up_date",
            "converted_job_card",
            "converted_job_number",
            "created_at",
        ]
        read_only_fields = ["id", "converted_job_card", "created_at"]


class CashbookTransactionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.name", read_only=True, default=None
    )

    class Meta:
        model = CashbookTransaction
        fields = [
            "id",
            "tx_type",
            "account_type",
            "payment_method",
            "category",
            "amount",
            "description",
            "tx_date",
            "employee",
            "employee_name",
            "job_card",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class EstimateSerializer(serializers.ModelSerializer):
    converted_job_number = serializers.CharField(
        source="converted_job_card.job_number", read_only=True, default=None
    )
    service_names = serializers.SerializerMethodField()

    class Meta:
        model = Estimate
        fields = [
            "id",
            "estimate_number",
            "registration_number",
            "owner_name",
            "whatsapp_number",
            "vehicle_class",
            "make_model",
            "service_ids",
            "service_names",
            "subtotal",
            "discount_amount",
            "total_amount",
            "notes",
            "valid_until",
            "status",
            "converted_job_card",
            "converted_job_number",
            "created_at",
        ]

    def get_service_names(self, obj: Estimate) -> list[str]:
        if not obj.service_ids:
            return []
        return list(
            ServiceItem.objects.filter(id__in=obj.service_ids).values_list(
                "name", flat=True
            )
        )


class EstimateCreateRequestSerializer(serializers.Serializer):
    registration_number = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    owner_name = serializers.CharField(max_length=100)
    whatsapp_number = serializers.CharField(max_length=15)
    vehicle_class = serializers.ChoiceField(
        choices=Vehicle.VehicleClass.choices, default=Vehicle.VehicleClass.HATCHBACK
    )
    make_model = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    service_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )
    discount_amount = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    valid_until = serializers.DateField(required=False, allow_null=True)


class EstimateConvertRequestSerializer(serializers.Serializer):
    registration_number = serializers.CharField(max_length=20, required=False, allow_blank=True)
    bay_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    assigned_employee_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    advance_paid = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0.00")
    )


class PickupDropRequestSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(
        source="assigned_driver.name", read_only=True, default=None
    )

    class Meta:
        model = PickupDropRequest
        fields = [
            "id",
            "request_type",
            "status",
            "customer_name",
            "phone",
            "registration_number",
            "address",
            "scheduled_at",
            "assigned_driver",
            "driver_name",
            "job_card",
            "notes",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class WarrantyTrackerSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)
    registration_number = serializers.CharField(
        source="vehicle.registration_number", read_only=True
    )
    owner_name = serializers.CharField(source="vehicle.owner_name", read_only=True)
    whatsapp_number = serializers.CharField(
        source="vehicle.whatsapp_number", read_only=True
    )
    job_number = serializers.CharField(source="job_card.job_number", read_only=True)
    is_active = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()

    class Meta:
        model = WarrantyRecord
        fields = [
            "id",
            "certificate_code",
            "registration_number",
            "owner_name",
            "whatsapp_number",
            "job_number",
            "service_name",
            "product_serial",
            "valid_from",
            "valid_until",
            "is_active",
            "days_remaining",
        ]

    def get_is_active(self, obj: WarrantyRecord) -> bool:
        from django.utils import timezone

        return obj.valid_until >= timezone.localdate()

    def get_days_remaining(self, obj: WarrantyRecord) -> int:
        from django.utils import timezone

        return (obj.valid_until - timezone.localdate()).days
