from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class ActiveManager(models.Manager):
    """Default manager hiding soft-deleted records from normal app queries."""

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDeleteMixin(models.Model):
    """Soft-delete support so media, bills, and records stay recoverable by Super Admins only."""

    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True
        base_manager_name = "all_objects"

    def soft_delete(self, user=None):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = (
            user if (user and getattr(user, "is_authenticated", False)) else None
        )
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by"])

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by"])


class Branch(models.Model):
    """Studio / Franchise branch allowing add-on branch isolation under Super Admins."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    is_headquarters = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    garage_lat = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    garage_lng = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    garage_radius_meters = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_headquarters", "name"]
        verbose_name_plural = "Branches"

    def __str__(self):
        return f"{self.name} ({self.code})"


class UserRoleProfile(models.Model):
    """3-level access hierarchy: Super Admin (3 owners) -> Franchise Owner (branch) -> Employee."""

    class HierarchyRole(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin (All Branches & Vault)"
        FRANCHISE_OWNER = "FRANCHISE_OWNER", "Franchise Owner (Branch Only)"
        EMPLOYEE = "EMPLOYEE", "Shop Staff / Employee"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_profile",
    )
    hierarchy_role = models.CharField(
        max_length=20,
        choices=HierarchyRole.choices,
        default=HierarchyRole.EMPLOYEE,
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        branch_lbl = self.branch.code if self.branch else "ALL"
        return f"{self.user.username} [{self.hierarchy_role} @ {branch_lbl}]"


class ShopSettings(models.Model):
    """Singleton-style configuration for T&J AutoHub operational policies."""

    shop_name = models.CharField(max_length=120, default="T&J AutoHub")
    location = models.CharField(max_length=200, default="Kappela Junction, Ayamkudy")
    loyalty_target_stamps = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
        help_text="Number of paid washes required before the next base wash is free.",
    )
    damage_deduction_cap_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("20.00"),
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("100.00"))],
        help_text="Maximum percentage of monthly pay deductible for damages in one pay cycle.",
    )
    whatsapp_rate_limit_per_min = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1)],
        help_text="Max outbound WhatsApp broadcast messages per minute.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Shop Settings"
        verbose_name_plural = "Shop Settings"

    def __str__(self):
        return f"{self.shop_name} ({self.location})"


class Vehicle(models.Model):
    """Registered vehicle ledger; 5+1 wash loyalty is strictly locked per vehicle plate."""

    class VehicleClass(models.TextChoices):
        HATCHBACK = "HATCHBACK", "Hatchback"
        SEDAN = "SEDAN", "Sedan"
        COMPACT_SUV = "COMPACT_SUV", "Compact SUV"
        FULL_SUV = "FULL_SUV", "Full SUV / MUV"
        LUXURY = "LUXURY", "Luxury / Exotic"
        BIKE = "BIKE", "Bike / Scooter"
        SUPERBIKE = "SUPERBIKE", "Superbike / Cruiser"

    registration_number = models.CharField(max_length=20, unique=True, db_index=True)
    make_model = models.CharField(max_length=100, blank=True)
    color = models.CharField(max_length=40, blank=True)
    vehicle_class = models.CharField(
        max_length=20, choices=VehicleClass.choices, default=VehicleClass.HATCHBACK
    )
    owner_name = models.CharField(max_length=100)
    whatsapp_number = models.CharField(max_length=15, db_index=True)
    whatsapp_opted_out = models.BooleanField(default=False)
    wash_stamps = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(20)]
    )
    total_visits = models.PositiveIntegerField(default=0)
    last_visit_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.registration_number = (
            self.registration_number.upper().replace(" ", "").replace("-", "")
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.registration_number} ({self.owner_name} - {self.wash_stamps} stamps)"


class ServiceItem(models.Model):
    """Core wash, detailing, and add-on offerings from the T&J AutoHub service menu."""

    class Category(models.TextChoices):
        EXPRESS_WASH = "EXPRESS_WASH", "Express Wash"
        STAGED_DETAILING = "STAGED_DETAILING", "Staged Detailing"
        ADDON = "ADDON", "Add-On"

    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    category = models.CharField(
        max_length=20, choices=Category.choices, default=Category.EXPRESS_WASH
    )
    is_loyalty_stamp_eligible = models.BooleanField(
        default=False,
        help_text="If True, completing this service awards 1 stamp and can be redeemed on the 6th visit.",
    )
    requires_warranty = models.BooleanField(default=False)
    default_warranty_months = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"


class ServicePrice(models.Model):
    """Vehicle-size tiered pricing, duration, and commission percentage per service."""

    service = models.ForeignKey(
        ServiceItem, on_delete=models.CASCADE, related_name="prices"
    )
    vehicle_class = models.CharField(
        max_length=20, choices=Vehicle.VehicleClass.choices
    )
    price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))]
    )
    estimated_minutes = models.PositiveIntegerField(default=45)
    technician_commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("5.00"),
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("100.00"))],
    )

    class Meta:
        unique_together = ("service", "vehicle_class")
        ordering = ["service", "vehicle_class"]

    def __str__(self):
        return f"{self.service.name} [{self.vehicle_class}]: {self.price}"


class Bay(models.Model):
    """Physical wash, detailing, or coating bays with equipment capabilities."""

    class BayType(models.TextChoices):
        WASH = "WASH", "Wash Bay"
        DETAILING = "DETAILING", "Detailing Bay"
        COATING = "COATING", "Coating Booth"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="bays"
    )
    name = models.CharField(max_length=60, unique=True)
    bay_type = models.CharField(
        max_length=20, choices=BayType.choices, default=BayType.WASH
    )
    has_hydraulic_lift = models.BooleanField(default=False)
    has_ir_curing_lamp = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    busy_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["bay_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_bay_type_display()})"


class Employee(models.Model):
    """Shop staff and certified detailers with payroll & commission parameters."""

    class Role(models.TextChoices):
        WASHER = "WASHER", "Wash Technician"
        DETAILER = "DETAILER", "Senior Detailer"
        PPF_SPECIALIST = "PPF_SPECIALIST", "PPF & Ceramic Specialist"
        INSPECTOR = "INSPECTOR", "QC Inspector"
        MANAGER = "MANAGER", "Floor Manager"

    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15, unique=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee_profile",
    )
    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees"
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.WASHER)
    skills = models.JSONField(default=list, blank=True)
    base_monthly_salary = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))]
    )
    default_commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("5.00"),
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("100.00"))],
    )
    paid_leave_quota = models.PositiveSmallIntegerField(default=2)
    upi_id = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    joined_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_role_display()})"


class JobCard(SoftDeleteMixin):
    """Live service order tracking vehicle intake, Kanban workflow, QC, and split-tender billing."""

    class Status(models.TextChoices):
        CHECKED_IN = "CHECKED_IN", "Checked In"
        IN_BAY = "IN_BAY", "In Wash / Detail Bay"
        FINAL_QC = "FINAL_QC", "Final QC"
        READY = "READY", "Ready for Pickup"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    class PaymentStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PARTIAL = "PARTIAL", "Advance / Partial"
        PAID = "PAID", "Paid"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="job_cards"
    )
    job_number = models.CharField(max_length=30, unique=True, db_index=True)
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="job_cards"
    )
    bay = models.ForeignKey(
        Bay, on_delete=models.SET_NULL, null=True, blank=True, related_name="job_cards"
    )
    assigned_employee = models.ForeignKey(
        Employee,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_cards",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.CHECKED_IN, db_index=True
    )
    current_detailing_stage = models.CharField(max_length=40, blank=True)
    intake_notes = models.TextField(blank=True)
    belongings_notes = models.TextField(blank=True)
    belongings_acknowledged = models.BooleanField(default=False)
    qc_passed = models.BooleanField(default=False)
    qc_inspector = models.ForeignKey(
        Employee,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inspected_jobs",
    )
    is_free_loyalty_wash = models.BooleanField(default=False)
    loyalty_stamp_awarded = models.BooleanField(default=False)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    loyalty_discount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    extra_discount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    advance_paid = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    cash_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    upi_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    card_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    payment_status = models.CharField(
        max_length=15, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    estimated_completion_at = models.DateTimeField(null=True, blank=True)
    checked_in_at = models.DateTimeField(default=timezone.now, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-checked_in_at"]

    def __str__(self):
        return f"{self.job_number} - {self.vehicle.registration_number} ({self.status})"


class JobCardService(models.Model):
    """Line items on a JobCard preserving billed price, loyalty discount, and commission snapshot."""

    job_card = models.ForeignKey(
        JobCard, on_delete=models.CASCADE, related_name="line_items"
    )
    service = models.ForeignKey(ServiceItem, on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    commission_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    is_loyalty_free = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.job_card.job_number} - {self.service.name}"


class IntakePhoto(SoftDeleteMixin):
    """Walkaround photo evidence captured before and after service."""

    class PhotoStage(models.TextChoices):
        BEFORE = "BEFORE", "Before Service"
        AFTER = "AFTER", "After Service"

    job_card = models.ForeignKey(
        JobCard, on_delete=models.CASCADE, related_name="photos"
    )
    image = models.FileField(upload_to="intake_photos/%Y/%m/")
    photo_stage = models.CharField(
        max_length=10, choices=PhotoStage.choices, default=PhotoStage.BEFORE
    )
    panel_label = models.CharField(max_length=60)
    notes = models.CharField(max_length=255, blank=True)
    captured_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-captured_at"]

    def __str__(self):
        return f"{self.job_card.job_number} - {self.panel_label}"


class WarrantyRecord(models.Model):
    """Warranty certificates issued for Ceramic Body Coating and PPF Coating jobs."""

    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="warranties"
    )
    job_card = models.ForeignKey(
        JobCard, on_delete=models.CASCADE, related_name="warranties"
    )
    service = models.ForeignKey(ServiceItem, on_delete=models.PROTECT)
    certificate_code = models.CharField(max_length=40, unique=True)
    product_serial = models.CharField(max_length=80, blank=True)
    valid_from = models.DateField()
    valid_until = models.DateField()

    def __str__(self):
        return f"{self.certificate_code} ({self.vehicle.registration_number})"


class AttendanceRecord(models.Model):
    """Daily staff attendance log driving paid/unpaid leave and base salary calculations."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        HALF_DAY = "HALF_DAY", "Half Day"
        PAID_LEAVE = "PAID_LEAVE", "Paid Leave"
        UNPAID_LEAVE = "UNPAID_LEAVE", "Unpaid Leave (LOP)"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="attendance_records"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="attendance_records"
    )
    date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.PRESENT
    )
    notes = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_attendances",
    )
    marked_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        unique_together = ("employee", "date")
        ordering = ["-date"]

    def __str__(self):
        return f"{self.employee.name} - {self.date} ({self.status})"


