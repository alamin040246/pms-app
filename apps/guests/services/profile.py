from django.shortcuts import get_object_or_404

from apps.guests.models import Guest
from apps.reservations.models import ReservationStatus


def get_profile_guest(property, pk: int) -> Guest:
    return get_object_or_404(
        Guest.objects.prefetch_related(
            "preferences",
            "notes__created_by",
            "id_documents__uploaded_by",
        ),
        pk=pk,
        property=property,
        merged_into__isnull=True,
    )


def guest_profile_context(guest: Guest) -> dict:
    stays = guest.reservations.select_related("room", "room_type").order_by("-check_in")
    active_stays = stays.filter(status=ReservationStatus.CHECKED_IN)
    past_stays = stays.exclude(
        status__in=(
            ReservationStatus.CHECKED_IN,
            ReservationStatus.CANCELLED,
            ReservationStatus.NO_SHOW,
        )
    )
    return {
        "guest": guest,
        "active_stays": active_stays,
        "past_stays": past_stays,
        "preferences": guest.preferences.all(),
        "notes": guest.notes.all(),
        "id_documents": guest.id_documents.all(),
        "stay_count": active_stays.count() + past_stays.count(),
    }