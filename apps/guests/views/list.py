from django.db.models import Count, Exists, F, Max, OuterRef, Q
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.accounts.decorators import property_permission
from apps.guests.models import Guest
from apps.guests.services.permissions import can_manage_guests
from apps.reservations.models import Reservation, ReservationStatus
from apps.reservations.views.mixins import PropertyShellMixin


@require_GET
@property_permission(can_manage_guests)
def guest_list(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    mixin.active_nav_id = "guests"
    property = mixin.get_property()

    query = (request.GET.get("q") or "").strip()
    in_house = Reservation.objects.filter(
        guest=OuterRef("pk"),
        status=ReservationStatus.CHECKED_IN,
    )
    qs = (
        Guest.objects.filter(property=property, merged_into__isnull=True)
        .annotate(
            stay_count=Count(
                "reservations",
                filter=Q(
                    reservations__status__in=(
                        ReservationStatus.CHECKED_IN,
                        ReservationStatus.CHECKED_OUT,
                    )
                ),
            ),
            last_stay=Max("reservations__check_out"),
            has_in_house=Exists(in_house),
        )
        .order_by(F("last_stay").desc(nulls_last=True), "name")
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
    ctx["can_edit"] = ctx["can_create"]
    return render(request, "guests/guest_list.html", ctx)