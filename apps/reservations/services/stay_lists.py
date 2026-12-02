from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Count
from django.utils import timezone

from apps.reservations.models import Folio, FolioStatus, Reservation, ReservationStatus
from apps.reservations.services.folio import balance_due_for_reservation, reservation_nights


STAY_TABS = ("arrivals", "inhouse", "departures", "owed")


@dataclass
class StayListRow:
    reservation: Reservation
    balance_due: Decimal
    guest_stays: int
    nights: int
    nights_remaining: int | None = None


def today_local():
    return timezone.localdate()


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def reservation_matches_query(reservation: Reservation, query: str) -> bool:
    q = (query or "").strip().lower()
    if not q:
        return True
    qd = _digits(q)
    guest = reservation.guest
    if q in guest.name.lower():
        return True
    if q == reservation.code.lower():
        return True
    if (reservation.room.number or "").lower() == q:
        return True
    if len(qd) >= 3 and qd in _digits(guest.phone or ""):
        return True
    return False


def _base_qs(property):
    return (
        Reservation.objects.filter(property=property)
        .select_related("guest", "room", "room_type", "folio", "room__housekeeping")
        .order_by()
    )


def guest_stay_counts(property, guest_ids: list[int]) -> dict[int, int]:
    if not guest_ids:
        return {}
    tallies = (
        Reservation.objects.filter(
            property=property,
            guest_id__in=guest_ids,
            status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CHECKED_OUT),
        )
        .values("guest_id")
        .annotate(stays=Count("id"))
    )
    return {row["guest_id"]: row["stays"] for row in tallies}


def _attach_stays(property, reservations: list[Reservation]) -> dict[int, int]:
    guest_ids = list({r.guest_id for r in reservations})
    return guest_stay_counts(property, guest_ids)


def _rows_for_reservations(
    property,
    reservations: list[Reservation],
    *,
    today,
    with_nights_remaining: bool = False,
) -> list[StayListRow]:
    counts = _attach_stays(property, reservations)
    out: list[StayListRow] = []
    for reservation in reservations:
        try:
            folio = reservation.folio
        except Folio.DoesNotExist:
            folio, _ = Folio.objects.get_or_create(reservation=reservation)
        due = balance_due_for_reservation(folio, reservation)
        nights_left = None
        if with_nights_remaining:
            nights_left = max(0, (reservation.check_out - today).days)
        out.append(
            StayListRow(
                reservation=reservation,
                balance_due=due,
                guest_stays=counts.get(reservation.guest_id, 0),
                nights=reservation_nights(reservation),
                nights_remaining=nights_left,
            )
        )
    return out


def arrivals_today(property, today=None) -> list[Reservation]:
    today = today or today_local()
    rows = list(
        _base_qs(property).filter(
            check_in=today,
            status__in=(ReservationStatus.CONFIRMED, ReservationStatus.CHECKED_IN),
        )
    )
    rows.sort(
        key=lambda r: (
            0 if r.status == ReservationStatus.CONFIRMED else 1,
            r.room.number,
        )
    )
    return rows


def in_house(property, *, sort: str = "dep", today=None) -> list[Reservation]:
    today = today or today_local()
    qs = _base_qs(property).filter(status=ReservationStatus.CHECKED_IN)
    if sort == "room":
        qs = qs.order_by("room__number")
    else:
        qs = qs.order_by("check_out", "room__number")
    return list(qs)


def departures_today(property, today=None) -> list[Reservation]:
    today = today or today_local()
    rows = list(
        _base_qs(property).filter(
            check_out=today,
            status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CHECKED_OUT),
        )
    )
    rows.sort(
        key=lambda r: (
            0 if r.status == ReservationStatus.CHECKED_IN else 1,
            r.room.number,
        )
    )
    return rows


def still_owed(property) -> list[Reservation]:
    candidates = list(
        _base_qs(property).filter(
            status=ReservationStatus.CHECKED_OUT,
            folio__status=FolioStatus.OPEN,
        )
    )
    owed: list[Reservation] = []
    for reservation in candidates:
        try:
            folio = reservation.folio
        except Folio.DoesNotExist:
            folio, _ = Folio.objects.get_or_create(reservation=reservation)
        if balance_due_for_reservation(folio, reservation) > 0:
            owed.append(reservation)
    owed.sort(key=lambda r: r.check_out, reverse=True)
    return owed


def filter_reservations(reservations: list[Reservation], query: str) -> list[Reservation]:
    if not (query or "").strip():
        return reservations
    return [r for r in reservations if reservation_matches_query(r, query)]


def tab_counts(property, today=None) -> dict[str, int]:
    today = today or today_local()
    owed_n = len(still_owed(property))
    return {
        "arrivals": len(arrivals_today(property, today)),
        "inhouse": Reservation.objects.filter(
            property=property, status=ReservationStatus.CHECKED_IN
        ).count(),
        "departures": Reservation.objects.filter(
            property=property,
            check_out=today,
            status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CHECKED_OUT),
        ).count(),
        "owed": owed_n,
    }


def build_stay_panel(
    property,
    *,
    tab: str,
    query: str = "",
    sort: str = "dep",
    today=None,
) -> dict:
    today = today or today_local()
    if tab not in STAY_TABS:
        tab = "arrivals"
    counts = tab_counts(property, today)
    if tab == "owed" and counts["owed"] == 0:
        tab = "departures"

    arrivals = arrivals_today(property, today)
    inhouse = in_house(property, sort=sort, today=today)
    departures = departures_today(property, today)
    owed = still_owed(property) if counts["owed"] else []

    arrivals = filter_reservations(arrivals, query)
    inhouse = filter_reservations(inhouse, query)
    departures = filter_reservations(departures, query)
    owed = filter_reservations(owed, query)

    lists = {
        "arrivals": _rows_for_reservations(property, arrivals, today=today),
        "inhouse": _rows_for_reservations(
            property, inhouse, today=today, with_nights_remaining=True
        ),
        "departures": _rows_for_reservations(property, departures, today=today),
        "owed": _rows_for_reservations(property, owed, today=today),
    }
    active_rows = lists[tab]
    total_in_tab = len(
        {
            "arrivals": arrivals,
            "inhouse": inhouse,
            "departures": departures,
            "owed": owed,
        }[tab]
    )
    any_in_lists = bool(
        arrivals or inhouse or departures or (owed if counts["owed"] else [])
    )

    return {
        "tab": tab,
        "sort": sort,
        "search_query": query,
        "today": today,
        "counts": counts,
        "show_owed_tab": counts["owed"] > 0,
        "rows": active_rows,
        "total_in_tab": total_in_tab,
        "any_in_lists": any_in_lists,
    }