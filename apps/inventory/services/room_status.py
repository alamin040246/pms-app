from datetime import date

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.inventory.models import OutOfOrderPeriod, Room, RoomType
from apps.reservations.models import (
    Reservation,
    ReservationSegment,
    ReservationStatus,
    RoomMove,
)

RoomStatus = str  # 'available' | 'occupied' | 'out_of_order'


def business_today() -> date:
    return timezone.localdate()


def active_ooo_for_room(room_id, on_date=None):
    on_date = on_date or business_today()
    return (
        OutOfOrderPeriod.objects.filter(room_id=room_id, start_date__lte=on_date)
        .filter(Q(end_date__isnull=True) | Q(end_date__gt=on_date))
        .order_by("-start_date")
        .first()
    )


def room_status(room, *, on_date=None, checked_in_by_room=None, ooo_by_room=None):
    on_date = on_date or business_today()
    if ooo_by_room is not None:
        if room.id in ooo_by_room:
            return "out_of_order"
    elif active_ooo_for_room(room.id, on_date):
        return "out_of_order"

    if checked_in_by_room is not None:
        if room.id in checked_in_by_room:
            return "occupied"
    elif Reservation.objects.filter(
        room_id=room.id, status=ReservationStatus.CHECKED_IN
    ).exists():
        return "occupied"
    return "available"


def arrival_today_reservation(room, on_date=None):
    on_date = on_date or business_today()
    return (
        Reservation.objects.filter(
            room_id=room.id,
            status=ReservationStatus.CONFIRMED,
            check_in=on_date,
        )
        .select_related("guest")
        .first()
    )


def current_reservation(room):
    return (
        Reservation.objects.filter(
            room_id=room.id, status=ReservationStatus.CHECKED_IN
        )
        .select_related("guest")
        .first()
    )


def next_reservation(room, on_date=None):
    on_date = on_date or business_today()
    return (
        Reservation.objects.filter(
            room_id=room.id,
            status=ReservationStatus.CONFIRMED,
            check_in__gt=on_date,
        )
        .select_related("guest")
        .order_by("check_in")
        .first()
    )


def room_busy(room, on_date=None):
    on_date = on_date or business_today()
    return Reservation.objects.filter(
        room=room,
        status__in=(ReservationStatus.CONFIRMED, ReservationStatus.CHECKED_IN),
        check_out__gt=on_date,
    ).exists()


def room_can_delete(room):
    if Reservation.objects.filter(room=room).exists():
        return False
    if ReservationSegment.objects.filter(room=room).exists():
        return False
    if RoomMove.objects.filter(Q(from_room=room) | Q(to_room=room)).exists():
        return False
    return True


def prefetch_rooms_list(property, on_date=None):
    on_date = on_date or business_today()
    ooo_qs = OutOfOrderPeriod.objects.filter(
        start_date__lte=on_date,
    ).filter(Q(end_date__isnull=True) | Q(end_date__gt=on_date))

    return (
        Room.objects.filter(property=property)
        .select_related("room_type", "floor", "housekeeping")
        .prefetch_related(
            Prefetch("out_of_order_periods", queryset=ooo_qs, to_attr="_active_ooo"),
        )
        .order_by("number")
    )


def status_maps(rooms, on_date=None):
    on_date = on_date or business_today()
    room_ids = [r.id for r in rooms]
    checked_in_ids = set(
        Reservation.objects.filter(
            room_id__in=room_ids,
            status=ReservationStatus.CHECKED_IN,
        ).values_list("room_id", flat=True)
    )
    ooo_ids = set(
        OutOfOrderPeriod.objects.filter(
            room_id__in=room_ids,
            start_date__lte=on_date,
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gt=on_date))
        .values_list("room_id", flat=True)
    )
    arrivals = {
        r.room_id: r
        for r in Reservation.objects.filter(
            room_id__in=room_ids,
            status=ReservationStatus.CONFIRMED,
            check_in=on_date,
        ).select_related("guest")
    }
    return checked_in_ids, ooo_ids, arrivals


def count_by_status(property, on_date=None):
    on_date = on_date or business_today()
    rooms = list(prefetch_rooms_list(property, on_date))
    checked_in_ids, ooo_ids, _ = status_maps(rooms, on_date)
    counts = {"available": 0, "occupied": 0, "out_of_order": 0}
    for room in rooms:
        st = room_status(
            room,
            on_date=on_date,
            checked_in_by_room=checked_in_ids,
            ooo_by_room=ooo_ids,
        )
        counts[st] = counts.get(st, 0) + 1
    return counts, len(rooms)


def grouped_room_rows(property, status_filter="", on_date=None):
    on_date = on_date or business_today()
    rooms = list(prefetch_rooms_list(property, on_date))
    checked_in_ids, ooo_ids, arrivals = status_maps(rooms, on_date)

    rows = []
    for room in rooms:
        st = room_status(
            room,
            on_date=on_date,
            checked_in_by_room=checked_in_ids,
            ooo_by_room=ooo_ids,
        )
        if status_filter and st != status_filter:
            continue
        hk = None
        if not room.room_type.is_hall:
            hk = getattr(room, "housekeeping", None)
        ooo = None
        if hasattr(room, "_active_ooo") and room._active_ooo:
            ooo = room._active_ooo[0]
        elif room.id in ooo_ids:
            ooo = active_ooo_for_room(room.id, on_date)
        rows.append(
            {
                "room": room,
                "status": st,
                "arrival_today": arrivals.get(room.id),
                "current": (
                    current_reservation(room) if room.id in checked_in_ids else None
                ),
                "next": None,
                "ooo": ooo,
                "hk": hk,
                "type_locked": room_busy(room, on_date),
                "can_delete": room_can_delete(room),
            }
        )

    for row in rows:
        if not row["current"] and not row["arrival_today"] and not row["ooo"]:
            row["next"] = next_reservation(row["room"], on_date)

    types = RoomType.objects.filter(property=property).order_by("sort_order", "code")
    groups = []
    for rt in types:
        group_rows = [r for r in rows if r["room"].room_type_id == rt.id]
        if not group_rows and status_filter:
            continue
        type_rooms_all = Room.objects.filter(property=property, room_type=rt)
        free = 0
        for rm in type_rooms_all:
            st = room_status(
                rm,
                on_date=on_date,
                checked_in_by_room=checked_in_ids,
                ooo_by_room=ooo_ids,
            )
            if st == "available":
                free += 1
        groups.append(
            {
                "room_type": rt,
                "rows": group_rows,
                "total_count": type_rooms_all.count(),
                "free_count": free,
            }
        )
    return groups, rows