class AttendanceEditLog(models.Model):
    """Immutable audit log whenever attendance older than 24h is edited."""

    attendance = models.ForeignKey(
        AttendanceRecord, on_delete=models.CASCADE, related_name="edit_logs"
    )
    previous_status = models.CharField(max_length=15)
    new_status = models.CharField(max_length=15)
    edit_reason = models.CharField(max_length=255)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_edits",
    )
    edited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-edited_at"]


class SuperAdminAttendance(SoftDeleteMixin):
    """Tamper-proof live camera selfie attendance for the 3 Super Admins."""

    class GpsStatus(models.TextChoices):
        ON_SITE = "ON_SITE", "On-Site (Inside Garage)"
        OUTSIDE_GARAGE = "OUTSIDE_GARAGE", "Outside Garage Radius"
        GPS_UNAVAILABLE = "GPS_UNAVAILABLE", "GPS Unavailable"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="super_admin_attendances",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="super_admin_attendances",
    )
    selfie = models.FileField(upload_to="attendance_selfies/%Y/%m/")
    sha256_hash = models.CharField(max_length=64, unique=True, db_index=True)
    dhash = models.CharField(max_length=16, db_index=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    distance_meters = models.FloatField(null=True, blank=True)
    gps_status = models.CharField(
        max_length=20, choices=GpsStatus.choices, default=GpsStatus.GPS_UNAVAILABLE
    )
    server_ist_timestamp = models.DateTimeField(db_index=True)
    notes = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-server_ist_timestamp"]

    def __str__(self):
        return f"{self.user.username} @ {self.server_ist_timestamp:%Y-%m-%d %H:%M} ({self.gps_status})"


class SalaryAdvance(models.Model):
    """Mid-month salary draws (khata advances) recovered during monthly payroll."""

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="salary_advances"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="salary_advances"
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("1.00"))]
    )
    reason = models.CharField(max_length=200, blank=True)
    issued_date = models.DateField()
    is_recovered = models.BooleanField(default=False)

    class Meta:
        ordering = ["-issued_date"]

    def __str__(self):
        return f"{self.employee.name} advance {self.amount} on {self.issued_date}"


