from apps.inventory.services.permissions import _dev_bypass, get_membership


def can_manage_guests(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_guest_edit)
