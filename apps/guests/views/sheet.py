from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.accounts.decorators import property_permission
from apps.guests.services.permissions import can_manage_guests
from apps.guests.services.profile import get_profile_guest, guest_profile_context
from apps.guests.views.form import form_sheet_context
from apps.reservations.views.mixins import PropertyShellMixin

VALID_TABS = frozenset({"stays", "details", "prefs", "notes"})


def _tab(request) -> str:
    tab = (request.GET.get("tab") or "stays").strip().lower()
    return tab if tab in VALID_TABS else "stays"


@require_GET
@property_permission(can_manage_guests)
def guest_sheet(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    guest = get_profile_guest(property, pk)
    ctx = guest_profile_context(guest)
    ctx["can_edit"] = can_manage_guests(request, property)
    ctx["active_tab"] = _tab(request)
    return render(request, "guests/partials/guest_sheet.html", ctx)


@require_GET
@property_permission(can_manage_guests)
def guest_form_sheet(request, pk: int | None = None):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    ctx = form_sheet_context(property, pk)
    return render(request, "guests/partials/guest_form_sheet.html", ctx)