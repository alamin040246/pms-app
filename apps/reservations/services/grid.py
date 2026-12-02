from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from types import SimpleNamespace

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.inventory.models import HousekeepingState, OutOfOrderPeriod, Room, RoomType
from apps.inventory.services.room_board import oos_dates_for_hk
from apps.reservations.models import Reservation, ReservationSegment, ReservationStatus

ACTIVE_STATUSES = (
    ReservationStatus.CONFIRMED,
    ReservationStatus.CHECKED_IN,
    ReservationStatus.CHECKED_OUT,
)

SPAN_CHOICES = (7, 14, 30, 60)


@dataclass(frozen=True)
class GridBar:
    reservation_id: int
    code: str
    guest_name: str
    status: str
    check_in: date
    check_out: date
    left_px: int
    width_px: int
    title: str
    search_hit: bool


@dataclass(frozen=True)
class OooBar:
    reason: str
    end_date: date | None
    left_px: int
    width_px: int
    title: str


@dataclass(frozen=True)
class OosBar:
    reason: str
    start_date: date
    end_date: date | None
    left_px: int
    width_px: int
    title: str


@dataclass(frozen=True)
class GridRow:
    room: Room
    bars: list[GridBar]
    ooo_bars: list[OooBar]
    oos_bars: list[OosBar]


@dataclass(frozen=True)
class GridGroup:
    room_type: RoomType
    rows: list[GridRow]
    free_tonight: int
    room_count: int


def today_local() -> date:
    return timezone.localdate()


def parse_span(raw: str | None) -> int:
    try:
        value = int(raw or 7)
    except (TypeError, ValueError):
        return 7
    return value if value in SPAN_CHOICES else 7


def parse_start(raw: str | None, *, fallback: date) -> date:
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


def cell_width(span: int) -> int:
    if span <= 7:
        return 118
    if span <= 14:
        return 76
    if span <= 30:
        return 48
    return 40


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def search_tokens(query: str) -> tuple[str, str]:
    q = (query or "").strip().lower()
    return q, _digits(q)


def reservation_matches(reservation: Reservation, q: str, q_digits: str) -> bool:
    if not q:
        return False
    guest = reservation.guest
    if q in reservation.code.lower():
        return True
    if q in guest.name.lower():
        return True
    if len(q_digits) >= 4 and q_digits in _digits(guest.phone):
        return True
    return False


def _bar_geometry(
    seg_from: date,
    seg_to: date,
    *,
    grid_start: date,
    span: int,
    width: int,
    is_hall: bool,
) -> tuple[int, int] | None:
    offset = 0.0 if is_hall else 0.5
    grid_end = grid_start + timedelta(days=span)
    if seg_to <= grid_start or seg_from >= grid_end:
        return None
    x0 = (seg_from - grid_start).days + offset
    x1 = (seg_to - grid_start).days + offset
    left = int(x0 * width)
    right = int(x1 * width)
    inner_w = right - left
    if inner_w < 8:
        return None
    left_px = left + 2
    width_px = max(inner_w - 4, 8)
    max_right = span * width
    if left_px + width_px > max_right:
        width_px = max(max_right - left_px, 8)
    return left_px, width_px


def _period_geometry(
    start: date,
    end: date | None,
    *,
    grid_start: date,
    span: int,
    width: int,
) -> tuple[int, int] | None:
    offset = 0.5
    grid_end = grid_start + timedelta(days=span)
    seg_to = end or grid_end
    if seg_to <= grid_start or start >= grid_end:
        return None
    x0 = max((start - grid_start).days + offset, 0.0)
    x1 = min((seg_to - grid_start).days + offset, float(span))
    left = int(x0 * width) + 1
    inner_w = int(x1 * width) - left - 1
    if inner_w < 6:
        return None
    return left, inner_w


_ooo_geometry = _period_geometry


def _segments_for(reservation: Reservation) -> list[SimpleNamespace]:
    segs = list(reservation.segments.all())
    if segs:
        return [
            SimpleNamespace(room=s.room, from_date=s.from_date, to_date=s.to_date)
            for s in segs
        ]
    return [
        SimpleNamespace(
            room=reservation.room,
            from_date=reservation.check_in,
            to_date=reservation.check_out,
        )
    ]


def _room_occupied_tonight(
    room_id: int,
    night: date,
    by_room: dict[int, list[Reservation]],
) -> bool:
    night_end = night + timedelta(days=1)
    for res in by_room.get(room_id, ()):
        if res.status not in ACTIVE_STATUSES:
            continue
        if res.check_in < night_end and res.check_out > night:
            return True
    return False


