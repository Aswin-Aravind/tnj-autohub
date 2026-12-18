from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from hub.dsa_engine import (
    BayCandidate,
    BaySchedulerMinHeap,
    DetailingStageDAG,
    PlateAutocompleteTrie,
    SlidingWindowRateLimiter,
    plate_trie,
)
from hub.broadcast_services import dispatch_offer_campaign, process_queued_campaign_messages
from hub.models import (
    AttendanceRecord,
    Bay,
    ConsumableItem,
    DamageIncident,
    Employee,
    JobCard,
    OfferCampaign,
    PayrollRecord,
    SalaryAdvance,
    ServiceItem,
    ServicePrice,
    ShopSettings,
    Vehicle,
    WarrantyRecord,
    WhatsAppMessageLog,
)


class DSAEngineTests(TestCase):
    def test_plate_trie_normalization_and_prefix_search(self):
        trie = PlateAutocompleteTrie()
        trie.insert("kl-07 ab 1234", {"registration_number": "KL07AB1234"})
        trie.insert("KL07AC9999", {"registration_number": "KL07AC9999"})
        trie.insert("KL05CD5678", {"registration_number": "KL05CD5678"})

        kl07 = trie.search_prefix("kl-07")
        self.assertEqual([r["registration_number"] for r in kl07], ["KL07AB1234", "KL07AC9999"])
        self.assertEqual(trie.search_prefix("KL05")[0]["registration_number"], "KL05CD5678")
        self.assertEqual(trie.search_prefix("MH01"), [])

    def test_bay_scheduler_min_heap_selects_earliest_and_respects_equipment(self):
        now = datetime(2026, 11, 30, 10, 0, tzinfo=dt_timezone.utc)
        bays = [
            BayCandidate(1, "Wash Bay 1", "WASH", False, False, now + timedelta(minutes=30)),
            BayCandidate(2, "Wash Bay 2", "WASH", True, False, now + timedelta(minutes=45)),
            BayCandidate(3, "Coating Booth", "COATING", False, True, None),
        ]
        # Regular wash picks earliest wash bay (Bay 1 at +30m)
        best_wash = BaySchedulerMinHeap.select_best_bay(bays, now=now, preferred_bay_type="WASH")
        self.assertEqual(best_wash.bay_id, 1)

        # Underbody coating requires hydraulic lift -> must pick Bay 2
        best_lift = BaySchedulerMinHeap.select_best_bay(
            bays, now=now, preferred_bay_type="WASH", requires_lift=True
        )
        self.assertEqual(best_lift.bay_id, 2)

        # Ceramic coating requires IR lamp -> must pick Bay 3
        best_ir = BaySchedulerMinHeap.select_best_bay(
            bays, now=now, preferred_bay_type="COATING", requires_ir_lamp=True
        )
        self.assertEqual(best_ir.bay_id, 3)

    def test_detailing_stage_dag_blocks_skipped_steps(self):
        order = DetailingStageDAG.topological_order()
        self.assertEqual(order[0], "WASH_DECON")
        self.assertEqual(order[-1], "FINAL_QC")

        self.assertTrue(DetailingStageDAG.can_transition("WASH_DECON", "CLAY_PREP"))
        self.assertFalse(DetailingStageDAG.can_transition("WASH_DECON", "COATING_APPLICATION"))
        self.assertTrue(DetailingStageDAG.can_transition("COATING_APPLICATION", "IR_CURING"))

    def test_sliding_window_rate_limiter(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=10.0)
        self.assertTrue(limiter.allow(now=100.0))
        self.assertTrue(limiter.allow(now=102.0))
        self.assertFalse(limiter.allow(now=105.0))
        self.assertEqual(limiter.remaining_quota(now=105.0), 0)
        # After 100.0 expires (> 110.0), 1 slot opens
        self.assertTrue(limiter.allow(now=110.1))


class PhaseTwoAPIFlowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        plate_trie.clear()
        call_command("seed_hub")
        login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        self.wash_svc = ServiceItem.objects.get(code="full-body-washing")
        self.addon_svc = ServiceItem.objects.get(code="engine-bay-degreasing")
        self.ceramic_svc = ServiceItem.objects.get(code="ceramic-coating")
        self.inspector = Employee.objects.filter(role=Employee.Role.INSPECTOR).first()

    def test_health_and_swagger_endpoints(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)

    def test_autocomplete_and_bay_recommendation(self):
        resp = self.client.get("/api/vehicles/autocomplete/?q=kl-07")
        self.assertEqual(resp.status_code, 200)
        results = resp.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["registration_number"], "KL07AB1234")
        self.assertFalse(results[0]["free_wash_eligible"])

        rec = self.client.post(
            "/api/bays/recommend/",
            {"service_ids": [self.ceramic_svc.id]},
            format="json",
        )
        self.assertEqual(rec.status_code, 200)
        self.assertEqual(rec.json()["name"], "Coating Booth")

    def test_sixth_wash_free_with_paid_addon_and_vehicle_lock(self):
        # KL05CD5678 starts with 5 stamps (Hatchback): 6th base wash is FREE, addon still billed!
        res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL05CD5678",
                "owner_name": "Meera Joseph",
                "whatsapp_number": "9895003344",
                "vehicle_class": "HATCHBACK",
                "service_ids": [self.wash_svc.id, self.addon_svc.id],
                "belongings_acknowledged": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertTrue(data["is_free_loyalty_wash"])
        self.assertEqual(Decimal(data["subtotal"]), Decimal("850.00"))
        self.assertEqual(Decimal(data["loyalty_discount"]), Decimal("450.00"))
        self.assertEqual(Decimal(data["total_amount"]), Decimal("400.00"))

        meera_car = Vehicle.objects.get(registration_number="KL05CD5678")
        self.assertEqual(meera_car.wash_stamps, 0)

        # Vehicle-locked rule: second car under same phone does NOT inherit stamps
        res2 = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL05ZZ9999",
                "owner_name": "Meera Joseph",
                "whatsapp_number": "9895003344",
                "vehicle_class": "HATCHBACK",
                "service_ids": [self.wash_svc.id],
            },
            format="json",
        )
        self.assertEqual(res2.status_code, 201)
        self.assertFalse(res2.json()["is_free_loyalty_wash"])
        self.assertEqual(Decimal(res2.json()["total_amount"]), Decimal("450.00"))

        # Split-tender settlement awards 1 stamp to KL05ZZ9999 and logs Invoice + Stamp Pass
        settle = self.client.post(
            f"/api/jobs/{res2.json()['id']}/settle-payment/",
            {"cash_paid": "200.00", "upi_paid": "250.00", "card_paid": "0.00"},
            format="json",
        )
        self.assertEqual(settle.status_code, 200)
        self.assertEqual(settle.json()["payment_status"], "PAID")
        self.assertTrue(settle.json()["loyalty_stamp_awarded"])

        second_car = Vehicle.objects.get(registration_number="KL05ZZ9999")
        self.assertEqual(second_car.wash_stamps, 1)
        self.assertTrue(
            WhatsAppMessageLog.objects.filter(
                job_card_id=res2.json()["id"],
                message_type=WhatsAppMessageLog.MessageType.INVOICE,
            ).exists()
        )
        self.assertTrue(
            WhatsAppMessageLog.objects.filter(
                job_card_id=res2.json()["id"],
                message_type=WhatsAppMessageLog.MessageType.STAMP_PASS,
            ).exists()
        )

    def test_qc_gate_detailing_dag_and_warranty_issuance(self):
        res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07AB1234",
                "owner_name": "Anand Raj",
                "whatsapp_number": "9895001122",
                "vehicle_class": "COMPACT_SUV",
                "service_ids": [self.ceramic_svc.id],
                "assigned_employee_id": self.inspector.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        job_id = res.json()["id"]
        self.assertEqual(res.json()["current_detailing_stage"], "WASH_DECON")

        # Cannot jump detailing DAG stage illegally
        bad_dag = self.client.post(
            f"/api/jobs/{job_id}/detailing-stage/",
            {"target_stage": "COATING_APPLICATION"},
            format="json",
        )
        self.assertEqual(bad_dag.status_code, 400)

        # Valid DAG step
        ok_dag = self.client.post(
            f"/api/jobs/{job_id}/detailing-stage/",
            {"target_stage": "CLAY_PREP"},
            format="json",
        )
        self.assertEqual(ok_dag.status_code, 200)
        self.assertEqual(ok_dag.json()["current_detailing_stage"], "CLAY_PREP")

        # Move to IN_BAY -> FINAL_QC
        self.client.post(f"/api/jobs/{job_id}/transition/", {"target_status": "IN_BAY"}, format="json")
        self.client.post(f"/api/jobs/{job_id}/transition/", {"target_status": "FINAL_QC"}, format="json")

        # QC gate blocks READY without qc_passed=True
        blocked_ready = self.client.post(
            f"/api/jobs/{job_id}/transition/",
            {"target_status": "READY"},
            format="json",
        )
        self.assertEqual(blocked_ready.status_code, 400)

        # Passing QC unlocks READY and logs WhatsApp Ready alert
        ready = self.client.post(
            f"/api/jobs/{job_id}/transition/",
            {"target_status": "READY", "qc_passed": True, "qc_inspector_id": self.inspector.id},
            format="json",
        )
        self.assertEqual(ready.status_code, 200)
        self.assertTrue(
            WhatsAppMessageLog.objects.filter(
                job_card_id=job_id,
                message_type=WhatsAppMessageLog.MessageType.READY_ALERT,
            ).exists()
        )

        # Deliver job -> generates Ceramic WarrantyRecord
        delivered = self.client.post(
            f"/api/jobs/{job_id}/transition/",
            {"target_status": "DELIVERED"},
            format="json",
        )
        self.assertEqual(delivered.status_code, 200)
        self.assertEqual(WarrantyRecord.objects.filter(job_card_id=job_id).count(), 1)

    def test_damage_incident_initializes_remaining_balance(self):
        emp = Employee.objects.first()
        incident = DamageIncident.objects.create(
            employee=emp,
            description="Scratch on door",
            damage_cost=Decimal("5000.00"),
            incident_date="2026-11-29",
        )
        self.assertEqual(incident.remaining_balance, Decimal("5000.00"))


class PhaseThreePayrollAndInventoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        plate_trie.clear()
        call_command("seed_hub")
        login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        self.employee = Employee.objects.create(
            name="Kiran Das",
            phone="9847099999",
            role=Employee.Role.DETAILER,
            base_monthly_salary=Decimal("15000.00"),
            paid_leave_quota=2,
        )

    def test_20_percent_damage_cap_and_multi_month_rollover(self):
        # Unapproved damage must NOT be deducted
        unapproved = DamageIncident.objects.create(
            employee=self.employee,
            description="Unapproved hose tear",
            damage_cost=Decimal("4000.00"),
            incident_date="2026-11-05",
            approved_by_owner=False,
        )
        # Approved 8,000 damage on 15,000 base salary -> max 20% cap = 3,000/month
        approved = DamageIncident.objects.create(
            employee=self.employee,
            description="Buffer burn on clear coat",
            damage_cost=Decimal("8000.00"),
            incident_date="2026-11-10",
            approved_by_owner=False,
        )
        app_res = self.client.post(f"/api/damages/{approved.id}/approve/")
        self.assertEqual(app_res.status_code, 200)
        self.assertTrue(app_res.json()["approved_by_owner"])

        # Month 1 (Nov 2026): deducts 3,000 -> net 12,000, leaves 5,000
        gen1 = self.client.post(
            "/api/payroll/generate/",
            {"year": 2026, "month": 11, "working_days_in_month": 26},
            format="json",
        )
        self.assertEqual(gen1.status_code, 200)
        rec1 = next(r for r in gen1.json() if r["employee"] == self.employee.id)
        self.assertEqual(Decimal(rec1["damage_deduction"]), Decimal("3000.00"))
        self.assertEqual(Decimal(rec1["net_payout"]), Decimal("12000.00"))

        # Mark Nov paid -> remaining_balance drops from 8,000 to 5,000 and logs PAYSLIP
        pay1 = self.client.post(f"/api/payroll/{rec1['id']}/mark-paid/")
        self.assertEqual(pay1.status_code, 200)
        self.assertTrue(pay1.json()["is_paid"])
        approved.refresh_from_db()
        unapproved.refresh_from_db()
        self.assertEqual(approved.remaining_balance, Decimal("5000.00"))
        self.assertEqual(unapproved.remaining_balance, Decimal("4000.00"))
        self.assertTrue(
            WhatsAppMessageLog.objects.filter(
                recipient_phone=self.employee.phone,
                message_type=WhatsAppMessageLog.MessageType.PAYSLIP,
            ).exists()
        )

        # Month 2 (Dec 2026): deducts 3,000 -> leaves 2,000
        gen2 = self.client.post(
            "/api/payroll/generate/",
            {"year": 2026, "month": 12, "working_days_in_month": 26},
            format="json",
        )
        rec2 = next(r for r in gen2.json() if r["employee"] == self.employee.id)
        self.assertEqual(Decimal(rec2["damage_deduction"]), Decimal("3000.00"))
        self.client.post(f"/api/payroll/{rec2['id']}/mark-paid/")
        approved.refresh_from_db()
        self.assertEqual(approved.remaining_balance, Decimal("2000.00"))

        # Month 3 (Jan 2027): deducts remaining 2,000 -> clears balance to 0.00
        gen3 = self.client.post(
            "/api/payroll/generate/",
            {"year": 2027, "month": 1, "working_days_in_month": 26},
            format="json",
        )
        rec3 = next(r for r in gen3.json() if r["employee"] == self.employee.id)
        self.assertEqual(Decimal(rec3["damage_deduction"]), Decimal("2000.00"))
        self.assertEqual(Decimal(rec3["net_payout"]), Decimal("13000.00"))
        self.client.post(f"/api/payroll/{rec3['id']}/mark-paid/")
        approved.refresh_from_db()
        self.assertEqual(approved.remaining_balance, Decimal("0.00"))

    def test_attendance_leaves_advance_and_merit_commission(self):
        # 3 paid leaves when quota is 2 -> 1 converts to unpaid LOP (15000/25 * 24 = 14400)
        for day in ["2026-11-02", "2026-11-03", "2026-11-04"]:
            r = self.client.post(
                "/api/attendance/",
                {"employee": self.employee.id, "date": day, "status": "PAID_LEAVE"},
                format="json",
            )
            self.assertIn(r.status_code, (200, 201))

        # Mid-month salary advance of 2,000
        adv = self.client.post(
            "/api/advances/",
            {
                "employee": self.employee.id,
                "amount": "2000.00",
                "reason": "Medical advance",
                "issued_date": "2026-11-12",
            },
            format="json",
        )
        self.assertEqual(adv.status_code, 201)

        gen = self.client.post(
            "/api/payroll/generate/",
            {"year": 2026, "month": 11, "working_days_in_month": 25},
            format="json",
        )
        rec = next(r for r in gen.json() if r["employee"] == self.employee.id)
        self.assertEqual(rec["paid_leaves_taken"], 3)
        self.assertEqual(rec["unpaid_leaves_taken"], 1)
        self.assertEqual(Decimal(rec["base_earned"]), Decimal("14400.00"))
        self.assertEqual(Decimal(rec["advance_deduction"]), Decimal("2000.00"))
        self.assertEqual(Decimal(rec["net_payout"]), Decimal("12400.00"))

        self.client.post(f"/api/payroll/{rec['id']}/mark-paid/")
        self.assertTrue(SalaryAdvance.objects.get(id=adv.json()["id"]).is_recovered)

    def test_consumables_usage_restock_and_low_stock(self):
        ceramic_vial = ConsumableItem.objects.get(sku="COAT-CER-9H")
        wash_svc = ServiceItem.objects.get(code="full-body-washing")
        job_res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07AB1234",
                "owner_name": "Anand Raj",
                "whatsapp_number": "9895001122",
                "vehicle_class": "COMPACT_SUV",
                "service_ids": [wash_svc.id],
            },
            format="json",
        )
        job_id = job_res.json()["id"]

        # Use 9 bottles (12 -> 3 left, below threshold of 4 -> low stock!)
        use_res = self.client.post(
            "/api/consumables/log-usage/",
            {
                "consumable_id": ceramic_vial.id,
                "job_card_id": job_id,
                "quantity_used": "9.00",
            },
            format="json",
        )
        self.assertEqual(use_res.status_code, 201)

        low = self.client.get("/api/consumables/?low_stock=true").json()
        self.assertTrue(any(c["sku"] == "COAT-CER-9H" for c in low))

        # Requesting more than available (3 left) fails cleanly with 400
        bad_use = self.client.post(
            "/api/consumables/log-usage/",
            {
                "consumable_id": ceramic_vial.id,
                "job_card_id": job_id,
                "quantity_used": "5.00",
            },
            format="json",
        )
        self.assertEqual(bad_use.status_code, 400)

        # Restock +10 -> 13 left
        restock = self.client.post(
            f"/api/consumables/{ceramic_vial.id}/restock/",
            {"quantity_added": "10.00"},
            format="json",
        )
        self.assertEqual(restock.status_code, 200)
        self.assertEqual(Decimal(restock.json()["current_stock"]), Decimal("13.00"))
        self.assertFalse(restock.json()["is_low_stock"])


class PhaseFourBroadcastAndAnalyticsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        plate_trie.clear()
        call_command("seed_hub")
        login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        # Add a third vehicle for cohort & rate-limiter tests
        self.v3 = Vehicle.objects.create(
            registration_number="KL01EF4321",
            owner_name="Deepak Varma",
            whatsapp_number="9895005566",
            vehicle_class=Vehicle.VehicleClass.SEDAN,
            wash_stamps=2,
            last_visit_at=datetime(2026, 9, 1, 10, 0, tzinfo=dt_timezone.utc),
        )

    def test_campaign_audience_preview_opt_out_and_dispatch(self):
        # Opt out Meera's number via STOP webhook
        opt = self.client.post(
            "/api/whatsapp/opt-out/",
            {"whatsapp_number": "9895003344", "keyword": "STOP"},
            format="json",
        )
        self.assertEqual(opt.status_code, 200)
        self.assertTrue(opt.json()["opted_out"])

        preview = self.client.get("/api/campaigns/preview-audience/?audience=ALL").json()
        self.assertEqual(preview["total_matched"], 3)
        self.assertEqual(preview["opted_out_excluded"], 1)
        self.assertEqual(preview["eligible_recipients"], 2)

        camp = self.client.post(
            "/api/campaigns/",
            {
                "title": "Monsoon Underbody Deal",
                "message_text": "Hi {owner_name}, get 20% off underbody coat for {plate} at T&J AutoHub!",
                "target_audience": "ALL",
            },
            format="json",
        )
        self.assertEqual(camp.status_code, 201)
        camp_id = camp.json()["id"]

        disp = self.client.post(f"/api/campaigns/{camp_id}/dispatch/").json()
        self.assertEqual(disp["status"], "COMPLETED")
        self.assertEqual(disp["sent_count"], 2)
        self.assertEqual(disp["skipped_opt_out_count"], 1)

    def test_fifo_queue_and_sliding_window_rate_limiting(self):
        camp = OfferCampaign.objects.create(
            title="Rate Limited Blast",
            message_text="Special offer for {plate}",
            target_audience=OfferCampaign.Audience.ALL,
        )
        # Strict window: max 1 message per minute -> 1 sent, 2 queued
        strict_limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60.0)
        updated = dispatch_offer_campaign(campaign_id=camp.id, rate_limiter=strict_limiter)
        self.assertEqual(updated.status, OfferCampaign.Status.QUEUED)
        self.assertEqual(updated.sent_count, 1)
        self.assertEqual(
            WhatsAppMessageLog.objects.filter(
                campaign=camp, status=WhatsAppMessageLog.DeliveryStatus.QUEUED
            ).count(),
            2,
        )

        # Next batch with fresh window delivers the remaining 2 queued messages
        fresh_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60.0)
        finished = process_queued_campaign_messages(
            campaign_id=camp.id, rate_limiter=fresh_limiter
        )
        self.assertEqual(finished.status, OfferCampaign.Status.COMPLETED)
        self.assertEqual(finished.sent_count, 3)

    def test_executive_analytics_payload(self):
        wash_svc = ServiceItem.objects.get(code="full-body-washing")
        ceramic_svc = ServiceItem.objects.get(code="ceramic-coating")
        emp = Employee.objects.first()

        # Paid wash job
        j1 = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL01EF4321",
                "owner_name": "Deepak Varma",
                "whatsapp_number": "9895005566",
                "vehicle_class": "SEDAN",
                "service_ids": [wash_svc.id],
                "assigned_employee_id": emp.id,
            },
            format="json",
        ).json()
        self.client.post(
            f"/api/jobs/{j1['id']}/settle-payment/",
            {"upi_paid": "550.00"},
            format="json",
        )

        # Paid ceramic job
        j2 = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07AB1234",
                "owner_name": "Anand Raj",
                "whatsapp_number": "9895001122",
                "vehicle_class": "COMPACT_SUV",
                "service_ids": [ceramic_svc.id],
                "assigned_employee_id": emp.id,
            },
            format="json",
        ).json()
        self.client.post(
            f"/api/jobs/{j2['id']}/settle-payment/",
            {"card_paid": "19000.00"},
            format="json",
        )

        analytics = self.client.get("/api/analytics/executive/").json()
        self.assertEqual(Decimal(analytics["revenue"]["express_wash_revenue"]), Decimal("550.00"))
        self.assertEqual(Decimal(analytics["revenue"]["staged_detailing_revenue"]), Decimal("19000.00"))
        self.assertEqual(Decimal(analytics["revenue"]["upi_total"]), Decimal("550.00"))
        self.assertEqual(Decimal(analytics["revenue"]["card_total"]), Decimal("19000.00"))
        self.assertEqual(analytics["loyalty"]["vehicles_at_4_stamps"], 1)
        self.assertEqual(analytics["loyalty"]["vehicles_ready_for_free_wash"], 1)


class PhaseFiveOperationsAndCashbookTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        plate_trie.clear()
        call_command("seed_hub")
        login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        self.ceramic_svc = ServiceItem.objects.get(code="ceramic-coating")
        self.wash_svc = ServiceItem.objects.get(code="full-body-washing")

    def test_estimate_creation_and_conversion_to_job_card(self):
        est_res = self.client.post(
            "/api/estimates/",
            {
                "owner_name": "Nithin Paul",
                "whatsapp_number": "9895007788",
                "vehicle_class": "SEDAN",
                "make_model": "Honda City",
                "service_ids": [self.ceramic_svc.id],
                "discount_amount": "1500.00",
                "notes": "Quoted 3-year ceramic",
            },
            format="json",
        )
        self.assertEqual(est_res.status_code, 201)
        est_data = est_res.json()
        self.assertEqual(Decimal(est_data["subtotal"]), Decimal("16500.00"))
        self.assertEqual(Decimal(est_data["total_amount"]), Decimal("15000.00"))

        conv_res = self.client.post(
            f"/api/estimates/{est_data['id']}/convert/",
            {"registration_number": "KL07XY1111", "advance_paid": "5000.00"},
            format="json",
        )
        self.assertEqual(conv_res.status_code, 201)
        self.assertEqual(Decimal(conv_res.json()["total_amount"]), Decimal("15000.00"))
        self.assertEqual(conv_res.json()["payment_status"], "PARTIAL")

        # Converting a second time is blocked
        again = self.client.post(
            f"/api/estimates/{est_data['id']}/convert/",
            {"registration_number": "KL07XY1111"},
            format="json",
        )
        self.assertEqual(again.status_code, 400)

    def test_cashbook_combines_job_collections_and_shop_expenses(self):
        job_res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07AB1234",
                "owner_name": "Anand Raj",
                "whatsapp_number": "9895001122",
                "vehicle_class": "COMPACT_SUV",
                "service_ids": [self.wash_svc.id],
            },
            format="json",
        )
        self.client.post(
            f"/api/jobs/{job_res.json()['id']}/settle-payment/",
            {"cash_paid": "250.00", "upi_paid": "400.00"},
            format="json",
        )

        # Record a Rs.100 cash expense & Rs.500 manual UPI income
        self.client.post(
            "/api/cashbook/",
            {
                "tx_type": "EXPENSE",
                "account_type": "GENERAL",
                "payment_method": "CASH",
                "category": "UTILITIES",
                "amount": "100.00",
                "description": "Tea & supplies",
                "tx_date": "2026-11-30",
            },
            format="json",
        )
        self.client.post(
            "/api/cashbook/",
            {
                "tx_type": "INCOME",
                "account_type": "OWNER",
                "payment_method": "UPI",
                "category": "OTHER",
                "amount": "500.00",
                "description": "Accessories sale",
                "tx_date": "2026-11-30",
            },
            format="json",
        )

        summary = self.client.get("/api/cashbook/summary/").json()
        self.assertEqual(Decimal(summary["cash_balance"]), Decimal("150.00"))
        self.assertEqual(Decimal(summary["upi_balance"]), Decimal("900.00"))
        self.assertEqual(Decimal(summary["total_expense"]), Decimal("100.00"))
        self.assertEqual(Decimal(summary["available_balance"]), Decimal("1050.00"))

    def test_enquiries_pickups_and_home_dashboard(self):
        enq = self.client.post(
            "/api/enquiries/",
            {
                "customer_name": "Vishnu",
                "phone": "9895008899",
                "vehicle_plate": "KL07AA2222",
                "interested_service": "PPF Coating",
            },
            format="json",
        )
        self.assertEqual(enq.status_code, 201)

        pick = self.client.post(
            "/api/pickups/",
            {
                "request_type": "PICKUP",
                "customer_name": "Anand Raj",
                "phone": "9895001122",
                "registration_number": "KL07AB1234",
                "address": "Kappela Junction",
                "scheduled_at": "2026-11-30T14:00:00+05:30",
            },
            format="json",
        )
        self.assertEqual(pick.status_code, 201)

        home = self.client.get("/api/dashboard/home/").json()
        self.assertEqual(home["open_enquiries"], 1)
        self.assertEqual(home["pending_pickups"], 1)

        comp = self.client.post(f"/api/pickups/{pick.json()['id']}/complete/")
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["status"], "COMPLETED")

    def test_single_url_spa_serves_frontend_and_logo(self):
        root_res = self.client.get("/")
        self.assertEqual(root_res.status_code, 200)
        logo_res = self.client.get("/logo.png")
        self.assertEqual(logo_res.status_code, 200)
        self.assertEqual(self.client.get("/api/health/").status_code, 200)


class AuthAndRoleAuthorizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        plate_trie.clear()
        call_command("seed_hub")

    def test_unauthenticated_requests_rejected_while_health_public(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)
        self.assertEqual(self.client.get("/api/jobs/").status_code, 401)
        self.assertEqual(self.client.get("/api/payroll/").status_code, 401)

    def test_unique_jwt_tokens_per_login_and_phone_login(self):
        l1 = self.client.post(
            "/api/auth/login/",
            {"username": "staff", "password": "staff123"},
            format="json",
        )
        l2 = self.client.post(
            "/api/auth/login/",
            {"username": "9847000001", "password": "staff123"},
            format="json",
        )
        self.assertEqual(l1.status_code, 200)
        self.assertEqual(l2.status_code, 200)
        self.assertNotEqual(l1.json()["token_id"], l2.json()["token_id"])
        self.assertNotEqual(l1.json()["access"], l2.json()["access"])
        self.assertEqual(l2.json()["user"]["role"], "STAFF")

    def test_staff_allowed_shop_floor_but_blocked_from_owner_modules(self):
        login = self.client.post(
            "/api/auth/login/",
            {"username": "staff", "password": "staff123"},
            format="json",
        ).json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login['access']}")

        # Staff CAN use shop-floor endpoints
        self.assertEqual(self.client.get("/api/dashboard/home/").status_code, 200)
        self.assertEqual(self.client.get("/api/services/").status_code, 200)
        self.assertEqual(self.client.get("/api/bays/").status_code, 200)
        self.assertEqual(self.client.get("/api/jobs/").status_code, 200)

        # Staff CANNOT see employee salaries on /api/employees/
        emps = self.client.get("/api/employees/").json()
        self.assertTrue(len(emps) > 0)
        self.assertNotIn("base_monthly_salary", emps[0])

        # Staff CANNOT access Owner modules or Super Admin master stock writes
        for owner_url in [
            "/api/payroll/",
            "/api/damages/",
            "/api/cashbook/summary/",
            "/api/campaigns/",
            "/api/analytics/executive/",
            "/api/estimates/",
            "/api/enquiries/",
            "/api/pickups/",
            "/api/warranties/",
            "/api/super-admin-attendance/",
            "/api/push/subscriptions/",
            "/api/records/archive/",
        ]:
            self.assertEqual(
                self.client.get(owner_url).status_code,
                403,
                f"Expected 403 for staff on {owner_url}",
            )
        self.assertEqual(self.client.get("/api/consumables/").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/consumables/",
                {"name": "Illegal", "sku": "NO-STAFF-1", "unit": "ml"},
                format="json",
            ).status_code,
            403,
        )

    def test_owner_can_create_employee_login_and_access_all_modules(self):
        owner_login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        ).json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_login['access']}")

        self.assertEqual(self.client.get("/api/analytics/executive/").status_code, 200)
        bibin = Employee.objects.get(phone="9847000002")
        create_res = self.client.post(
            "/api/auth/create-account/",
            {"employee_id": bibin.id, "username": "bibin", "password": "pin9988"},
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)

        anon = APIClient()
        bibin_login = anon.post(
            "/api/auth/login/",
            {"username": "bibin", "password": "pin9988"},
            format="json",
        )
        self.assertEqual(bibin_login.status_code, 200)
        self.assertEqual(bibin_login.json()["user"]["role"], "STAFF")

    def test_strict_indian_plate_validation_and_before_after_photos(self):
        staff_login = self.client.post(
            "/api/auth/login/",
            {"username": "staff", "password": "staff123"},
            format="json",
        ).json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_login['access']}")
        svc = ServiceItem.objects.first()

        # Reject spaces, hyphens, commas, colons, invalid state codes, and 0000
        for bad_plate in [
            "KL 07 AB 1234",
            "KL-07-AB-1234",
            "KL07,AB:1234",
            "XX07AB1234",
            "KL00AB1234",
            "KL07AB0000",
            "KL07AB12",
        ]:
            bad_res = self.client.post(
                "/api/jobs/",
                {
                    "registration_number": bad_plate,
                    "owner_name": "Test Owner",
                    "whatsapp_number": "9895001199",
                    "vehicle_class": "HATCHBACK",
                    "service_ids": [svc.id],
                },
                format="json",
            )
            self.assertEqual(
                bad_res.status_code,
                400,
                f"Expected 400 for invalid plate '{bad_plate}'",
            )

        # Accept Standard State, Delhi single-digit RTO, and BH National plates
        created_job_id = None
        for good_plate in ["KL07PQ4321", "DL1CAB1234", "23BH1234AB"]:
            good_res = self.client.post(
                "/api/jobs/",
                {
                    "registration_number": good_plate,
                    "owner_name": "Valid Owner",
                    "whatsapp_number": "9895002299",
                    "vehicle_class": "HATCHBACK",
                    "service_ids": [svc.id],
                },
                format="json",
            )
            self.assertEqual(
                good_res.status_code,
                201,
                f"Expected 201 for valid plate '{good_plate}', got {good_res.data}",
            )
            created_job_id = good_res.json()["id"]

        # Upload BEFORE and AFTER photos and verify stage tagging + media serving + delete
        img_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
            b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        before_res = self.client.post(
            f"/api/jobs/{created_job_id}/photos/",
            {
                "image": SimpleUploadedFile("before.png", img_bytes, content_type="image/png"),
                "photo_stage": "BEFORE",
                "panel_label": "Front & Bumper",
                "notes": "Dust before wash",
            },
            format="multipart",
        )
        self.assertEqual(before_res.status_code, 201)
        self.assertEqual(before_res.json()["photo_stage"], "BEFORE")

        after_res = self.client.post(
            f"/api/jobs/{created_job_id}/photos/",
            {
                "image": SimpleUploadedFile("after.png", img_bytes, content_type="image/png"),
                "photo_stage": "AFTER",
                "panel_label": "Front & Bumper",
                "notes": "Gloss restored",
            },
            format="multipart",
        )
        self.assertEqual(after_res.status_code, 201)
        self.assertEqual(after_res.json()["photo_stage"], "AFTER")

        # Verify uploaded media URL is reachable even with DEBUG=False
        image_url = before_res.json()["image"]
        with override_settings(DEBUG=False):
            media_res = self.client.get(image_url)
            self.assertEqual(media_res.status_code, 200)
            media_res.close()

        # Clean up uploaded test files via delete endpoint
        del1 = self.client.delete(
            f"/api/jobs/{created_job_id}/photos/{before_res.json()['id']}/"
        )
        del2 = self.client.delete(
            f"/api/jobs/{created_job_id}/photos/{after_res.json()['id']}/"
        )
        self.assertEqual(del1.status_code, 204)
        self.assertEqual(del2.status_code, 204)

    def test_vehicle_catalog_classification_and_bike_pricing(self):
        staff_login = self.client.post(
            "/api/auth/login/",
            {"username": "staff", "password": "staff123"},
            format="json",
        ).json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_login['access']}")

        cat_res = self.client.get("/api/vehicles/catalog/")
        self.assertEqual(cat_res.status_code, 200)
        self.assertGreaterEqual(cat_res.json()["brand_count"], 50)

        car_only = self.client.get("/api/vehicles/catalog/?type=CAR")
        bike_only = self.client.get("/api/vehicles/catalog/?type=BIKE")
        self.assertTrue(all(b["vehicle_type"] == "CAR" for b in car_only.json()["brands"]))
        self.assertTrue(all(b["vehicle_type"] == "BIKE" for b in bike_only.json()["brands"]))

        expected_classifications = [
            ("Maruti Suzuki", "Swift", "HATCHBACK"),
            ("Honda", "City", "SEDAN"),
            ("Hyundai", "Creta", "COMPACT_SUV"),
            ("Toyota", "Fortuner", "FULL_SUV"),
            ("BMW", "X5", "LUXURY"),
            ("Royal Enfield", "Classic 350", "BIKE"),
            ("Ducati", "Panigale V4", "SUPERBIKE"),
        ]
        for brand, model, expected_cls in expected_classifications:
            cls_res = self.client.get(
                f"/api/vehicles/classify/?brand={brand}&model={model}&fetch_live=0"
            )
            self.assertEqual(cls_res.status_code, 200)
            self.assertEqual(
                cls_res.json()["vehicle_class"],
                expected_cls,
                f"Expected {expected_cls} for {brand} {model}",
            )

        # Verify manual override + Bike tiered pricing check-in works end-to-end
        wash_svc = ServiceItem.objects.get(code="full-body-washing")
        bike_job = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07RE0350",
                "owner_name": "Arjun Bike",
                "whatsapp_number": "9895007788",
                "vehicle_class": "BIKE",
                "make_model": "Royal Enfield Classic 350",
                "service_ids": [wash_svc.id],
            },
            format="json",
        )
        self.assertEqual(bike_job.status_code, 201)
        self.assertEqual(Decimal(bike_job.json()["total_amount"]), Decimal("200.00"))

    def test_three_mode_stock_deductions_and_low_stock_alert(self):
        from hub.models import StockMovementLog

        staff_token = self.client.post(
            "/api/auth/login/",
            {"username": "staff", "password": "staff123"},
            format="json",
        ).json()["access"]
        owner_token = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        ).json()["access"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token}")
        wash_svc = ServiceItem.objects.get(code="full-body-washing")
        job_res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07ST1122",
                "owner_name": "Stock Test",
                "whatsapp_number": "9895005544",
                "vehicle_class": "HATCHBACK",
                "service_ids": [wash_svc.id],
            },
            format="json",
        )
        self.assertEqual(job_res.status_code, 201)
        job_id = job_res.json()["id"]

        # Deduct bulk chemical down to threshold -> triggers is_low_stock & logs movement
        shampoo = ConsumableItem.objects.get(sku="CHEM-FOAM-01")
        usage_res = self.client.post(
            "/api/consumables/log-usage/",
            {
                "consumable_id": shampoo.id,
                "job_card_id": job_id,
                "quantity_used": "12500.00",
                "notes": "Bulk foam usage",
            },
            format="json",
        )
        self.assertEqual(usage_res.status_code, 201)
        shampoo.refresh_from_db()
        self.assertTrue(shampoo.is_low_stock)
        self.assertEqual(
            StockMovementLog.objects.filter(item=shampoo, change_type="USED").count(), 1
        )

        # Opened New Can quick deduction (500 ml)
        can_res = self.client.post(
            f"/api/consumables/{shampoo.id}/open-can/",
            {"job_card_id": job_id},
            format="json",
        )
        self.assertEqual(can_res.status_code, 201)
        shampoo.refresh_from_db()
        self.assertEqual(shampoo.current_stock, Decimal("2000.00"))

        # Home dashboard reflects low stock count
        dash = self.client.get("/api/dashboard/home/").json()
        self.assertGreaterEqual(dash["low_stock_items"], 1)

        # UTENSIL_TOOL requires mandatory reason on damaged report; Staff cannot restock/edit count
        pad = ConsumableItem.objects.get(sku="PAD-HC-05")
        bad_dmg = self.client.post(
            f"/api/consumables/{pad.id}/report-damaged/",
            {"quantity_damaged": "2.00", "reason": "   "},
            format="json",
        )
        self.assertEqual(bad_dmg.status_code, 400)

        ok_dmg = self.client.post(
            f"/api/consumables/{pad.id}/report-damaged/",
            {"quantity_damaged": "2.00", "reason": "Backing plate velcro torn"},
            format="json",
        )
        self.assertEqual(ok_dmg.status_code, 201)
        pad.refresh_from_db()
        self.assertEqual(pad.current_stock, Decimal("12.00"))

        # Direct PATCH to utensil count is blocked even for Super Admin
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_token}")
        direct_patch = self.client.patch(
            f"/api/consumables/{pad.id}/",
            {"current_stock": "99.00"},
            format="json",
        )
        self.assertEqual(direct_patch.status_code, 400)

    @override_settings(
        GARAGE_LAT=9.671700,
        GARAGE_LNG=76.533800,
        GARAGE_RADIUS_METERS=150.0,
        GARAGE_STRICT_GPS=False,
    )
    def test_tamper_proof_attendance_hashes_watermark_and_gps(self):
        from io import BytesIO
        from PIL import Image, ImageDraw
        from hub.models import AttendanceEditLog, SuperAdminAttendance

        owner_token = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        ).json()["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_token}")

        # 1. Employee attendance >24h requires audit edit_reason
        emp = Employee.objects.first()
        old_date = (datetime.now(dt_timezone.utc).date() - timedelta(days=3)).isoformat()
        rec = AttendanceRecord.objects.create(
            employee=emp, date=old_date, status=AttendanceRecord.Status.PRESENT
        )
        no_reason = self.client.post(
            "/api/attendance/",
            {"employee": emp.id, "date": old_date, "status": "UNPAID_LEAVE"},
            format="json",
        )
        self.assertEqual(no_reason.status_code, 400)

        with_reason = self.client.post(
            "/api/attendance/",
            {
                "employee": emp.id,
                "date": old_date,
                "status": "UNPAID_LEAVE",
                "edit_reason": "Supervisor correction after shift log",
            },
            format="json",
        )
        self.assertEqual(with_reason.status_code, 200)
        self.assertEqual(AttendanceEditLog.objects.filter(attendance=rec).count(), 1)

        # 2. Super Admin selfie: create two genuinely distinct gradient/pattern images
        def make_pattern_bytes(seed_offset: int, crop: bool = False) -> bytes:
            im = Image.new("RGB", (220, 220))
            draw = ImageDraw.Draw(im)
            for y in range(0, 220, 10):
                for x in range(0, 220, 10):
                    r = (x * 3 + seed_offset * 47) % 255
                    g = (y * 5 + seed_offset * 83) % 255
                    b = ((x + y) * 2 + seed_offset * 29) % 255
                    draw.rectangle([x, y, x + 10, y + 10], fill=(r, g, b))
            if crop:
                im = im.crop((4, 4, 216, 216)).resize((220, 220))
            buf = BytesIO()
            im.save(buf, format="PNG")
            return buf.getvalue()

        img1 = make_pattern_bytes(1, crop=False)
        res1 = self.client.post(
            "/api/super-admin-attendance/",
            {
                "selfie": SimpleUploadedFile("s1.png", img1, content_type="image/png"),
                "latitude": "9.671700",
                "longitude": "76.533800",
            },
            format="multipart",
        )
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(res1.json()["gps_status"], "ON_SITE")

        # Exact duplicate rejected
        dup1 = self.client.post(
            "/api/super-admin-attendance/",
            {
                "selfie": SimpleUploadedFile("s1_copy.png", img1, content_type="image/png"),
                "latitude": "9.671700",
                "longitude": "76.533800",
            },
            format="multipart",
        )
        self.assertEqual(dup1.status_code, 400)

        # Near-identical / slightly cropped version rejected via dHash
        img1_cropped = make_pattern_bytes(1, crop=True)
        dup_crop = self.client.post(
            "/api/super-admin-attendance/",
            {
                "selfie": SimpleUploadedFile("s1_crop.png", img1_cropped, content_type="image/png"),
                "latitude": "9.671700",
                "longitude": "76.533800",
            },
            format="multipart",
        )
        self.assertEqual(dup_crop.status_code, 400)

        # Distinct photo far outside garage radius flagged OUTSIDE_GARAGE
        img2 = make_pattern_bytes(9, crop=False)
        res2 = self.client.post(
            "/api/super-admin-attendance/",
            {
                "selfie": SimpleUploadedFile("s2.png", img2, content_type="image/png"),
                "latitude": "9.850000",
                "longitude": "76.533800",
            },
            format="multipart",
        )
        self.assertEqual(res2.status_code, 201)
        self.assertEqual(res2.json()["gps_status"], "OUTSIDE_GARAGE")
        self.assertGreater(res2.json()["distance_meters"], 150)

        # Clean up generated selfie files
        for att in SuperAdminAttendance.all_objects.all():
            if att.selfie:
                att.selfie.delete(save=False)

    @override_settings(VAPID_ADMIN_EMAIL="mailto:test@tnjautohub.local")
    def test_push_subscription_activity_log_branch_and_soft_delete(self):
        from hub.models import Branch, JobCardActivityLog, PushSubscription
        from hub.push_services import _get_eligible_subscriptions

        owner_token = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        ).json()["access"]
        franchise_token = self.client.post(
            "/api/auth/login/",
            {"username": "franchise", "password": "branch123"},
            format="json",
        ).json()["access"]

        hq = Branch.objects.get(code="AYM-HQ")
        ktm = Branch.objects.get(code="KTM-01")

        # 1. Super Admin can register multiple devices; defaults to HQ_ONLY
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_token}")
        sub_res = self.client.post(
            "/api/push/subscriptions/",
            {
                "endpoint": "https://fcm.googleapis.com/fcm/send/demo-device-1",
                "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7Dk=",
                "auth": "tBHItJI5svbpez7KI4CCXg==",
                "device_label": "Partner Phone",
                "notification_mode": "ALL_STAGES",
            },
            format="json",
        )
        self.assertEqual(sub_res.status_code, 201)
        sub_id = sub_res.json()["id"]
        self.assertEqual(sub_res.json()["branch_scope"], "HQ_ONLY")

        # Multi-device support: second device on Desktop
        sub2_res = self.client.post(
            "/api/push/subscriptions/",
            {
                "endpoint": "https://fcm.googleapis.com/fcm/send/demo-device-desktop",
                "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7Dk=",
                "auth": "tBHItJI5svbpez7KI4CCXg==",
                "device_label": "Partner Laptop",
                "notification_mode": "ALL_STAGES",
                "branch_scope": "ALL_BRANCHES",
            },
            format="json",
        )
        self.assertEqual(sub2_res.status_code, 201)
        self.assertEqual(sub2_res.json()["branch_scope"], "ALL_BRANCHES")
        self.assertEqual(PushSubscription.objects.count(), 2)
        self.assertEqual(self.client.get("/api/push/subscriptions/").status_code, 200)
        self.assertEqual(self.client.post("/api/push/test/").status_code, 200)

        # 2. JobCard Activity Timeline & Soft Delete -> Restore
        wash_svc = ServiceItem.objects.get(code="full-body-washing")
        job_res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL07AC4455",
                "owner_name": "Timeline Owner",
                "whatsapp_number": "9895006655",
                "vehicle_class": "HATCHBACK",
                "service_ids": [wash_svc.id],
                "branch_id": hq.id,
            },
            format="json",
        )
        self.assertEqual(job_res.status_code, 201)
        job_id = job_res.json()["id"]
        self.assertEqual(
            JobCardActivityLog.objects.filter(job_card_id=job_id, action="CHECKED_IN").count(),
            1,
        )

        # Soft-delete the job card as Owner -> hidden from active list
        del_res = self.client.delete(f"/api/jobs/{job_id}/")
        self.assertEqual(del_res.status_code, 204)
        self.assertEqual(self.client.get(f"/api/jobs/{job_id}/").status_code, 404)

        # 3. Franchise Owner gets notifications locked to KTM-01 ONLY, and cannot access HQ or Vault
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {franchise_token}")
        fr_sub = self.client.post(
            "/api/push/subscriptions/",
            {
                "endpoint": "https://fcm.googleapis.com/fcm/send/ktm-owner-phone",
                "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7Dk=",
                "auth": "tBHItJI5svbpez7KI4CCXg==",
                "device_label": "KTM Franchise Phone",
                "notification_mode": "ALL_STAGES",
                "branch_scope": "ALL_BRANCHES",
            },
            format="json",
        )
        self.assertEqual(fr_sub.status_code, 201)
        # Backend enforces ASSIGNED_BRANCH (ignores spoofed ALL_BRANCHES)
        self.assertEqual(fr_sub.json()["branch_scope"], "ASSIGNED_BRANCH")
        self.assertEqual(fr_sub.json()["branch"], ktm.id)

        # Verify branch push routing:
        # HQ event reaches BOTH Super Admin devices (HQ_ONLY & ALL_BRANCHES), NOT Franchise Owner
        hq_targets = {
            s["endpoint"]
            for s in _get_eligible_subscriptions(is_alert_or_billing=True, branch_id=hq.id)
        }
        self.assertIn("https://fcm.googleapis.com/fcm/send/demo-device-1", hq_targets)
        self.assertIn("https://fcm.googleapis.com/fcm/send/demo-device-desktop", hq_targets)
        self.assertNotIn("https://fcm.googleapis.com/fcm/send/ktm-owner-phone", hq_targets)

        # KTM Franchise event reaches ALL_BRANCHES Super Admin + KTM Franchise Owner, NOT HQ_ONLY Super Admin
        ktm_targets = {
            s["endpoint"]
            for s in _get_eligible_subscriptions(is_alert_or_billing=True, branch_id=ktm.id)
        }
        self.assertNotIn("https://fcm.googleapis.com/fcm/send/demo-device-1", ktm_targets)
        self.assertIn("https://fcm.googleapis.com/fcm/send/demo-device-desktop", ktm_targets)
        self.assertIn("https://fcm.googleapis.com/fcm/send/ktm-owner-phone", ktm_targets)

        self.assertEqual(
            self.client.get("/api/records/archive/?only_deleted=true").status_code, 403
        )
        self.assertEqual(
            self.client.post(
                "/api/records/restore/",
                {"category": "CUSTOMER_BILLS", "id": job_id},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/jobs/").json()["count"], 0)

        # 4. Super Admin sees soft-deleted item in Vault and restores it
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_token}")
        vault = self.client.get("/api/records/archive/?only_deleted=true&category=CUSTOMER_BILLS").json()
        self.assertTrue(any(r["id"] == job_id and r["is_deleted"] for r in vault["results"]))

        restore_res = self.client.post(
            "/api/records/restore/",
            {"category": "CUSTOMER_BILLS", "id": job_id},
            format="json",
        )
        self.assertEqual(restore_res.status_code, 200)
        self.assertEqual(self.client.get(f"/api/jobs/{job_id}/").status_code, 200)

        # Clean up push subscriptions
        self.assertEqual(
            self.client.delete(f"/api/push/subscriptions/{sub_id}/").status_code, 204
        )
        self.assertEqual(
            self.client.delete(f"/api/push/subscriptions/{sub2_res.json()['id']}/").status_code, 204
        )

    def test_calendar_based_activity_filtering_and_summary(self):
        """Verify calendar date filtering across check-in, enquiries, stock movements, cashbook & home pulse."""
        owner_login = self.client.post(
            "/api/auth/login/",
            {"username": "owner", "password": "owner123"},
            format="json",
        ).json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_login['access']}")

        svc = ServiceItem.objects.get(code="full-body-washing")
        target_day = "2026-12-10"
        other_day = "2026-12-11"

        # 1. Calendar-dated check-in
        j_res = self.client.post(
            "/api/jobs/",
            {
                "registration_number": "KL36C1210",
                "owner_name": "Calendar Test",
                "whatsapp_number": "9847123123",
                "vehicle_class": "HATCHBACK",
                "service_ids": [svc.id],
                "advance_paid": "200.00",
                "activity_date": target_day,
            },
            format="json",
        )
        self.assertEqual(j_res.status_code, 201)
        job_id = j_res.json()["id"]
        self.assertTrue(j_res.json()["job_number"].startswith("TNJ-20261210-"))

        self.assertEqual(self.client.get(f"/api/jobs/?date={target_day}").json()["count"], 1)
        self.assertEqual(self.client.get(f"/api/jobs/?date={other_day}").json()["count"], 0)

        # 2. Enquiry date filter
        self.client.post(
            "/api/enquiries/",
            {
                "customer_name": "Lead Calendar",
                "phone": "9847000999",
                "interested_service": "PPF",
                "follow_up_date": target_day,
            },
            format="json",
        )
        self.assertEqual(self.client.get(f"/api/enquiries/?date={target_day}").json()["count"], 1)

        # 3. Stock restock + usage with explicit activity_date
        item = ConsumableItem.objects.first()
        self.client.post(
            f"/api/consumables/{item.id}/restock/",
            {"quantity_added": "50.00", "reason": "Calendar Delivery", "activity_date": target_day},
            format="json",
        )
        self.client.post(
            "/api/consumables/log-usage/",
            {
                "consumable_id": item.id,
                "job_card_id": job_id,
                "quantity_used": "5.00",
                "notes": "Calendar wash",
                "activity_date": target_day,
            },
            format="json",
        )
        moves_target = self.client.get(f"/api/stock-movements/?date={target_day}").json()
        moves_other = self.client.get(f"/api/stock-movements/?date={other_day}").json()
        self.assertGreaterEqual(moves_target["count"], 2)
        self.assertEqual(moves_other["count"], 0)

        # 4. Cashbook & Home Dashboard summary for selected calendar date
        self.client.post(
            "/api/cashbook/",
            {
                "tx_type": "EXPENSE",
                "account_type": "GENERAL",
                "payment_method": "CASH",
                "category": "UTILITIES",
                "amount": "150.00",
                "description": "Shop electricity",
                "tx_date": target_day,
            },
            format="json",
        )
        cb_sum = self.client.get(f"/api/cashbook/summary/?date={target_day}").json()
        self.assertEqual(Decimal(str(cb_sum["total_expense"])), Decimal("150.00"))
        self.assertEqual(Decimal(str(cb_sum["total_job_income"])), Decimal("200.00"))

        pulse = self.client.get(f"/api/dashboard/home/?date={target_day}").json()
        self.assertEqual(pulse["selected_date"], target_day)
        self.assertEqual(pulse["date_checkins"], 1)
        self.assertGreaterEqual(pulse["date_stock_movements"], 2)
        self.assertEqual(Decimal(str(pulse["date_expense"])), Decimal("150.00"))
