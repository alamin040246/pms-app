from datetime import timedelta

from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.reservations.models import BookingSource, ReservationStatus
from apps.reservations.services.grid import (
    build_grid,
    parse_span,
    parse_start,
    today_local,
)
from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_book
from apps.inventory.services.permissions import can_rate_override
from apps.reservations.services.permissions import can_edit_reservation
from apps.reservations.views.mixins import PropertyShellMixin


def _query_copy(request, **overrides):
    params = request.GET.copy()
    for key, value in overrides.items():
        if value is None:
            params.pop(key, None)
        else:
            params[key] = str(value)
    return params.urlencode()


def _grid_timeline_context(request, property):
    today = today_local()
    grid_start = parse_start(request.GET.get("start"), fallback=today)
    span = parse_span(request.GET.get("span"))
    type_filter = request.GET.get("type", "").strip()
    source_filter = request.GET.get("source", "").strip()
    status_filter = request.GET.get("status", "").strip()
    search_query = request.GET.get("q", "").strip()
    return build_grid(
        property,
        grid_start=grid_start,
        span=span,
        type_filter=type_filter,
        source_filter=source_filter,
        status_filter=status_filter,
        search_query=search_query,
    )


@require_GET
@property_permission(can_book)
def reservation_grid_timeline(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    return render(
        request,
        "reservations/partials/grid_timeline.html",
        _grid_timeline_context(request, property),
    )


@ensure_csrf_cookie
@require_GET
@property_permission(can_book)
def reservation_grid(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    today = today_local()

    grid = _grid_timeline_context(request, property)
    span = grid["span"]
    grid_start = grid["grid_start"]

    ctx = mixin.get_shell_context("Reservations")
    ctx["page_subtitle"] = "Room grid · arrivals, stays, and availability"
    ctx.update(grid)
    ctx.update(
        {
            "can_book": can_book(request, property),
            "can_edit_reservation": can_edit_reservation(request, property),
            "booking_sources": BookingSource.choices,
            "status_choices": [
                (ReservationStatus.CONFIRMED, "Confirmed"),
                (ReservationStatus.CHECKED_IN, "Checked in"),
                (ReservationStatus.CHECKED_OUT, "Checked out"),
            ],
            "span_choices": (7, 14, 30, 60),
            "query_today": _query_copy(
                request, start=today.isoformat(), span=span
            ),
            "query_shift_prev": _query_copy(
                request, start=(grid_start - timedelta(days=7)).isoformat()
            ),
            "query_shift_next": _query_copy(
                request, start=(grid_start + timedelta(days=7)).isoformat()
            ),
            "can_rate_override": can_rate_override(request, property),
            "booking_availability_url": reverse(
                "reservations:booking_availability"
            ),
            "booking_guests_url": reverse("reservations:booking_guest_search"),
            "booking_create_url": reverse("reservations:booking_create"),
            "booking_sources_json": [
                [v, label] for v, label in BookingSource.choices
            ],
        }
    )
    return render(request, "reservations/grid.html", ctx)