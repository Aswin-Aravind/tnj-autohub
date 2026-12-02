from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Employee


def get_user_role(user) -> str:
    """Resolve user into OWNER or STAFF role."""
    if not user or not user.is_authenticated:
        return "ANONYMOUS"
    if user.is_superuser or user.is_staff:
        return "OWNER"
    emp = getattr(user, "employee_profile", None)
    if emp and emp.role == Employee.Role.MANAGER:
        return "OWNER"
    return "STAFF"


class IsOwnerRole(BasePermission):
    """Allows access strictly to Owners / Floor Managers."""

    message = "Owner permission required to access this module."

    def has_permission(self, request, view) -> bool:
        return get_user_role(request.user) == "OWNER"


class IsOwnerOrReadOnly(BasePermission):
    """Any authenticated shop staff can read; only Owners can create, edit, or delete."""

    message = "Owner permission required to modify this resource."

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return get_user_role(request.user) == "OWNER"
