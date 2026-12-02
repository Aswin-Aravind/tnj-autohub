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

from .models import Employee
from .permissions import IsOwnerRole, get_user_role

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


def _serialize_user_profile(user) -> dict:
    emp = getattr(user, "employee_profile", None)
    role = get_user_role(user)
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
        "employee_id": emp.id if emp else None,
        "employee_role": emp.role if emp else ("OWNER" if role == "OWNER" else "STAFF"),
    }


def _issue_unique_jwt_pair(user) -> dict:
    refresh = RefreshToken.for_user(user)
    profile = _serialize_user_profile(user)
    refresh["role"] = profile["role"]
    refresh["username"] = profile["username"]
    refresh["display_name"] = profile["display_name"]
    refresh["employee_id"] = profile["employee_id"]

    access = refresh.access_token
    access["role"] = profile["role"]
    access["username"] = profile["username"]
    access["display_name"] = profile["display_name"]
    access["employee_id"] = profile["employee_id"]

    return {
        "access": str(access),
        "refresh": str(refresh),
        "token_id": str(access["jti"]),
        "user": profile,
    }


class LoginView(APIView):
    """Authenticate Owner or Employee and issue unique JWT access & refresh tokens."""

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

        # Allow logging in by username OR linked employee phone number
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
    """Return currently authenticated user profile and role."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(_serialize_user_profile(request.user))


class CreateEmployeeLoginView(APIView):
    """Owner-only endpoint to create or reset login credentials for a shop employee."""

    permission_classes = [IsOwnerRole]

    @extend_schema(
        request=CreateEmployeeLoginSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    @transaction.atomic
    def post(self, request):
        serializer = CreateEmployeeLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        emp = Employee.objects.filter(id=serializer.validated_data["employee_id"]).first()
        if not emp:
            return Response(
                {"detail": "Employee not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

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
                is_staff=(emp.role == Employee.Role.MANAGER),
            )
            emp.user = user
            emp.save(update_fields=["user"])

        return Response(
            {
                "detail": f"Login ready for {emp.name} ({username}).",
                "user": _serialize_user_profile(user),
            },
            status=status.HTTP_201_CREATED,
        )
