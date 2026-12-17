from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .archive_views import RecordsArchiveView, RestoreRecordView
from .auth_views import (
    CreateBranchAccountView,
    CreateEmployeeLoginView,
    LoginView,
    MeView,
    RefreshJWTView,
)
from .views import (
    AttendanceRecordViewSet,
    BayViewSet,
    BranchViewSet,
    CashbookTransactionViewSet,
    ConsumableItemViewSet,
    ConsumableUsageViewSet,
    DamageIncidentViewSet,
    EmployeeViewSet,
    EnquiryViewSet,
    EstimateViewSet,
    ExecutiveAnalyticsView,
    HomeDashboardView,
    JobCardViewSet,
    OfferCampaignViewSet,
    PayrollRecordViewSet,
    PickupDropRequestViewSet,
    PushSubscriptionViewSet,
    SalaryAdvanceViewSet,
    ServiceItemViewSet,
    ShopSettingsView,
    StockMovementLogViewSet,
    SuperAdminAttendanceViewSet,
    TestPushView,
    VapidPublicKeyView,
    VehicleViewSet,
    WarrantyTrackerViewSet,
    WhatsAppMessageLogViewSet,
    WhatsAppOptOutView,
    health_check,
)

router = DefaultRouter()
router.register(r"branches", BranchViewSet, basename="branch")
router.register(r"vehicles", VehicleViewSet, basename="vehicle")
router.register(r"services", ServiceItemViewSet, basename="service")
router.register(r"bays", BayViewSet, basename="bay")
router.register(r"employees", EmployeeViewSet, basename="employee")
router.register(r"jobs", JobCardViewSet, basename="job")
router.register(r"whatsapp-logs", WhatsAppMessageLogViewSet, basename="whatsapp-log")
router.register(r"attendance", AttendanceRecordViewSet, basename="attendance")
router.register(
    r"super-admin-attendance",
    SuperAdminAttendanceViewSet,
    basename="super-admin-attendance",
)
router.register(r"advances", SalaryAdvanceViewSet, basename="salary-advance")
router.register(r"damages", DamageIncidentViewSet, basename="damage-incident")
router.register(r"payroll", PayrollRecordViewSet, basename="payroll")
router.register(r"consumables", ConsumableItemViewSet, basename="consumable")
router.register(r"consumable-usages", ConsumableUsageViewSet, basename="consumable-usage")
router.register(r"stock-movements", StockMovementLogViewSet, basename="stock-movement")
router.register(r"campaigns", OfferCampaignViewSet, basename="campaign")
router.register(r"enquiries", EnquiryViewSet, basename="enquiry")
router.register(r"cashbook", CashbookTransactionViewSet, basename="cashbook")
router.register(r"estimates", EstimateViewSet, basename="estimate")
router.register(r"pickups", PickupDropRequestViewSet, basename="pickup")
router.register(r"warranties", WarrantyTrackerViewSet, basename="warranty")
router.register(r"push/subscriptions", PushSubscriptionViewSet, basename="push-subscription")

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshJWTView.as_view(), name="auth-refresh"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path(
        "auth/create-account/",
        CreateEmployeeLoginView.as_view(),
        name="auth-create-account",
    ),
    path(
        "auth/create-branch-account/",
        CreateBranchAccountView.as_view(),
        name="auth-create-branch-account",
    ),
    path("settings/", ShopSettingsView.as_view(), name="shop-settings"),
    path("whatsapp/opt-out/", WhatsAppOptOutView.as_view(), name="whatsapp-opt-out"),
    path(
        "analytics/executive/",
        ExecutiveAnalyticsView.as_view(),
        name="executive-analytics",
    ),
    path(
        "dashboard/home/",
        HomeDashboardView.as_view(),
        name="home-dashboard",
    ),
    path("push/vapid-public-key/", VapidPublicKeyView.as_view(), name="push-vapid-key"),
    path("push/test/", TestPushView.as_view(), name="push-test"),
    path("records/archive/", RecordsArchiveView.as_view(), name="records-archive"),
    path("records/restore/", RestoreRecordView.as_view(), name="records-restore"),
    path("", include(router.urls)),
]
