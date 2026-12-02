from django.db.models import Count, Max, Q
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.guests.models import Guest
from apps.guests.services.permissions import can_manage_guests
from apps.reservations.models import ReservationStatus
from apps.reservations.views.mixins import PropertyShellMixin


@require_GET
def guest_list(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    mixin.active_nav_id = "guests"
    property = mixin.get_property()
    if not can_manage_guests(request, property):
        return HttpResponseForbidden()

    query = (request.GET.get("q") or "").strip()
    qs = (
        Guest.objects.filter(property=property)
        .annotate(
            stay_count=Count(
                "reservations",
                filter=Q(reservations__status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CHECKED_OUT)),
            ),
            last_stay=Max("reservations__check_out"),
        )
        .order_by("name")
    )
    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(phone__icontains=query)
            | Q(email__icontains=query)
            | Q(id_number__icontains=query)
        )

    ctx = mixin.get_shell_context("Guest Profiles")
    ctx["page_subtitle"] = "Guest directory and profiles"
    ctx["guests"] = qs
    ctx["query"] = query
    ctx["can_create"] = can_manage_guests(request, property)
    return render(request, "guests/guest_list.html", ctx)
