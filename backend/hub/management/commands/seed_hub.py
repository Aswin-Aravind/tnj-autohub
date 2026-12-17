from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from hub.models import (
    Bay,
    Branch,
    ConsumableItem,
    Employee,
    ServiceItem,
    ServicePrice,
    ShopSettings,
    UserRoleProfile,
    Vehicle,
)


class Command(BaseCommand):
    help = "Seed T&J AutoHub default settings, 6 flyer services, tiered prices, bays, staff, and consumables."

    @transaction.atomic
    def handle(self, *args, **options):
        hq_branch, _ = Branch.objects.get_or_create(
            code="AYM-HQ",
            defaults={
                "name": "T&J AutoHub — Ayamkudy HQ",
                "address": "Kappela Junction, Ayamkudy",
                "is_headquarters": True,
                "is_active": True,
            },
        )
        ktm_branch, _ = Branch.objects.get_or_create(
            code="KTM-01",
            defaults={
                "name": "T&J AutoHub — Kottayam Franchise",
                "address": "Baker Junction, Kottayam",
                "is_headquarters": False,
                "is_active": True,
            },
        )

        ShopSettings.objects.get_or_create(
            id=1,
            defaults={
                "shop_name": "T&J AutoHub",
                "location": "Kappela Junction, Ayamkudy",
                "loyalty_target_stamps": 5,
                "damage_deduction_cap_percent": Decimal("20.00"),
                "whatsapp_rate_limit_per_min": 30,
            },
        )

        # Flyer services + standard add-ons with tiered pricing by vehicle class
        services_catalog = [
            {
                "code": "full-body-washing",
                "name": "Full Body Washing",
                "category": ServiceItem.Category.EXPRESS_WASH,
                "is_loyalty_stamp_eligible": True,
                "requires_warranty": False,
                "default_warranty_months": 0,
                "description": "Snow foam wash, pressure rinse, wheel arch clean, and microfiber dry.",
                "minutes": 40,
                "commission": Decimal("8.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("450.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("550.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("650.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("750.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("950.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("200.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("350.00"),
                },
            },
            {
                "code": "interior-deep-cleaning",
                "name": "Interior Deep Cleaning",
                "category": ServiceItem.Category.EXPRESS_WASH,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": False,
                "default_warranty_months": 0,
                "description": "Deep vacuuming, upholstery shampoo, dashboard conditioning, and odor sanitization.",
                "minutes": 90,
                "commission": Decimal("10.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("1200.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("1450.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("1700.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("2000.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("2600.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("400.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("700.00"),
                },
            },
            {
                "code": "underbody-coating",
                "name": "Underbody Coating",
                "category": ServiceItem.Category.EXPRESS_WASH,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": True,
                "default_warranty_months": 24,
                "description": "High-pressure chassis degrease and rubberized anti-rust underbody protection.",
                "minutes": 120,
                "commission": Decimal("8.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("2200.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("2600.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("3000.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("3500.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("4200.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("900.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("1500.00"),
                },
            },
            {
                "code": "car-polishing",
                "name": "Car Polishing",
                "category": ServiceItem.Category.STAGED_DETAILING,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": False,
                "default_warranty_months": 0,
                "description": "Clay bar decontamination and multi-stage rotary/DA swirl & scratch correction.",
                "minutes": 240,
                "commission": Decimal("12.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("3500.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("4200.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("4800.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("5500.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("7000.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("1200.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("2200.00"),
                },
            },
            {
                "code": "ceramic-coating",
                "name": "Body Coating (Ceramic)",
                "category": ServiceItem.Category.STAGED_DETAILING,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": True,
                "default_warranty_months": 36,
                "description": "9H/10H ceramic nano-coating with multi-stage prep and IR curing.",
                "minutes": 480,
                "commission": Decimal("12.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("14000.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("16500.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("19000.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("22000.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("28000.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("5500.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("9000.00"),
                },
            },
            {
                "code": "ppf-coating",
                "name": "PPF Coating",
                "category": ServiceItem.Category.STAGED_DETAILING,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": True,
                "default_warranty_months": 60,
                "description": "Self-healing TPU Paint Protection Film installation with edge wrapping.",
                "minutes": 960,
                "commission": Decimal("10.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("42000.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("48000.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("54000.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("62000.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("75000.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("12000.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("22000.00"),
                },
            },
            {
                "code": "engine-bay-degreasing",
                "name": "Engine Bay Degreasing",
                "category": ServiceItem.Category.ADDON,
                "is_loyalty_stamp_eligible": False,
                "requires_warranty": False,
                "default_warranty_months": 0,
                "description": "Safe low-pressure engine bay clean and plastic dressing.",
                "minutes": 30,
                "commission": Decimal("10.00"),
                "prices": {
                    Vehicle.VehicleClass.HATCHBACK: Decimal("400.00"),
                    Vehicle.VehicleClass.SEDAN: Decimal("450.00"),
                    Vehicle.VehicleClass.COMPACT_SUV: Decimal("500.00"),
                    Vehicle.VehicleClass.FULL_SUV: Decimal("600.00"),
                    Vehicle.VehicleClass.LUXURY: Decimal("800.00"),
                    Vehicle.VehicleClass.BIKE: Decimal("250.00"),
                    Vehicle.VehicleClass.SUPERBIKE: Decimal("450.00"),
                },
            },
        ]

        for entry in services_catalog:
            svc, _ = ServiceItem.objects.update_or_create(
                code=entry["code"],
                defaults={
                    "name": entry["name"],
                    "category": entry["category"],
                    "is_loyalty_stamp_eligible": entry["is_loyalty_stamp_eligible"],
                    "requires_warranty": entry["requires_warranty"],
                    "default_warranty_months": entry["default_warranty_months"],
                    "description": entry["description"],
                },
            )
            for v_class, price in entry["prices"].items():
                ServicePrice.objects.update_or_create(
                    service=svc,
                    vehicle_class=v_class,
                    defaults={
                        "price": price,
                        "estimated_minutes": entry["minutes"],
                        "technician_commission_percent": entry["commission"],
                    },
                )

        bays = [
            ("Wash Bay 1", Bay.BayType.WASH, False, False),
            ("Wash Bay 2", Bay.BayType.WASH, True, False),
            ("Detailing Bay 1", Bay.BayType.DETAILING, False, False),
            ("Coating Booth", Bay.BayType.COATING, False, True),
        ]
        for name, b_type, has_lift, has_ir in bays:
            bay_obj, _ = Bay.objects.get_or_create(
                name=name,
                defaults={
                    "branch": hq_branch,
                    "bay_type": b_type,
                    "has_hydraulic_lift": has_lift,
                    "has_ir_curing_lamp": has_ir,
                },
            )
            if bay_obj.branch_id is None:
                bay_obj.branch = hq_branch
                bay_obj.save(update_fields=["branch"])

        employees = [
            ("Arjun Nair", "9847000001", Employee.Role.WASHER, ["WASH", "UNDERBODY"], Decimal("14000.00")),
            ("Bibin Thomas", "9847000002", Employee.Role.DETAILER, ["WASH", "POLISHING", "CERAMIC"], Decimal("20000.00")),
            ("Rahul Krishnan", "9847000003", Employee.Role.PPF_SPECIALIST, ["POLISHING", "CERAMIC", "PPF"], Decimal("26000.00")),
            ("Sajith Menon", "9847000004", Employee.Role.INSPECTOR, ["QC", "WASH", "DETAILING"], Decimal("22000.00")),
        ]
        for name, phone, role, skills, salary in employees:
            emp_obj, _ = Employee.objects.get_or_create(
                phone=phone,
                defaults={
                    "branch": hq_branch,
                    "name": name,
                    "role": role,
                    "skills": skills,
                    "base_monthly_salary": salary,
                },
            )
            if emp_obj.branch_id is None:
                emp_obj.branch = hq_branch
                emp_obj.save(update_fields=["branch"])

        consumables = [
            ("Snow Foam Wash Shampoo", "CHEM-FOAM-01", ConsumableItem.ItemType.CHEMICAL_BULK, "ml", "", Decimal("500.00"), Decimal("15000.00"), Decimal("3000.00"), Decimal("0.35")),
            ("9H Ceramic Coating 50ml Vial", "COAT-CER-9H", ConsumableItem.ItemType.HIGH_VALUE_MEASURED, "bottle", "CER-9H-B01", Decimal("1.00"), Decimal("12.00"), Decimal("4.00"), Decimal("2400.00")),
            ("TPU Self-Healing PPF Roll", "FILM-PPF-60", ConsumableItem.ItemType.HIGH_VALUE_MEASURED, "sqft", "PPF-ROLL-01", Decimal("0.00"), Decimal("320.00"), Decimal("80.00"), Decimal("165.00")),
            ("Rubberized Underbody Coat", "CHEM-UBC-01", ConsumableItem.ItemType.CHEMICAL_BULK, "ml", "", Decimal("1000.00"), Decimal("8000.00"), Decimal("2000.00"), Decimal("0.65")),
            ("Heavy Cut Polishing Pad", "PAD-HC-05", ConsumableItem.ItemType.UTENSIL_TOOL, "pcs", "", Decimal("0.00"), Decimal("14.00"), Decimal("5.00"), Decimal("320.00")),
            ("Plush Microfiber Drying Towel", "TOOL-MF-01", ConsumableItem.ItemType.UTENSIL_TOOL, "pcs", "", Decimal("0.00"), Decimal("25.00"), Decimal("8.00"), Decimal("180.00")),
        ]
        for name, sku, i_type, unit, serial, can_sz, stock, thresh, cost in consumables:
            item_obj, created = ConsumableItem.all_objects.get_or_create(
                sku=sku,
                defaults={
                    "branch": hq_branch,
                    "item_type": i_type,
                    "name": name,
                    "unit": unit,
                    "serial_or_batch": serial,
                    "can_size": can_sz,
                    "current_stock": stock,
                    "reorder_threshold": thresh,
                    "cost_per_unit": cost,
                },
            )
            if not created and item_obj.branch_id is None:
                item_obj.branch = hq_branch
                item_obj.item_type = i_type
                item_obj.serial_or_batch = item_obj.serial_or_batch or serial
                item_obj.can_size = item_obj.can_size or can_sz
                item_obj.save(update_fields=["branch", "item_type", "serial_or_batch", "can_size"])

        sample_vehicles = [
            ("KL07AB1234", "Anand Raj", "9895001122", Vehicle.VehicleClass.COMPACT_SUV, "Hyundai Creta", "White", 4),
            ("KL05CD5678", "Meera Joseph", "9895003344", Vehicle.VehicleClass.HATCHBACK, "Maruti Swift", "Red", 5),
        ]
        for plate, owner, phone, v_class, model, color, stamps in sample_vehicles:
            Vehicle.objects.get_or_create(
                registration_number=plate,
                defaults={
                    "owner_name": owner,
                    "whatsapp_number": phone,
                    "vehicle_class": v_class,
                    "make_model": model,
                    "color": color,
                    "wash_stamps": stamps,
                    "total_visits": stamps,
                },
            )

        # Seed 3 Super Admin accounts + 1 Sample Franchise Owner + Staff login
        User = get_user_model()
        for uname, display_n in [
            ("owner", "Super Admin 1"),
            ("partner2", "Super Admin 2"),
            ("partner3", "Super Admin 3"),
        ]:
            u = User.objects.filter(username=uname).first()
            if u is None:
                u = User.objects.create_superuser(
                    username=uname,
                    email=f"{uname}@tnjautohub.local",
                    password="owner123",
                    first_name=display_n,
                )
            UserRoleProfile.objects.get_or_create(
                user=u,
                defaults={
                    "hierarchy_role": UserRoleProfile.HierarchyRole.SUPER_ADMIN,
                    "branch": None,
                },
            )

        fr_user = User.objects.filter(username="franchise").first()
        if fr_user is None:
            fr_user = User.objects.create_user(
                username="franchise",
                password="branch123",
                first_name="Kottayam Franchise Owner",
                is_staff=True,
                is_superuser=False,
            )
        UserRoleProfile.objects.get_or_create(
            user=fr_user,
            defaults={
                "hierarchy_role": UserRoleProfile.HierarchyRole.FRANCHISE_OWNER,
                "branch": ktm_branch,
            },
        )

        arjun = Employee.objects.filter(phone="9847000001").first()
        staff_user = User.objects.filter(username="staff").first()
        if staff_user is None:
            staff_user = User.objects.create_user(
                username="staff",
                password="staff123",
                first_name="Arjun Nair",
                is_staff=False,
            )
        UserRoleProfile.objects.get_or_create(
            user=staff_user,
            defaults={
                "hierarchy_role": UserRoleProfile.HierarchyRole.EMPLOYEE,
                "branch": hq_branch,
            },
        )
        if arjun and arjun.user is None:
            arjun.user = staff_user
            arjun.save(update_fields=["user"])

        self.stdout.write(self.style.SUCCESS("Seeded T&J AutoHub catalog, bays, staff, consumables, and sample vehicles."))