class DamageIncident(models.Model):
    """Tracks employee-caused damages with owner approval and capped monthly rollover balance."""

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="damage_incidents"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="damage_incidents"
    )
    job_card = models.ForeignKey(
        JobCard, on_delete=models.SET_NULL, null=True, blank=True, related_name="damages"
    )
    description = models.TextField()
    damage_cost = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))]
    )
    remaining_balance = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    incident_date = models.DateField()
    approved_by_owner = models.BooleanField(default=False)
    is_waived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-incident_date"]

    def save(self, *args, **kwargs):
        if self._state.adding and self.remaining_balance == Decimal("0.00"):
            self.remaining_balance = self.damage_cost
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.employee.name}: {self.damage_cost} (left: {self.remaining_balance})"


class PayrollRecord(SoftDeleteMixin):
    """Monthly itemized salary calculation & payout status per employee."""

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="payroll_records"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="payroll_records"
    )
    month = models.DateField(help_text="First day of the payroll month (e.g. 2026-11-01).")
    working_days_in_month = models.PositiveSmallIntegerField(default=26)
    days_worked = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0.0"))
    paid_leaves_taken = models.PositiveSmallIntegerField(default=0)
    unpaid_leaves_taken = models.PositiveSmallIntegerField(default=0)
    base_earned = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    merit_commission = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    advance_deduction = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    damage_deduction = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    net_payout = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    generated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("employee", "month")
        ordering = ["-month", "employee__name"]

    def __str__(self):
        return f"{self.employee.name} - {self.month:%Y-%m}: {self.net_payout}"


