from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_book
from apps.inventory.services.permissions import can_rate_override
from apps.reservations.models import BookingSource
from apps.reservations.services.permissions import can_edit_reservation
from apps.reservations.services.stay_lists import build_stay_panel, today_local
from apps.reservations.views.mixins import PropertyShellMixin


def _stay_query(request, **overrides):
    params = request.GET.copy()
    for key, value in overrides.items():
        if value is None:
            params.pop(key, None)
        else:
            params[key] = str(value)
    return params.urlencode()


def _panel_context(request, property, *, for_partial: bool = False):
    tab = (request.GET.get("tab") or "arrivals").strip()
    query = (request.GET.get("q") or "").strip()
    sort = (request.GET.get("sort") or "dep").strip()
    if sort not in ("room", "dep"):
        sort = "dep"

    ctx = build_stay_panel(property, tab=tab, query=query, sort=sort)
    ctx.update(
        {
            "can_edit_reservation": can_edit_reservation(request, property),
            "can_book": can_book(request, property),
            "query_all_bookings": (
                f"{reverse('reservations:grid')}?q={query}" if query else reverse("reservations:grid")
            ),
        }
    )
    if for_partial:
        return ctx

    today = today_local()
    ctx.update(
        {
            "booking_availability_url": reverse("reservations:booking_availability"),
            "booking_guests_url": reverse("reservations:booking_guest_search"),
            "booking_create_url": reverse("reservations:booking_create"),
            "can_rate_override": can_rate_override(request, property),
            "booking_sources_json": [
                [v, label] for v, label in BookingSource.choices
            ],
            "stay_panel_url": reverse("reservations:stay_panel"),
            "query_room_sort": _stay_query(request, tab="inhouse", sort="room"),
            "query_dep_sort": _stay_query(request, tab="inhouse", sort="dep"),
        }
    )
    return ctx


@require_GET
@property_permission(can_book)
def stay_panel(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    return render(
        request,
        "reservations/partials/stay_panel.html",
        _panel_context(request, property, for_partial=True),
    )


@ensure_csrf_cookie
@require_GET
@property_permission(can_book)
def stay_management(request):
    mixin = PropertyShellMixin()
    mixin.active_nav_id = "stay"
    mixin.request = request
    mixin.page_subtitle = "Today's arrivals, in-house guests, and departures"
    property = mixin.get_property()
    ctx = mixin.get_shell_context("Stay")
    ctx.update(_panel_context(request, property))
    return render(request, "reservations/stay.html", ctx)