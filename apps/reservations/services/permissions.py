from apps.inventory.services.permissions import _dev_bypass, get_membership


def can_book(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_book)


def can_edit_reservation(request, property):
    membership = get_membership(request, property)
    if _dev_bypass(membership):
        return True
    return bool(membership and membership.can_edit_reservation)