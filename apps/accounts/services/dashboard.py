from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import F, Q, Sum
from django.urls import reverse
from django.utils import timezone

from apps.analytics.services.periods import resolve_period
from apps.analytics.services.stats import PropertyAnalytics
from apps.finance.models import Expense
from apps.finance.services.pnl import compute_pnl
from apps.inventory.models import HousekeepingStatus, OutOfOrderPeriod, Room, RoomType
from apps.inventory.services.room_status import active_ooo_for_room, business_today
from apps.maintenance.models import MaintenanceTicket, TicketPriority
from apps.reservations.models import Folio, Reservation, ReservationStatus
from apps.reservations.services.folio import balance_due_for_reservation
from apps.reservations.services.stay_lists import arrivals_today, departures_today
from apps.stock.models import Purchase, PurchaseLine, StockItem


@dataclass
class DashTile:
    label: str
    value: str
    sub: str
    url: str
    hot: bool = False
    go_label: str = "View list →"


def _greeting_parts(user_name: str, now=None) -> tuple[str, str]:
    now = now or timezone.localtime()
    hour = now.hour
    part = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    name = (user_name or "there").strip()
    first = re.split(r"[\s(]", name)[0] if name else "there"
    if "@" in first:
        first = first.split("@")[0] or "there"
    return part, first


def _today_summary(*, not_in: int, arr_count: int, dep_count: int, free_tonight: int) -> str:
    if not_in:
        arr_part = f"{not_in} guest{'s' if not_in != 1 else ''} still to arrive"
    elif arr_count:
        arr_part = "Everyone has arrived"
    else:
        arr_part = "No arrivals today"
    parts = [arr_part]
    if dep_count:
        parts.append(f"{dep_count} leaving today")
    parts.append(f"{free_tonight} room{'s' if free_tonight != 1 else ''} free tonight")
    return " · ".join(parts)


def _var_pct(current: float | Decimal, previous: float | Decimal) -> float | None:
    try:
        cur = float(current)
        prev = float(previous)
    except (TypeError, ValueError):
        return None
    if prev == 0:
        return None
    return (cur - prev) / prev


def _rooms_not_ready(property, today: date) -> list[Room]:
    arrivals = arrivals_today(property, today)
    out: list[Room] = []
    for res in arrivals:
        if not res.room_id:
            continue
        room = res.room
        if room.room_type.is_hall:
            continue
        ooo = active_ooo_for_room(room.id, today)
        hk = getattr(room, "housekeeping", None)
        oos = bool(hk and (hk.out_of_service_reason or "").strip())
        not_ready = (
            ooo
            or oos
            or (hk.status if hk else HousekeepingStatus.TO_CLEAN) != HousekeepingStatus.READY
        )
        if not_ready:
            out.append(room)
    return out


def _item_on_order(property, item_id: int) -> bool:
    return PurchaseLine.objects.filter(
        purchase__property=property,
        purchase__is_voided=False,
        stock_item_id=item_id,
        qty_ordered__gt=F("qty_received"),
    ).exists()


def _guest_surname(guest) -> str:
    name = (guest.name or "").strip()
    if not name:
        return "Guest"
    parts = name.split()
    return parts[-1] if len(parts) > 1 else name


def build_rooms_tonight(property, today: date) -> dict:
    ooo_room_ids = set()
    ooo_qs = OutOfOrderPeriod.objects.filter(
        room__property=property,
        start_date__lte=today,
    ).filter(Q(end_date__isnull=True) | Q(end_date__gt=today))
    for ooo in ooo_qs.select_related("room"):
        ooo_room_ids.add(ooo.room_id)

    reservations = list(
        Reservation.objects.filter(
            property=property,
            status__in=(ReservationStatus.CONFIRMED, ReservationStatus.CHECKED_IN),
            check_in__lte=today,
            check_out__gt=today,
        ).select_related("guest", "room", "room_type")
    )
    booked_by_room: dict[int, Reservation] = {}
    hall_booked_today = False
    for res in reservations:
        if res.room_id:
            booked_by_room[res.room_id] = res
        if res.room_type.is_hall:
            hall_booked_today = True

    sellable_types = list(
        RoomType.objects.filter(property=property, is_hall=False).order_by(
            "sort_order", "code"
        )
    )
    rooms = list(
        Room.objects.filter(property=property, room_type__is_hall=False)
        .select_related("room_type", "housekeeping")
        .order_by("room_type__sort_order", "number")
    )

    cells_by_type: list[dict] = []
    total = len(rooms)
    booked = 0
    ooo_count = 0

    grid_url = reverse("reservations:grid")

    for rt in sellable_types:
        type_rooms = [r for r in rooms if r.room_type_id == rt.id]
        cells = []
        for room in type_rooms:
            res = booked_by_room.get(room.id)
            is_ooo = room.id in ooo_room_ids
            hk = getattr(room, "housekeeping", None)
            oos = bool(hk and (hk.out_of_service_reason or "").strip())
            dirty = (hk.status if hk else HousekeepingStatus.TO_CLEAN) != HousekeepingStatus.READY or oos
            if is_ooo:
                ooo_count += 1
                cells.append(
                    {
                        "room": room,
                        "kind": "ooo",
                        "label": "Out of order",
                        "url": "",
                        "dirty": False,
                        "guest": "",
                    }
                )
            elif res:
                booked += 1
                kind = "arriving" if res.status == ReservationStatus.CONFIRMED else "booked"
                cells.append(
                    {
                        "room": room,
                        "kind": kind,
                        "label": _guest_surname(res.guest),
                        "url": reverse("reservations:sheet", args=[res.pk]),
                        "dirty": dirty and not is_ooo,
                        "guest": res.guest.name,
                    }
                )
            else:
                cells.append(
                    {
                        "room": room,
                        "kind": "free",
                        "label": "Free",
                        "url": grid_url,
                        "dirty": dirty,
                        "guest": "",
                    }
                )
        if cells:
            cells_by_type.append({"room_type": rt, "cells": cells})

    free = max(0, total - booked - ooo_count)

    return {
        "groups": cells_by_type,
        "total": total,
        "booked": booked,
        "free": free,
        "ooo": ooo_count,
        "hall_booked_today": hall_booked_today,
    }


