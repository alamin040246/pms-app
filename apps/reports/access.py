from apps.accounts.services import permissions as perms


def can_management_reports(request, property) -> bool:
    """Flash preview and tier-3 reports — same audience as Analytics nav."""
    return perms.membership_has_flag(
        request, property, "can_spend"
    ) or perms.membership_has_flag(request, property, "can_manage_rooms")