def build_grid(
    property,
    *,
    grid_start: date,
    span: int,
    type_filter: str = "",
    source_filter: str = "",
    status_filter: str = "",
    search_query: str = "",
) -> dict:
    today = today_local()
    width = cell_width(span)
    grid_end = grid_start + timedelta(days=span)
    q, q_digits = search_tokens(search_query)

    days = [grid_start + timedelta(days=i) for i in range(span)]

    room_types = list(
        RoomType.objects.filter(property=property).order_by("sort_order", "code")
    )
    if type_filter:
        room_types = [rt for rt in room_types if str(rt.pk) == type_filter]

    reservations = list(
        Reservation.objects.filter(
            property=property,
            status__in=ACTIVE_STATUSES,
            check_out__gt=grid_start,
            check_in__lt=grid_end,
        )
        .select_related("guest", "room", "room_type")
        .prefetch_related(
            Prefetch(
                "segments",
                queryset=ReservationSegment.objects.select_related("room"),
            )
        )
    )

    tonight = today
    tonight_end = tonight + timedelta(days=1)
    tonight_rows = Reservation.objects.filter(
        property=property,
        status__in=(ReservationStatus.CONFIRMED, ReservationStatus.CHECKED_IN),
        check_in__lt=tonight_end,
        check_out__gt=tonight,
    ).only("room_id")
    tonight_map: dict[int, list[Reservation]] = {}
    for res in tonight_rows:
        tonight_map.setdefault(res.room_id, []).append(res)

    ooo_qs = OutOfOrderPeriod.objects.filter(room__property=property).filter(
        Q(end_date__isnull=True) | Q(end_date__gt=grid_start),
        start_date__lt=grid_end,
    ).select_related("room")

    ooo_by_room: dict[int, list[OutOfOrderPeriod]] = {}
    for period in ooo_qs:
        ooo_by_room.setdefault(period.room_id, []).append(period)

    oos_qs = (
        HousekeepingState.objects.filter(room__property=property)
        .exclude(out_of_service_reason="")
        .select_related("room")
    )
    oos_by_room: dict[int, tuple[HousekeepingState, date, date | None]] = {}
    for hk in oos_qs:
        start, end = oos_dates_for_hk(hk, today)
        if start is None:
            continue
        if start >= grid_end or (end is not None and end <= grid_start):
            continue
        oos_by_room[hk.room_id] = (hk, start, end)

    by_room: dict[int, list[tuple[Reservation, SimpleNamespace]]] = {}
    search_hits = 0
    for res in reservations:
        if source_filter and res.source != source_filter:
            continue
        if status_filter and res.status != status_filter:
            continue
        hit = reservation_matches(res, q, q_digits)
        if q and hit:
            search_hits += 1
        for seg in _segments_for(res):
            if seg.to_date <= grid_start or seg.from_date >= grid_end:
                continue
            by_room.setdefault(seg.room.id, []).append((res, seg))

    groups: list[GridGroup] = []
    for room_type in room_types:
        rooms = list(
            Room.objects.filter(property=property, room_type=room_type).order_by(
                "number"
            )
        )
        if not rooms:
            continue
        free = 0
        if not room_type.is_hall:
            for room in rooms:
                if not _room_occupied_tonight(room.id, today, tonight_map):
                    free += 1
        else:
            free = (
                1
                if not _room_occupied_tonight(rooms[0].id, today, tonight_map)
                else 0
            )

        rows: list[GridRow] = []
        for room in rooms:
            bars: list[GridBar] = []
            for res, seg in by_room.get(room.id, ()):
                geom = _bar_geometry(
                    seg.from_date,
                    seg.to_date,
                    grid_start=grid_start,
                    span=span,
                    width=width,
                    is_hall=room_type.is_hall,
                )
                if not geom:
                    continue
                left_px, width_px = geom
                guest = res.guest.name
                hit = reservation_matches(res, q, q_digits)
                bars.append(
                    GridBar(
                        reservation_id=res.pk,
                        code=res.code,
                        guest_name=guest,
                        status=res.status,
                        check_in=res.check_in,
                        check_out=res.check_out,
                        left_px=left_px,
                        width_px=width_px,
                        title=(
                            f"{guest} · {res.check_in.strftime('%d %b')} → "
                            f"{res.check_out.strftime('%d %b')} · "
                            f"{res.get_status_display()}"
                        ),
                        search_hit=hit if q else False,
                    )
                )

            ooo_bars: list[OooBar] = []
            for period in ooo_by_room.get(room.id, ()):
                geom = _period_geometry(
                    period.start_date,
                    period.end_date,
                    grid_start=grid_start,
                    span=span,
                    width=width,
                )
                if not geom:
                    continue
                left_px, width_px = geom
                back = (
                    f" · back {period.end_date.strftime('%d %b')}"
                    if period.end_date
                    else ""
                )
                ooo_bars.append(
                    OooBar(
                        reason=period.reason,
                        end_date=period.end_date,
                        left_px=left_px,
                        width_px=width_px,
                        title=f"Out of order: {period.reason}{back}",
                    )
                )

            oos_bars: list[OosBar] = []
            oos_entry = oos_by_room.get(room.id)
            if oos_entry:
                hk, start, end = oos_entry
                geom = _period_geometry(
                    start,
                    end,
                    grid_start=grid_start,
                    span=span,
                    width=width,
                )
                if geom:
                    left_px, width_px = geom
                    reason = hk.out_of_service_reason.strip()
                    start_lbl = start.strftime("%d %b").lstrip("0")
                    range_lbl = (
                        f"{start_lbl} → {end.strftime('%d %b').lstrip('0')}"
                        if end
                        else f"from {start_lbl}"
                    )
                    oos_bars.append(
                        OosBar(
                            reason=reason,
                            start_date=start,
                            end_date=end,
                            left_px=left_px,
                            width_px=width_px,
                            title=f"Out of service: {reason} · {range_lbl}",
                        )
                    )

            rows.append(
                GridRow(room=room, bars=bars, ooo_bars=ooo_bars, oos_bars=oos_bars)
            )

        groups.append(
            GridGroup(
                room_type=room_type,
                rows=rows,
                free_tonight=free,
                room_count=len(rooms),
            )
        )

    today_index = (today - grid_start).days if grid_start <= today < grid_end else None

    return {
        "grid_start": grid_start,
        "grid_end": grid_end,
        "span": span,
        "cell_width": width,
        "days": days,
        "today": today,
        "today_index": today_index,
        "groups": groups,
        "search_query": search_query.strip(),
        "search_hits": search_hits if q else 0,
        "type_filter": type_filter,
        "source_filter": source_filter,
        "status_filter": status_filter,
        "room_types": RoomType.objects.filter(property=property).order_by(
            "sort_order", "code"
        ),
        "has_rows": any(g.rows for g in groups),
    }