from decimal import Decimal
from rest_framework import serializers

from .dsa_engine import DetailingStageDAG
from .validators import validate_indian_plate
from .models import (
    AttendanceEditLog,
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
    JobCardService,
    OfferCampaign,
    PayrollRecord,
    PickupDropRequest,
    PushSubscription,
    SalaryAdvance,
    ServiceItem,
    ServicePrice,
    ShopSettings,
    StockMovementLog,
    SuperAdminAttendance,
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


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = [
            "id",
            "name",
            "code",
            "address",
            "phone",
            "is_headquarters",
            "is_active",
            "garage_lat",
            "garage_lng",
            "garage_radius_meters",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class EmployeeSerializer(serializers.ModelSerializer):
    login_username = serializers.CharField(
        source="user.username", read_only=True, default=None
    )
    branch_name = serializers.CharField(
        source="branch.name", read_only=True, default=None
    )

    class Meta:
        model = Employee
        fields = [
            "id",
            "name",
            "phone",
            "branch",
            "branch_name",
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


class JobCardActivityLogSerializer(serializers.ModelSerializer):
    performed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = JobCardActivityLog
        fields = [
            "id",
            "job_card",
            "action",
            "from_status",
            "to_status",
            "summary",
            "performed_by",
            "performed_by_name",
            "created_at",
        ]

    def get_performed_by_name(self, obj: JobCardActivityLog) -> str:
        from .push_services import actor_label

        return actor_label(obj.performed_by)


class JobCardSerializer(serializers.ModelSerializer):
    vehicle_detail = VehicleSerializer(source="vehicle", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)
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
    activity_logs = JobCardActivityLogSerializer(many=True, read_only=True)
    next_detailing_stages = serializers.SerializerMethodField()
    balance_due = serializers.SerializerMethodField()

    class Meta:
        model = JobCard
        fields = [
            "id",
            "branch",
            "branch_name",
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
            "activity_logs",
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
    branch_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    activity_date = serializers.DateField(required=False, allow_null=True)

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


class AttendanceEditLogSerializer(serializers.ModelSerializer):
    edited_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceEditLog
        fields = [
            "id",
            "previous_status",
            "new_status",
            "edit_reason",
            "edited_by",
            "edited_by_name",
            "edited_at",
        ]

    def get_edited_by_name(self, obj: AttendanceEditLog) -> str:
        from .push_services import actor_label

        return actor_label(obj.edited_by)


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name", read_only=True)
    marked_by_name = serializers.SerializerMethodField()
    edit_reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, write_only=True
    )
    edit_logs = AttendanceEditLogSerializer(many=True, read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = [
            "id",
            "branch",
            "employee",
            "employee_name",
            "date",
            "status",
            "notes",
            "marked_by",
            "marked_by_name",
            "marked_at",
            "edit_reason",
            "edit_logs",
        ]
        read_only_fields = ["id", "marked_by", "marked_by_name", "marked_at", "edit_logs"]
        validators = []

    def get_marked_by_name(self, obj: AttendanceRecord) -> str | None:
        if not obj.marked_by:
            return None
        from .push_services import actor_label

        return actor_label(obj.marked_by)


class SuperAdminAttendanceSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)
    gps_status_label = serializers.CharField(
        source="get_gps_status_display", read_only=True
    )

    class Meta:
        model = SuperAdminAttendance
        fields = [
            "id",
            "user",
            "user_name",
            "branch",
            "branch_name",
            "selfie",
            "sha256_hash",
            "dhash",
            "latitude",
            "longitude",
            "distance_meters",
            "gps_status",
            "gps_status_label",
            "server_ist_timestamp",
            "notes",
        ]
        read_only_fields = [
            "id",
            "user",
            "sha256_hash",
            "dhash",
            "distance_meters",
            "gps_status",
            "server_ist_timestamp",
        ]

    def get_user_name(self, obj: SuperAdminAttendance) -> str:
        from .push_services import actor_label

        return actor_label(obj.user)


class PushSubscriptionSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)
    branch_scope_label = serializers.CharField(
        source="get_branch_scope_display", read_only=True
    )

    class Meta:
        model = PushSubscription
        fields = [
            "id",
            "user",
            "user_name",
            "branch",
            "branch_name",
            "branch_scope",
            "branch_scope_label",
            "endpoint",
            "p256dh",
            "auth",
            "device_label",
            "notification_mode",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "user_name",
            "branch",
            "branch_name",
            "branch_scope_label",
            "created_at",
            "updated_at",
        ]

    def get_user_name(self, obj: PushSubscription) -> str:
        from .push_services import actor_label

        return actor_label(obj.user)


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
    item_type_label = serializers.CharField(
        source="get_item_type_display", read_only=True
    )
    default_service_name = serializers.CharField(
        source="default_service.name", read_only=True, default=None
    )
    branch_name = serializers.CharField(
        source="branch.name", read_only=True, default=None
    )

    class Meta:
        model = ConsumableItem
        fields = [
            "id",
            "branch",
            "branch_name",
            "item_type",
            "item_type_label",
            "name",
            "sku",
            "unit",
            "serial_or_batch",
            "can_size",
            "default_service",
            "default_service_name",
            "default_usage_per_job",
            "current_stock",
            "reorder_threshold",
            "cost_per_unit",
            "is_low_stock",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        if (
            instance is not None
            and instance.item_type == ConsumableItem.ItemType.UTENSIL_TOOL
            and "current_stock" in attrs
            and attrs["current_stock"] != instance.current_stock
        ):
            raise serializers.ValidationError(
                {
                    "current_stock": (
                        "Tools & Utensils cannot be edited directly. Use Restock or Report Damaged with a reason."
                    )
                }
            )
        return attrs


class StockMovementLogSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_type = serializers.CharField(source="item.item_type", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    change_type_label = serializers.CharField(
        source="get_change_type_display", read_only=True
    )
    job_number = serializers.CharField(
        source="job_card.job_number", read_only=True, default=None
    )
    vehicle_plate = serializers.CharField(
        source="job_card.vehicle.registration_number", read_only=True, default=None
    )
    performed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = StockMovementLog
        fields = [
            "id",
            "item",
            "item_name",
            "item_type",
            "unit",
            "change_type",
            "change_type_label",
            "quantity_change",
            "balance_after",
            "job_card",
            "job_number",
            "vehicle_plate",
            "activity_date",
            "reason",
            "performed_by",
            "performed_by_name",
            "created_at",
        ]

    def get_performed_by_name(self, obj: StockMovementLog) -> str:
        from .push_services import actor_label

        return actor_label(obj.performed_by)


class ConsumableUsageSerializer(serializers.ModelSerializer):
    consumable_name = serializers.CharField(source="consumable.name", read_only=True)
    unit = serializers.CharField(source="consumable.unit", read_only=True)
    job_number = serializers.CharField(source="job_card.job_number", read_only=True)
    vehicle_plate = serializers.CharField(
        source="job_card.vehicle.registration_number", read_only=True
    )
    performed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ConsumableUsage
        fields = [
            "id",
            "consumable",
            "consumable_name",
            "unit",
            "job_card",
            "job_number",
            "vehicle_plate",
            "quantity_used",
            "activity_date",
            "notes",
            "performed_by_name",
            "logged_at",
        ]

    def get_performed_by_name(self, obj: ConsumableUsage) -> str:
        from .push_services import actor_label

        return actor_label(obj.performed_by)


class RestockRequestSerializer(serializers.Serializer):
    quantity_added = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="Restocked")
    activity_date = serializers.DateField(required=False, allow_null=True)


class OpenCanRequestSerializer(serializers.Serializer):
    job_card_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default="Opened new can / bottle"
    )
    activity_date = serializers.DateField(required=False, allow_null=True)


class ReportDamagedUtensilSerializer(serializers.Serializer):
    quantity_damaged = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    reason = serializers.CharField(max_length=255)
    activity_date = serializers.DateField(required=False, allow_null=True)


class AdjustStockRequestSerializer(serializers.Serializer):
    new_quantity = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.00")
    )
    reason = serializers.CharField(max_length=255)
    activity_date = serializers.DateField(required=False, allow_null=True)


class LogConsumableUsageRequestSerializer(serializers.Serializer):
    consumable_id = serializers.IntegerField(min_value=1)
    job_card_id = serializers.IntegerField(min_value=1)
    quantity_used = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    activity_date = serializers.DateField(required=False, allow_null=True)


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
