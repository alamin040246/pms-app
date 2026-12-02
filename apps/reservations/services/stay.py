from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.reservations.models import (
    Folio,
    FolioStatus,
    Reservation,
    ReservationEvent,
    ReservationStatus,
)
from apps.reservations.services.folio import (
    balance_due_for_reservation,
    ensure_stay_room_charges,
)


class StayActionError(Exception):
    pass


def check_in_reservation(*, reservation: Reservation, user) -> Reservation:
    today = timezone.localdate()
    if reservation.status != ReservationStatus.CONFIRMED:
        raise StayActionError("Only confirmed bookings can be checked in.")
    if reservation.check_in > today:
        raise StayActionError(
            f"Check-in opens on {reservation.check_in.strftime('%d %b').lstrip('0')}."
        )
    if Reservation.objects.filter(
        room_id=reservation.room_id,
        status=ReservationStatus.CHECKED_IN,
    ).exclude(pk=reservation.pk).exists():
        raise StayActionError("This room already has a guest checked in.")

    now = timezone.now()
    actor = ""
    if user and getattr(user, "is_authenticated", False):
        actor = user.display_name or user.email

    with transaction.atomic():
        folio, _created = Folio.objects.get_or_create(reservation=reservation)
        ensure_stay_room_charges(folio=folio, reservation=reservation, user=user)
        reservation.status = ReservationStatus.CHECKED_IN
        reservation.check_in_by = (
            user if user and getattr(user, "is_authenticated", False) else None
        )
        reservation.save(update_fields=["status", "check_in_by"])
        ReservationEvent.objects.create(
            reservation=reservation,
            text=f"Checked in · Room {reservation.room.number}",
            actor=actor,
            at=now,
        )
    return reservation


def check_out_reservation(*, reservation: Reservation, user) -> Reservation:
    if reservation.status != ReservationStatus.CHECKED_IN:
        raise StayActionError("Guest is not checked in.")

    now = timezone.now()
    actor = ""
    if user and getattr(user, "is_authenticated", False):
        actor = user.display_name or user.email

    with transaction.atomic():
        folio, _created = Folio.objects.get_or_create(reservation=reservation)
        ensure_stay_room_charges(folio=folio, reservation=reservation, user=user)
        reservation.status = ReservationStatus.CHECKED_OUT
        reservation.check_out_by = (
            user if user and getattr(user, "is_authenticated", False) else None
        )
        reservation.save(update_fields=["status", "check_out_by"])
        due = balance_due_for_reservation(folio, reservation)
        if due <= 0:
            folio.status = FolioStatus.SETTLED
            folio.settled_at = now
            folio.save(update_fields=["status", "settled_at"])
        settled = due <= 0
        ReservationEvent.objects.create(
            reservation=reservation,
            text="Checked out · folio settled" if settled else "Checked out",
            actor=actor,
            at=now,
        )
    return reservation