class ConsumableItem(SoftDeleteMixin):
    """3-mode inventory: Bulk Chemicals, High-Value Measured (PPF/Ceramic), and Tools & Utensils."""

    class ItemType(models.TextChoices):
        CHEMICAL_BULK = "CHEMICAL_BULK", "Bulk Chemical / Liquid"
        HIGH_VALUE_MEASURED = "HIGH_VALUE_MEASURED", "High-Value Measured (PPF / Ceramic)"
        UTENSIL_TOOL = "UTENSIL_TOOL", "Tools & Utensils"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="consumables"
    )
    item_type = models.CharField(
        max_length=25, choices=ItemType.choices, default=ItemType.CHEMICAL_BULK
    )
    name = models.CharField(max_length=120, unique=True)
    sku = models.CharField(max_length=40, unique=True)
    unit = models.CharField(max_length=20, default="ml")
    serial_or_batch = models.CharField(max_length=80, blank=True)
    can_size = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    default_service = models.ForeignKey(
        ServiceItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="default_consumables",
    )
    default_usage_per_job = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    current_stock = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    reorder_threshold = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("10.00")
    )
    cost_per_unit = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["item_type", "name"]

    @property
    def is_low_stock(self):
        return self.current_stock <= self.reorder_threshold

    def __str__(self):
        return f"{self.name} ({self.current_stock} {self.unit})"


