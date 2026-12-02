from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Q

from apps.inventory.models import OutOfOrderPeriod, Room, RoomType
from apps.reservations.models import Reservation, ReservationSegment, ReservationStatus

BLOCKING_STATUSES = (
    ReservationStatus.CONFIRMED,
    ReservationStatus.CHECKED_IN,
)


def room_in_ooo(room_id: int, check_in: date, check_out: date) -> bool:
    qs = OutOfOrderPeriod.objects.filter(room_id=room_id).filter(
        Q(end_date__isnull=True) | Q(end_date__gt=check_in),
        start_date__lt=check_out,
    )
    return qs.exists()


def room_has_blocking_stay(room_id: int, check_in: date, check_out: date) -> bool:
    """True if any active reservation segment occupies the room for [check_in, check_out)."""
    seg_qs = ReservationSegment.objects.filter(
        room_id=room_id,
        reservation__status__in=BLOCKING_STATUSES,
        from_date__lt=check_out,
        to_date__gt=check_in,
    )
    if seg_qs.exists():
        return True
    return Reservation.objects.filter(
        room_id=room_id,
        status__in=BLOCKING_STATUSES,
        check_in__lt=check_out,
        check_out__gt=check_in,
    ).exists()


def room_is_free(room: Room, check_in: date, check_out: date) -> bool:
    if room_in_ooo(room.id, check_in, check_out):
        return False
    return not room_has_blocking_stay(room.id, check_in, check_out)


@dataclass(frozen=True)
class FreeRoomInfo:
    id: int
    number: str
    floor_code: str


@dataclass(frozen=True)
class TypeAvailability:
    type_id: int
    name: str
    is_hall: bool
    base_rate: Decimal
    max_occupancy: int
    free_count: int
    fits: bool
    sold_out: bool
    rooms: tuple[FreeRoomInfo, ...]


def availability_for_stay(
    property,
    check_in: date,
    check_out: date,
    adults: int = 1,
) -> list[TypeAvailability]:
    room_types = list(
        RoomType.objects.filter(property=property).order_by("sort_order", "code")
    )
    results: list[TypeAvailability] = []
    for rt in room_types:
        rooms = list(
            Room.objects.filter(property=property, room_type=rt)
            .select_related("floor")
            .order_by("number")
        )
        free_rooms: list[FreeRoomInfo] = []
        for room in rooms:
            if room_is_free(room, check_in, check_out):
                floor_code = room.floor.code if room.floor_id else ""
                free_rooms.append(
                    FreeRoomInfo(id=room.id, number=room.number, floor_code=floor_code)
                )
        fits = rt.max_occupancy >= adults
        free_count = len(free_rooms) if fits else 0
        sold_out = not free_rooms or not fits
        results.append(
            TypeAvailability(
                type_id=rt.id,
                name=rt.name,
                is_hall=rt.is_hall,
                base_rate=rt.base_rate,
                max_occupancy=rt.max_occupancy,
                free_count=free_count if fits else 0,
                fits=fits,
                sold_out=sold_out,
                rooms=tuple(free_rooms),
            )
        )
    return results