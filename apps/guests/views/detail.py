from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from apps.guests.models import Guest
from apps.guests.services.permissions import can_manage_guests
from apps.reservations.models import ReservationStatus
from apps.reservations.views.mixins import PropertyShellMixin


@require_GET
def guest_detail(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    mixin.active_nav_id = "guests"
    property = mixin.get_property()
    if not can_manage_guests(request, property):
        return HttpResponseForbidden()

    guest = get_object_or_404(
        Guest.objects.prefetch_related("preferences", "notes__created_by", "id_documents__uploaded_by"),
        pk=pk,
        property=property,
    )

    stays = (
        guest.reservations.select_related("room", "room_type")
        .order_by("-check_in")
    )
    active_stays = stays.filter(status=ReservationStatus.CHECKED_IN)
    past_stays = stays.exclude(status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CANCELLED, ReservationStatus.NO_SHOW))

    ctx = mixin.get_shell_context("Guest Profile")
    ctx["page_subtitle"] = f"{guest.name} · {property.name}"
    ctx["guest"] = guest
    ctx["active_stays"] = active_stays
    ctx["past_stays"] = past_stays
    ctx["preferences"] = guest.preferences.all()
    ctx["notes"] = guest.notes.all()
    ctx["id_documents"] = guest.id_documents.all()
    ctx["can_edit"] = can_manage_guests(request, property)
    return render(request, "guests/guest_detail.html", ctx)
