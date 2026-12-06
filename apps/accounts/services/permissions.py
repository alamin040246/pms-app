from django.conf import settings

from apps.accounts.models import (
    BuiltinRole,
    ModuleAccessLevel,
    ModuleCode,
    ModulePermission,
    PropertyMembership,
)


def get_membership(request, property):
    if not request.user.is_authenticated:
        return None
    return (
        PropertyMembership.objects.filter(
            property=property,
            user=request.user,
            is_active=True,
        )
        .select_related("custom_role")
        .first()
    )


def require_membership(request, property) -> bool:
    """True when the user may access this property (active membership)."""
    if not request.user.is_authenticated:
        return False
    return get_membership(request, property) is not None


def _dev_bypass(request, membership) -> bool:
    if membership is not None:
        return False
    if request.user.is_authenticated:
        return False
    return settings.DEBUG


def _flag_with_builtin(request, property, field: str, *builtin_roles: str) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    if not membership:
        return False
    if getattr(membership, field):
        return True
    if membership.custom_role_id:
        return False
    return membership.builtin_role in builtin_roles


def can_book(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_book",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
        BuiltinRole.FRONTDESK,
    )


def can_edit_reservation(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_edit_reservation",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
        BuiltinRole.FRONTDESK,
    )


def can_manage_rooms(request, property) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    return bool(membership and membership.can_manage_rooms)


def can_rate_override(request, property) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    return bool(membership and membership.can_rate_override)


def can_room_board(request, property) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    return bool(membership and membership.can_room_board)


def can_mark_ready(request, property, *, inspection_enabled: bool) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    if not (membership and membership.can_room_board):
        return False
    if (
        inspection_enabled
        and not membership.custom_role_id
        and membership.builtin_role == BuiltinRole.HOUSEKEEPING
    ):
        return False
    return True


def can_manage_guests(request, property) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    return bool(membership and membership.can_guest_edit)


def can_spend(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_spend",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
    )


def can_fix(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_fix",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
    )


def can_inv_edit(request, property) -> bool:
    """Stock / purchases — not front desk unless can_inv_edit is set explicitly."""
    return _flag_with_builtin(
        request,
        property,
        "can_inv_edit",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
    )


def can_report(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_report",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
        BuiltinRole.FRONTDESK,
    )


def can_view_dashboard(request, property) -> bool:
    return can_book(request, property) or can_manage_rooms(request, property)


def membership_has_flag(request, property, field: str) -> bool:
    """Sidebar and explicit grants — membership flags only (no builtin role fallback)."""
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    if not membership:
        return False
    return bool(getattr(membership, field))


def nav_can_dashboard(request, property) -> bool:
    return membership_has_flag(request, property, "can_book") or membership_has_flag(
        request, property, "can_manage_rooms"
    )


def nav_can_maintenance(request, property) -> bool:
    return (
        membership_has_flag(request, property, "can_fix")
        or membership_has_flag(request, property, "can_room_board")
        or membership_has_flag(request, property, "can_book")
    )


def can_view_analytics_nav(request, property) -> bool:
    """Sidebar Analytics — managers/admins, not front desk or housekeeping."""
    return membership_has_flag(request, property, "can_spend") or membership_has_flag(
        request, property, "can_manage_rooms"
    )


def can_view_reports_nav(request, property) -> bool:
    """Reports placeholder — operational staff with report access."""
    return membership_has_flag(
        request, property, "can_report"
    ) and membership_has_flag(request, property, "can_book")


def can_view_pnl_nav(request, property) -> bool:
    return membership_has_flag(request, property, "can_spend")


def can_view_reservation_sheet(request, property) -> bool:
    return can_edit_reservation(request, property) or can_book(request, property)


def can_access_maintenance(request, property) -> bool:
    return (
        can_fix(request, property)
        or can_room_board(request, property)
        or can_book(request, property)
    )


def can_admin(request, property) -> bool:
    return _flag_with_builtin(
        request,
        property,
        "can_admin",
        BuiltinRole.ADMIN,
    )


def _membership_can_view_admin(membership: PropertyMembership) -> bool:
    if membership.can_admin:
        return True
    if membership.builtin_role == BuiltinRole.MANAGER:
        return True
    if membership.custom_role_id:
        return ModulePermission.objects.filter(
            custom_role_id=membership.custom_role_id,
            module_code=ModuleCode.ADMIN,
            level__in=(ModuleAccessLevel.VIEW_USERS, ModuleAccessLevel.FULL),
        ).exists()
    return False


def can_view_admin(request, property) -> bool:
    membership = get_membership(request, property)
    if _dev_bypass(request, membership):
        return True
    if not membership:
        return False
    if can_admin(request, property):
        return True
    return _membership_can_view_admin(membership)