def build_dashboard_context(
    request,
    property,
    *,
    show_financial: bool,
) -> dict:
    today = business_today()
    last_week = today - timedelta(days=7)

    analytics = PropertyAnalytics(
        property, window_start=min(last_week, today), window_end=today
    )
    tonight = analytics.night_stat(today)
    lw = analytics.night_stat(last_week)

    user_name = ""
    if request.user.is_authenticated:
        user_name = getattr(request.user, "display_name", None) or request.user.email
    else:
        user_name = "Ayesha Khan"

    part, first = _greeting_parts(user_name)

    arrivals = arrivals_today(property, today)
    departures = departures_today(property, today)
    not_in = sum(1 for r in arrivals if r.status == ReservationStatus.CONFIRMED)
    unsettled = 0
    for r in departures:
        if r.status != ReservationStatus.CHECKED_IN:
            continue
        try:
            folio = r.folio
        except Folio.DoesNotExist:
            folio, _ = Folio.objects.get_or_create(reservation=r)
        if balance_due_for_reservation(folio, r) > 0:
            unsettled += 1

    not_ready = _rooms_not_ready(property, today)
    ooo_room_count = (
        OutOfOrderPeriod.objects.filter(
            room__property=property,
            start_date__lte=today,
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gt=today))
        .values("room_id")
        .distinct()
        .count()
    )
    oos_count = Room.objects.filter(
        property=property,
        room_type__is_hall=False,
        housekeeping__out_of_service_reason__gt="",
    ).count()

    open_tickets = MaintenanceTicket.objects.filter(property=property, is_open=True)
    open_count = open_tickets.count()
    urgent_count = open_tickets.filter(priority=TicketPriority.URGENT).count()

    free_tonight = max(0, tonight.sellable - tonight.sold)
    today_line = _today_summary(
        not_in=not_in,
        arr_count=len(arrivals),
        dep_count=len(departures),
        free_tonight=free_tonight,
    )

    ops_tiles = [
        DashTile(
            label="Arrivals due",
            value=str(len(arrivals)),
            sub=(
                f"{not_in} not yet in"
                if not_in
                else ("Everyone has arrived" if arrivals else "No arrivals today")
            ),
            url=f"{reverse('reservations:stay')}?tab=arrivals",
        ),
        DashTile(
            label="Departures due",
            value=str(len(departures)),
            sub=(
                f"{unsettled} unsettled"
                if unsettled
                else ("All settled" if departures else "No departures today")
            ),
            url=f"{reverse('reservations:stay')}?tab=departures",
            hot=unsettled > 0,
        ),
        DashTile(
            label="Rooms not ready",
            value=str(len(not_ready)),
            sub=(
                "Rooms " + ", ".join(r.number for r in not_ready[:6])
                + ("…" if len(not_ready) > 6 else "")
                if not_ready
                else (
                    "Every arrival has a ready room"
                    if arrivals
                    else "No arrivals waiting"
                )
            ),
            url=f"{reverse('board:index')}?filter=clean",
            hot=len(not_ready) > 0,
        ),
        DashTile(
            label="Out of order",
            value=str(ooo_room_count),
            sub=(
                "All rooms in service"
                if not ooo_room_count
                else f"Rooms out of inventory"
            )
            + (f" · {oos_count} out of service" if oos_count else ""),
            url=f"{reverse('inventory:rooms_list')}?status=out_of_order",
        ),
        DashTile(
            label="Open repairs",
            value=str(open_count),
            sub=(
                f"{urgent_count} urgent"
                if urgent_count
                else ("None urgent" if open_count else "Nothing broken")
            ),
            url=reverse("maintenance:tickets_list"),
            hot=urgent_count > 0,
        ),
    ]

    health = None
    cash_tiles: list[DashTile] = []
    profit_tile = None

    if show_financial:
        period = resolve_period("month", today=today)
        cur_pnl = compute_pnl(property, period.start, period.end)
        prev_pnl = compute_pnl(property, period.prev_start, period.prev_end)
        profit_var = _var_pct(cur_pnl.profit, prev_pnl.profit)

        profit_var_label = ""
        if profit_var is not None:
            arrow = "▲" if profit_var >= 0 else "▼"
            month_label = period.vs_label.replace("same days in ", "")
            profit_var_label = (
                f"{arrow} {abs(profit_var) * 100:.0f}% vs {month_label}"
            )

        health = {
            "occ": tonight.occ,
            "lw_occ": lw.occ,
            "adr": tonight.adr,
            "lw_adr": lw.adr,
            "available": max(0, tonight.sellable - tonight.sold),
            "sellable": tonight.sellable,
            "rev": tonight.rev,
            "lw_rev": lw.rev,
            "vs_label_week": "same days last week",
        }
        profit_tile = {
            "profit": cur_pnl.profit,
            "margin": cur_pnl.margin,
            "var_label": profit_var_label,
            "url": reverse("finance:pnl"),
            "hot": cur_pnl.profit < 0,
        }

        low_items = list(
            StockItem.objects.filter(property=property).filter(
                qty_on_hand__lte=F("reorder_level")
            )
        )
        low_open = [i for i in low_items if not _item_on_order(property, i.id)]
        low_hot = any(i.qty_on_hand <= 0 for i in low_open)

        to_rec = (
            Purchase.objects.filter(property=property, is_voided=False)
            .filter(lines__qty_ordered__gt=F("lines__qty_received"))
            .distinct()
        )
        to_rec_count = to_rec.count()
        late = to_rec.filter(expected_date__lt=today).count()

        unpaid_po = Purchase.objects.filter(
            property=property, is_voided=False, is_paid=False
        )
        unpaid_po_count = unpaid_po.count()
        overdue_po = unpaid_po.filter(expected_date__lt=today).count()

        unpaid_exp = Expense.objects.filter(
            property=property, is_voided=False, is_paid=False
        )
        exp_count = unpaid_exp.count()
        exp_total = unpaid_exp.aggregate(t=Sum("amount"))["t"] or Decimal("0")
        exp_overdue = unpaid_exp.filter(due_date__lt=today).count()

        cash_tiles = [
            DashTile(
                label="Low stock items",
                value=str(len(low_items)),
                sub=(
                    f"{len(low_open)} not bought yet"
                    if low_open
                    else ("All on the way" if low_items else "Nothing low")
                ),
                url=reverse("stock:items"),
                hot=low_hot,
            ),
            DashTile(
                label="To receive",
                value=str(to_rec_count),
                sub=(
                    f"{late} late"
                    if late
                    else ("On schedule" if to_rec_count else "Nothing on the way")
                ),
                url=f"{reverse('stock:purchases')}?purchase_status=receive",
                hot=late > 0,
            ),
            DashTile(
                label="Unpaid to suppliers",
                value=str(unpaid_po_count),
                sub=(
                    f"{overdue_po} overdue"
                    if overdue_po
                    else ("None overdue" if unpaid_po_count else "All paid")
                ),
                url=f"{reverse('stock:purchases')}?purchase_status=unpaid",
                hot=overdue_po > 0,
            ),
            DashTile(
                label="Unpaid expenses",
                value=str(exp_count),
                sub=(
                    f"{exp_overdue} overdue · ৳ {exp_total:,.0f}"
                    if exp_overdue
                    else (
                        f"৳ {exp_total:,.0f} · none overdue"
                        if exp_count
                        else "All paid"
                    )
                ),
                url=f"{reverse('finance:expenses')}?pay=unpaid",
                hot=exp_overdue > 0,
            ),
        ]

    rooms_board = build_rooms_tonight(property, today)

    return {
        "greet_part": part,
        "greet_first": first,
        "today_summary": today_line,
        "show_financial": show_financial,
        "health": health,
        "profit_tile": profit_tile,
        "ops_tiles": ops_tiles,
        "cash_tiles": cash_tiles,
        "rooms_board": rooms_board,
        "financial_note": (
            "" if show_financial else "Financial tiles are hidden for your role."
        ),
    }