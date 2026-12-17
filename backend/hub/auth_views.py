from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .models import Branch, Employee, UserRoleProfile
from .permissions import (
    IsOwnerRole,
    IsSuperAdmin,
    get_hierarchy_role,
    get_user_branch,
    get_user_role,
    scope_queryset_by_branch,
)

User = get_user_model()


class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField(
        help_text="Username or registered employee phone number"
    )
    password = serializers.CharField(write_only=True)


class CreateEmployeeLoginSerializer(serializers.Serializer):
    employee_id = serializers.IntegerField(min_value=1)
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=4, write_only=True)
    hierarchy_role = serializers.ChoiceField(
        choices=UserRoleProfile.HierarchyRole.choices,
        required=False,
        default=UserRoleProfile.HierarchyRole.EMPLOYEE,
    )
    branch_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class CreateBranchAccountSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=4, write_only=True)
    full_name = serializers.CharField(max_length=150)
    hierarchy_role = serializers.ChoiceField(
        choices=UserRoleProfile.HierarchyRole.choices,
        default=UserRoleProfile.HierarchyRole.FRANCHISE_OWNER,
    )
    branch_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


def _serialize_user_profile(user) -> dict:
    emp = getattr(user, "employee_profile", None)
    role = get_user_role(user)
    hierarchy_role = get_hierarchy_role(user)
    branch = get_user_branch(user)
    display_name = (
        emp.name
        if emp
        else (user.get_full_name().strip() or user.username)
    )
    return {
        "id": user.id,
        "username": user.username,
        "display_name": display_name,
        "role": role,
        "hierarchy_role": hierarchy_role,
        "is_super_admin": hierarchy_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN,
        "branch_id": branch.id if branch else None,
        "branch_name": branch.name if branch else "All Branches (HQ + Franchise)",
        "branch_code": branch.code if branch else "ALL",
        "employee_id": emp.id if emp else None,
        "employee_role": emp.role if emp else (hierarchy_role if role == "OWNER" else "STAFF"),
    }


def _issue_unique_jwt_pair(user) -> dict:
    refresh = RefreshToken.for_user(user)
    profile = _serialize_user_profile(user)
    for k in ("role", "hierarchy_role", "username", "display_name", "employee_id", "branch_id"):
        refresh[k] = profile[k]

    access = refresh.access_token
    for k in ("role", "hierarchy_role", "username", "display_name", "employee_id", "branch_id"):
        access[k] = profile[k]

    return {
        "access": str(access),
        "refresh": str(refresh),
        "token_id": str(access["jti"]),
        "user": profile,
    }


class LoginView(APIView):
    """Authenticate Super Admin, Franchise Owner, or Employee with unique JWT tokens."""

    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginRequestSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_identifier = serializer.validated_data["username"].strip()
        password = serializer.validated_data["password"]

        lookup_username = raw_identifier
        if not User.objects.filter(username=raw_identifier).exists():
            emp = Employee.objects.select_related("user").filter(
                phone=raw_identifier, user__isnull=False
            ).first()
            if emp and emp.user:
                lookup_username = emp.user.username

        user = authenticate(request, username=lookup_username, password=password)
        if user is None or not user.is_active:
            return Response(
                {"detail": "Invalid username/phone or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        emp = getattr(user, "employee_profile", None)
        if emp and not emp.is_active:
            return Response(
                {"detail": "This employee account is currently deactivated."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(_issue_unique_jwt_pair(user), status=status.HTTP_200_OK)


class RefreshJWTView(TokenRefreshView):
    """Rotate refresh token and issue a fresh unique access JWT."""

    permission_classes = [AllowAny]
    serializer_class = TokenRefreshSerializer


class MeView(APIView):
    """Return currently authenticated user profile, hierarchy role, and branch scope."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(_serialize_user_profile(request.user))


class CreateEmployeeLoginView(APIView):
    """Create or reset login credentials for a branch employee (Super Admin or Branch Franchise Owner)."""

    permission_classes = [IsOwnerRole]

    @extend_schema(
        request=CreateEmployeeLoginSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    @transaction.atomic
    def post(self, request):
        serializer = CreateEmployeeLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        emp_qs = scope_queryset_by_branch(Employee.objects.all(), request.user)
        emp = emp_qs.filter(id=serializer.validated_data["employee_id"]).first()
        if not emp:
            return Response(
                {"detail": "Employee not found in your branch."},
                status=status.HTTP_404_NOT_FOUND,
            )

        requester_h_role = get_hierarchy_role(request.user)
        requested_h_role = serializer.validated_data.get(
            "hierarchy_role", UserRoleProfile.HierarchyRole.EMPLOYEE
        )
        # Only Super Admins can assign SUPER_ADMIN or FRANCHISE_OWNER privileges
        if requester_h_role != UserRoleProfile.HierarchyRole.SUPER_ADMIN:
            requested_h_role = (
                UserRoleProfile.HierarchyRole.FRANCHISE_OWNER
                if emp.role == Employee.Role.MANAGER
                else UserRoleProfile.HierarchyRole.EMPLOYEE
            )

        branch_id = serializer.validated_data.get("branch_id") or emp.branch_id
        branch = Branch.objects.filter(id=branch_id).first() if branch_id else get_user_branch(request.user)

        username = serializer.validated_data["username"].strip()
        password = serializer.validated_data["password"]

        if emp.user:
            user = emp.user
            if user.username != username and User.objects.filter(username=username).exists():
                return Response(
                    {"detail": "That username is already taken."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.username = username
            user.set_password(password)
            user.save()
        else:
            if User.objects.filter(username=username).exists():
                return Response(
                    {"detail": "That username is already taken."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user = User.objects.create_user(
                username=username,
                password=password,
                first_name=emp.name[:150],
                is_staff=(requested_h_role != UserRoleProfile.HierarchyRole.EMPLOYEE),
                is_superuser=(requested_h_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN),
            )
            emp.user = user
            emp.save(update_fields=["user"])

        UserRoleProfile.objects.update_or_create(
            user=user,
            defaults={"hierarchy_role": requested_h_role, "branch": branch},
        )

        return Response(
            {
                "detail": f"Login ready for {emp.name} ({username}).",
                "user": _serialize_user_profile(user),
            },
            status=status.HTTP_201_CREATED,
        )


class CreateBranchAccountView(APIView):
    """Super Admin-only endpoint to create Franchise Owner or Partner Super Admin accounts."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(
        request=CreateBranchAccountSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    @transaction.atomic
    def post(self, request):
        serializer = CreateBranchAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip()
        password = serializer.validated_data["password"]
        full_name = serializer.validated_data["full_name"].strip()
        hierarchy_role = serializer.validated_data["hierarchy_role"]
        branch_id = serializer.validated_data.get("branch_id")

        if hierarchy_role == UserRoleProfile.HierarchyRole.FRANCHISE_OWNER and not branch_id:
            return Response(
                {"detail": "Select a Branch for a Franchise Owner account."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        branch = Branch.objects.filter(id=branch_id).first() if branch_id else None
        if User.objects.filter(username=username).exists():
            return Response(
                {"detail": "That username is already taken."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=full_name[:150],
            is_staff=(hierarchy_role != UserRoleProfile.HierarchyRole.EMPLOYEE),
            is_superuser=(hierarchy_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN),
        )
        UserRoleProfile.objects.create(
            user=user,
            hierarchy_role=hierarchy_role,
            branch=None if hierarchy_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN else branch,
        )
        return Response(
            {
                "detail": f"Account created for {full_name} ({username}).",
                "user": _serialize_user_profile(user),
            },
            status=status.HTTP_201_CREATED,
        )
