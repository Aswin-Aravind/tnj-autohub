from django.db.models import Q
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Branch, Employee, UserRoleProfile


def get_hierarchy_role(user) -> str:
    """Resolve user into SUPER_ADMIN, FRANCHISE_OWNER, EMPLOYEE, or ANONYMOUS."""
    if not user or not user.is_authenticated:
        return "ANONYMOUS"

    profile = getattr(user, "role_profile", None)
    if profile:
        return profile.hierarchy_role

    if user.is_superuser:
        return UserRoleProfile.HierarchyRole.SUPER_ADMIN
    if user.is_staff:
        return UserRoleProfile.HierarchyRole.FRANCHISE_OWNER
    emp = getattr(user, "employee_profile", None)
    if emp and emp.role == Employee.Role.MANAGER:
        return UserRoleProfile.HierarchyRole.FRANCHISE_OWNER
    return UserRoleProfile.HierarchyRole.EMPLOYEE


def get_user_role(user) -> str:
    """Legacy 2-tier helper: OWNER (Super Admin or Franchise Owner) vs STAFF."""
    h_role = get_hierarchy_role(user)
    if h_role in {
        UserRoleProfile.HierarchyRole.SUPER_ADMIN,
        UserRoleProfile.HierarchyRole.FRANCHISE_OWNER,
    }:
        return "OWNER"
    if h_role == UserRoleProfile.HierarchyRole.EMPLOYEE:
        return "STAFF"
    return "ANONYMOUS"


def get_user_branch(user) -> Branch | None:
    """Return the assigned Branch for a user, or None when system-wide (Super Admin)."""
    if not user or not user.is_authenticated:
        return None
    profile = getattr(user, "role_profile", None)
    if profile and profile.branch:
        return profile.branch
    emp = getattr(user, "employee_profile", None)
    if emp and emp.branch:
        return emp.branch
    return None


def scope_queryset_by_branch(qs, user, branch_id_param: str | None = None):
    """
    - SUPER_ADMIN: sees all branches (or filters by explicit ?branch_id=).
    - FRANCHISE_OWNER / EMPLOYEE: strictly scoped to their assigned branch.
    """
    h_role = get_hierarchy_role(user)
    if h_role == UserRoleProfile.HierarchyRole.SUPER_ADMIN:
        if branch_id_param and branch_id_param not in {"ALL", "all", ""}:
            try:
                return qs.filter(branch_id=int(branch_id_param))
            except (TypeError, ValueError):
                return qs
        return qs

    branch = get_user_branch(user)
    if branch is None:
        return qs
    if branch.is_headquarters:
        return qs.filter(Q(branch=branch) | Q(branch__isnull=True))
    return qs.filter(branch=branch)


class IsSuperAdmin(BasePermission):
    """Only the 3 Super Admins (studio owners) can access this resource."""

    message = "Super Admin access required."

    def has_permission(self, request, view) -> bool:
        return get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN


class IsOwnerRole(BasePermission):
    """Allows access to Super Admins and branch Franchise Owners."""

    message = "Owner or Franchise Manager permission required to access this module."

    def has_permission(self, request, view) -> bool:
        return get_user_role(request.user) == "OWNER"


class IsOwnerOrReadOnly(BasePermission):
    """Any authenticated shop staff can read; only Super Admins / Owners can modify."""

    message = "Owner permission required to modify this resource."

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return get_user_role(request.user) == "OWNER"


class IsSuperAdminOrReadOnly(BasePermission):
    """Staff/Owners can view; only Super Admins can add, edit, or restock master records."""

    message = "Only Super Admins can create or modify master records."

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return get_hierarchy_role(request.user) == UserRoleProfile.HierarchyRole.SUPER_ADMIN
