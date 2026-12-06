from django.urls import reverse

from apps.accounts.models import BuiltinRole
from apps.accounts.services.permissions import get_membership


def is_housekeeping_landing(request, property) -> bool:
    membership = get_membership(request, property)
    if membership is None or membership.custom_role_id:
        return False
    return membership.builtin_role == BuiltinRole.HOUSEKEEPING


def default_landing_url(request, property) -> str:
    if property and is_housekeeping_landing(request, property):
        return reverse("board:index")
    return reverse("accounts:home")