class StockMovementLog(models.Model):
    """Immutable audit trail for every stock addition, job deduction, can open, damage, or adjustment."""

    class ChangeType(models.TextChoices):
        IN = "IN", "Restocked / Added"
        USED = "USED", "Used on Job / Floor"
        DAMAGED = "DAMAGED", "Damaged / Worn Out"
        ADJUSTED = "ADJUSTED", "Super Admin Adjusted"

    item = models.ForeignKey(
        ConsumableItem, on_delete=models.CASCADE, related_name="movements"
    )
    change_type = models.CharField(
        max_length=15, choices=ChangeType.choices, db_index=True
    )
    quantity_change = models.DecimalField(max_digits=10, decimal_places=2)
    balance_after = models.DecimalField(max_digits=10, decimal_places=2)
    job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    activity_date = models.DateField(default=timezone.localdate, db_index=True)
    reason = models.CharField(max_length=255, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-activity_date", "-created_at"]

    def __str__(self):
        return f"[{self.change_type}] {self.item.name} ({self.quantity_change})"


class ConsumableUsage(models.Model):
    """Links consumable depletion directly to a job card for job profitability tracking."""

    consumable = models.ForeignKey(
        ConsumableItem, on_delete=models.CASCADE, related_name="usages"
    )
    job_card = models.ForeignKey(
        JobCard, on_delete=models.CASCADE, related_name="consumable_usages"
    )
    quantity_used = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    activity_date = models.DateField(default=timezone.localdate, db_index=True)
    notes = models.CharField(max_length=255, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="consumable_usages",
    )
    logged_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.job_card.job_number}: {self.quantity_used} {self.consumable.unit} {self.consumable.name}"


class OfferCampaign(models.Model):
    """Promotional WhatsApp broadcast campaigns with cohort segmentation."""

    class Audience(models.TextChoices):
        ALL = "ALL", "All Active Customers"
        LOYALTY_4_PLUS = "LOYALTY_4_PLUS", "Vehicles with 4+ Stamps"
        CHURN_30_DAYS = "CHURN_30_DAYS", "Inactive 30+ Days"
        DETAILING_CLIENTS = "DETAILING_CLIENTS", "Prior Ceramic / PPF Clients"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        QUEUED = "QUEUED", "Queued"
        COMPLETED = "COMPLETED", "Completed"

    title = models.CharField(max_length=120)
    template_name = models.CharField(max_length=80, default="tnj_promo_offer")
    message_text = models.TextField()
    target_audience = models.CharField(
        max_length=25, choices=Audience.choices, default=Audience.ALL
    )
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.DRAFT
    )
    total_recipients = models.PositiveIntegerField(default=0)
    sent_count = models.PositiveIntegerField(default=0)
    skipped_opt_out_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.status})"


class WhatsAppMessageLog(models.Model):
    """Audit log of every outbound WhatsApp notification (invoice, stamp pass, ready alert, offer, payslip)."""

    class MessageType(models.TextChoices):
        INVOICE = "INVOICE", "Invoice & Receipt"
        STAMP_PASS = "STAMP_PASS", "Digital Stamp Pass"
        READY_ALERT = "READY_ALERT", "Ready for Pickup Alert"
        OFFER = "OFFER", "Promotional Offer"
        PAYSLIP = "PAYSLIP", "Employee Payslip"

    class DeliveryStatus(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        SENT = "SENT", "Sent"
        SIMULATED = "SIMULATED", "Simulated (Local Preview)"
        SKIPPED_OPT_OUT = "SKIPPED_OPT_OUT", "Skipped (Opted Out)"
        FAILED = "FAILED", "Failed"

    recipient_phone = models.CharField(max_length=15, db_index=True)
    recipient_name = models.CharField(max_length=100, blank=True)
    message_type = models.CharField(max_length=20, choices=MessageType.choices)
    campaign = models.ForeignKey(
        OfferCampaign,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs",
    )
    job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_logs",
    )
    payload_text = models.TextField()
    status = models.CharField(
        max_length=20, choices=DeliveryStatus.choices, default=DeliveryStatus.QUEUED
    )
    provider_message_id = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.message_type}] {self.recipient_phone} ({self.status})"


