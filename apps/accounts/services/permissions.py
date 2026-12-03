from django.conf import settings

from apps.accounts.models import BuiltinRole, PropertyMembership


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
    return _flag_with_builtin(
        request,
        property,
        "can_inv_edit",
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
        BuiltinRole.FRONTDESK,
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


def can_view_reservation_sheet(request, property) -> bool:
    return can_edit_reservation(request, property) or can_book(request, property)


def can_access_maintenance(request, property) -> bool:
    return (
        can_fix(request, property)
        or can_room_board(request, property)
        or can_book(request, property)
    )