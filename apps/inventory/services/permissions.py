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
        .first()
    )


def _dev_bypass(membership):
    if membership is not None:
        return False
    return settings.DEBUG


def can_manage_rooms(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_manage_rooms)


def can_rate_override(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_rate_override)


def can_room_board(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_room_board)


def can_mark_ready(request, property, *, inspection_enabled: bool):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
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