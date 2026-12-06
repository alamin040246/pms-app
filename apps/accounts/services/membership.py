from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership
from apps.inventory.services.floors import ensure_default_floors
from apps.properties.services.setup import ensure_property_settings


def property_has_active_members(property) -> bool:
    return PropertyMembership.objects.filter(
        property=property,
        is_active=True,
    ).exists()


def admin_membership_defaults() -> dict:
    """Full admin capability flags (matches load_demo)."""
    return {
        "builtin_role": BuiltinRole.ADMIN,
        "is_active": True,
        "can_book": True,
        "can_edit_reservation": True,
        "can_manage_rooms": True,
        "can_rate_override": True,
        "can_discount": True,
        "can_refund": True,
        "can_purchase_approve": True,
        "can_inv_edit": True,
        "can_reveal_id": True,
        "can_merge_guests": True,
        "can_admin": True,
        "can_guest_edit": True,
        "can_report": True,
        "can_fix": True,
        "can_spend": True,
        "can_room_board": True,
        "invite_accepted_at": timezone.now(),
    }


def get_inactive_membership(user, property):
    return PropertyMembership.objects.filter(
        property=property,
        user=user,
        is_active=False,
    ).first()


def activate_membership(user, property) -> PropertyMembership:
    row = get_inactive_membership(user, property)
    if row is None:
        raise ValueError("No pending invitation found.")
    row.is_active = True
    row.invite_accepted_at = timezone.now()
    row.save(update_fields=["is_active", "invite_accepted_at"])
    return row


def membership_setup_state(user, property) -> str:
    """active | activate | bootstrap | none"""
    if PropertyMembership.objects.filter(
        property=property,
        user=user,
        is_active=True,
    ).exists():
        return "active"
    if get_inactive_membership(user, property) is not None:
        return "activate"
    if not property_has_active_members(property):
        return "bootstrap"
    return "none"


def bootstrap_membership(user, property) -> PropertyMembership:
    if property_has_active_members(property):
        raise ValueError("Property already has staff.")
    if PropertyMembership.objects.filter(property=property, user=user).exists():
        raise ValueError("You already belong to this property.")
    membership = PropertyMembership.objects.create(
        property=property,
        user=user,
        **admin_membership_defaults(),
    )
    ensure_property_settings(property)
    ensure_default_floors(property, max_level=4)
    return membership