class Enquiry(SoftDeleteMixin):
    """Customer inquiry / lead follow-up log before booking a Job Card."""

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        CONTACTED = "CONTACTED", "Contacted"
        CONVERTED = "CONVERTED", "Converted"
        LOST = "LOST", "Lost"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="enquiries"
    )
    customer_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15, db_index=True)
    vehicle_plate = models.CharField(max_length=20, blank=True)
    vehicle_class = models.CharField(
        max_length=20,
        choices=Vehicle.VehicleClass.choices,
        default=Vehicle.VehicleClass.HATCHBACK,
    )
    interested_service = models.CharField(max_length=120)
    notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.NEW, db_index=True
    )
    follow_up_date = models.DateField(null=True, blank=True, db_index=True)
    converted_job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_enquiries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Enquiries"

    def __str__(self):
        return f"{self.customer_name} ({self.interested_service} - {self.status})"


class CashbookTransaction(SoftDeleteMixin):
    """Daily shop income & expense register across Cash, UPI, Card, and Bank."""

    class TxType(models.TextChoices):
        INCOME = "INCOME", "Income"
        EXPENSE = "EXPENSE", "Expense"

    class AccountType(models.TextChoices):
        GENERAL = "GENERAL", "General Shop"
        OWNER = "OWNER", "Owner / Partner"
        STAFF = "STAFF", "Staff"

    class PaymentMethod(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI / GPay"
        CARD = "CARD", "Card"
        BANK = "BANK", "Bank Transfer"

    class Category(models.TextChoices):
        JOB_INCOME = "JOB_INCOME", "Service Income"
        CHEMICAL_PURCHASE = "CHEMICAL_PURCHASE", "Chemicals & Consumables"
        UTILITIES = "UTILITIES", "Electricity & Water"
        RENT = "RENT", "Shop Rent"
        SALARY_PAYOUT = "SALARY_PAYOUT", "Staff Salary / Draw"
        OWNER_DRAW = "OWNER_DRAW", "Owner Withdrawal / Capital"
        MAINTENANCE = "MAINTENANCE", "Equipment Maintenance"
        OTHER = "OTHER", "Other"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="cashbook_transactions"
    )
    tx_type = models.CharField(max_length=10, choices=TxType.choices, db_index=True)
    account_type = models.CharField(
        max_length=10, choices=AccountType.choices, default=AccountType.GENERAL
    )
    payment_method = models.CharField(
        max_length=10, choices=PaymentMethod.choices, default=PaymentMethod.CASH
    )
    category = models.CharField(
        max_length=25, choices=Category.choices, default=Category.OTHER
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    description = models.CharField(max_length=255)
    tx_date = models.DateField(db_index=True)
    employee = models.ForeignKey(
        Employee,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cashbook_entries",
    )
    job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cashbook_entries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-tx_date", "-created_at"]

    def __str__(self):
        return f"[{self.tx_type}] Rs.{self.amount} ({self.payment_method}) - {self.description}"


class Estimate(SoftDeleteMixin):
    """Price quotation for detailing/wash packages convertible into a live JobCard."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SENT = "SENT", "Sent to Customer"
        CONVERTED = "CONVERTED", "Converted to Job"
        EXPIRED = "EXPIRED", "Expired"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="estimates"
    )
    estimate_number = models.CharField(max_length=30, unique=True, db_index=True)
    registration_number = models.CharField(max_length=20, blank=True)
    owner_name = models.CharField(max_length=100)
    whatsapp_number = models.CharField(max_length=15)
    vehicle_class = models.CharField(
        max_length=20,
        choices=Vehicle.VehicleClass.choices,
        default=Vehicle.VehicleClass.HATCHBACK,
    )
    make_model = models.CharField(max_length=100, blank=True)
    service_ids = models.JSONField(default=list)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    discount_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True)
    valid_until = models.DateField()
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.DRAFT
    )
    converted_job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_estimates",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.estimate_number} - {self.owner_name} (Rs.{self.total_amount})"


class PickupDropRequest(SoftDeleteMixin):
    """Door-to-door vehicle pickup and drop-off dispatch tracker."""

    class RequestType(models.TextChoices):
        PICKUP = "PICKUP", "Pickup"
        DROP = "DROP", "Drop"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_TRANSIT = "IN_TRANSIT", "In Transit"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="pickup_drops"
    )
    request_type = models.CharField(
        max_length=10, choices=RequestType.choices, default=RequestType.PICKUP
    )
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.SCHEDULED
    )
    customer_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    registration_number = models.CharField(max_length=20)
    address = models.CharField(max_length=255)
    scheduled_at = models.DateTimeField(db_index=True)
    assigned_driver = models.ForeignKey(
        Employee,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pickup_drops",
    )
    job_card = models.ForeignKey(
        JobCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pickup_drops",
    )
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scheduled_at"]

    def __str__(self):
        return f"[{self.request_type}] {self.registration_number} - {self.status}"


class PushSubscription(models.Model):
    """Browser Web Push subscription for Super Admins & Franchise Owners (multi-device, branch-scoped)."""

    class NotificationMode(models.TextChoices):
        ALL_STAGES = "ALL_STAGES", "All Job Stages & Alerts"
        CHECKIN_BILLING_ALERTS_ONLY = (
            "CHECKIN_BILLING_ALERTS_ONLY",
            "Check-In, Billing & Exception Alerts Only",
        )

    class BranchScope(models.TextChoices):
        HQ_ONLY = "HQ_ONLY", "HQ Activities Only (Default)"
        ALL_BRANCHES = "ALL_BRANCHES", "All Branches (HQ + Franchises)"
        ASSIGNED_BRANCH = "ASSIGNED_BRANCH", "My Assigned Branch Only"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="push_subscriptions",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="push_subscriptions",
    )
    branch_scope = models.CharField(
        max_length=20,
        choices=BranchScope.choices,
        default=BranchScope.HQ_ONLY,
    )
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    device_label = models.CharField(max_length=120, blank=True)
    notification_mode = models.CharField(
        max_length=35,
        choices=NotificationMode.choices,
        default=NotificationMode.ALL_STAGES,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.user.username} - {self.device_label or 'Browser'}"


class JobCardActivityLog(models.Model):
    """Immutable audit timeline inside every Job Card."""

    class Action(models.TextChoices):
        CHECKED_IN = "CHECKED_IN", "Checked In"
        STATUS_CHANGED = "STATUS_CHANGED", "Status / Bay Changed"
        DETAILING_STAGE = "DETAILING_STAGE", "Detailing Stage Updated"
        PAYMENT_SETTLED = "PAYMENT_SETTLED", "Payment / Bill Updated"
        STOCK_USED = "STOCK_USED", "Stock / Material Used"
        PHOTO_ADDED = "PHOTO_ADDED", "Photo Uploaded"
        DAMAGE_LOGGED = "DAMAGE_LOGGED", "Damage Logged"
        EDITED = "EDITED", "Job Card Edited"

    job_card = models.ForeignKey(
        JobCard, on_delete=models.CASCADE, related_name="activity_logs"
    )
    action = models.CharField(max_length=25, choices=Action.choices)
    from_status = models.CharField(max_length=40, blank=True)
    to_status = models.CharField(max_length=40, blank=True)
    summary = models.CharField(max_length=255)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_activity_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.job_card.job_number}: {self.summary}"
