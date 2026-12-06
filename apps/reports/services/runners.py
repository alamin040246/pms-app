from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from apps.analytics.services.stats import ACTIVE_STATUSES, PropertyAnalytics
from apps.audit.models import AuditEvent
from apps.finance.models import Expense, ExpenseCategory
from apps.finance.services.pnl import _purchase_total
from apps.guests.models import Guest
from apps.inventory.models import Room, RoomType
from apps.maintenance.models import MaintenanceTicket, TicketPriority
from apps.reservations.models import (
    BookingSource,
    Folio,
    FolioLine,
    FolioLineType,
    PaymentMethod,
    Reservation,
    ReservationStatus,
)
from apps.reservations.services.availability import room_is_free
from apps.reservations.services.folio import balance_due_for_reservation, reservation_nights
from apps.reservations.services.stay_lists import (
    arrivals_today,
    departures_today,
    in_house,
)
from apps.stock.models import (
    Purchase,
    StockItem,
    StockItemType,
    StockMovement,
    StockMovementType,
    Supplier,
)

from apps.reports.services import format as fmt
from apps.reports.services.catalog import ReportDef, get_report

OVERRIDE_ACTIONS = (
    "Rate override",
    "Discount",
    "Refund",
    "Refund / folio reversal",
    "Folio reversal",
    "Folio correction",
    "Folio adjustment",
    "Check-out with balance",
    "Request declined",
)

TYPE_LABEL = dict(StockItemType.choices)
STATUS_LABEL = dict(ReservationStatus.choices)
SOURCE_LABEL = dict(BookingSource.choices)


@dataclass
class ReportOutput:
    columns: list[str]
    rows: list[list]


def run_report(
    property,
    report_id: str,
    *,
    today: date | None = None,
    start: date | None = None,
    end: date | None = None,
) -> ReportOutput | None:
    defn = get_report(report_id)
    if not defn:
        return None
    today = today or timezone.localdate()
    runner = _RUNNERS.get(report_id)
    if not runner:
        return None
    return runner(property, defn, today=today, start=start, end=end)


def _ticket_where(ticket: MaintenanceTicket) -> str:
    if ticket.room_id:
        return f"Room {ticket.room.number}"
    return ticket.area or "—"


def _folio_balance(res: Reservation) -> Decimal:
    try:
        folio = res.folio
    except Folio.DoesNotExist:
        folio, _ = Folio.objects.get_or_create(reservation=res)
    return balance_due_for_reservation(folio, res)


def _run_arrivals(property, _defn, *, today, **_kw) -> ReportOutput:
    cols = [
        "Date",
        "Guest",
        "Room type",
        "Room",
        "Nights",
        "Source",
        "Balance",
    ]
    rows = []
    for res in arrivals_today(property, today):
        rows.append(
            [
                fmt.short_date(res.check_in),
                res.guest.name,
                res.room_type.name,
                res.room.number,
                reservation_nights(res),
                res.get_source_display(),
                fmt.money(_folio_balance(res)),
            ]
        )
    return ReportOutput(cols, rows)


def _run_departures(property, _defn, *, today, **_kw) -> ReportOutput:
    cols = ["Room", "Guest", "Balance due", "Check-out"]
    rows = []
    for res in departures_today(property, today):
        status = (
            "Left"
            if res.status == ReservationStatus.CHECKED_OUT
            else "By 12:00"
        )
        rows.append(
            [
                res.room.number,
                res.guest.name,
                fmt.money(_folio_balance(res)),
                status,
            ]
        )
    return ReportOutput(cols, rows)


def _run_inhouse(property, _defn, *, today, **_kw) -> ReportOutput:
    cols = ["Room", "Guest", "Departure", "Balance"]
    rows = []
    for res in sorted(in_house(property), key=lambda r: r.room.number):
        rows.append(
            [
                res.room.number,
                res.guest.name,
                fmt.short_date(res.check_out),
                fmt.money(_folio_balance(res)),
            ]
        )
    return ReportOutput(cols, rows)


def _run_avail(property, _defn, *, today, **_kw) -> ReportOutput:
    days = [today + timedelta(days=i) for i in range(14)]
    col_heads = []
    for d in days:
        dow = d.strftime("%a")[:2]
        try:
            day_n = d.strftime("%#d")
        except ValueError:
            day_n = str(d.day)
        col_heads.append(f"{dow} {day_n}")
    cols = ["Room type", *col_heads]
    rows = []
    room_types = RoomType.objects.filter(property=property).order_by(
        "sort_order", "code"
    )
    rooms_by_type: dict[int, list[Room]] = defaultdict(list)
    for room in Room.objects.filter(property=property).select_related("room_type"):
        rooms_by_type[room.room_type_id].append(room)
    for rt in room_types:
        cells = [rt.name]
        type_rooms = rooms_by_type.get(rt.id, [])
        for d in days:
            night_end = d + timedelta(days=1)
            if rt.is_hall:
                free_any = any(
                    room_is_free(room, d, night_end) for room in type_rooms
                )
                cells.append("Free" if free_any else "Booked")
            else:
                free_n = sum(
                    1
                    for room in type_rooms
                    if room_is_free(room, d, night_end)
                )
                cells.append(free_n)
        rows.append(cells)
    return ReportOutput(cols, rows)


def _run_mntopen(property, _defn, *, today, **_kw) -> ReportOutput:
    cols = ["Ticket", "Where", "What", "Problem", "Priority", "Open for"]
    tickets = list(
        MaintenanceTicket.objects.filter(property=property, is_open=True)
        .select_related("room")
        .order_by("-priority", "reported_at")
    )
    tickets.sort(
        key=lambda t: (
            0 if t.priority == TicketPriority.URGENT else 1,
            t.reported_at,
        )
    )
    rows = []
    for t in tickets:
        days = max(0, (today - t.reported_at.date()).days)
        rows.append(
            [
                t.number,
                _ticket_where(t),
                t.item,
                t.problem,
                "Urgent" if t.priority == TicketPriority.URGENT else "Normal",
                fmt.plural(days, "day"),
            ]
        )
    return ReportOutput(cols, rows)


def _run_occdate(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = [
        "Date",
        "Rooms sold",
        "Occupancy",
        "ADR",
        "RevPAR",
        "Revenue",
    ]
    analytics = PropertyAnalytics(property, window_start=start, window_end=end)
    rows = []
    for st in analytics.daily_series(start, end):
        rows.append(
            [
                fmt.short_date(st.day),
                st.sold,
                fmt.pct(st.occ),
                fmt.money(st.adr),
                fmt.money(st.revpar),
                fmt.money(st.rev),
            ]
        )
    return ReportOutput(cols, rows)


def _run_rtperf(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Room type", "Rooms sold", "Occupancy", "ADR", "Revenue"]
    analytics = PropertyAnalytics(property, window_start=start, window_end=end)
    rows = []
    for row in analytics.room_type_rows(start, end):
        st = row["stats"]
        rows.append(
            [
                row["room_type"].name,
                st.sold,
                fmt.pct(st.occ),
                fmt.money(st.adr),
                fmt.money(st.rev),
            ]
        )
    hall_days, hall_rev = analytics.hall_metrics(start, end)
    rows.append(
        [
            "Event Hall (days)",
            hall_days,
            "—",
            "—",
            fmt.money(hall_rev),
        ]
    )
    return ReportOutput(cols, rows)


def _run_adr(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Week", "ADR", "RevPAR", "Occupancy"]
    analytics = PropertyAnalytics(property, window_start=start, window_end=end)
    rows = []
    d = start
    while d <= end:
        week_end = min(d + timedelta(days=6), end)
        st = analytics.range_stat(d, week_end)
        rows.append(
            [
                f"{fmt.short_date(d)} – {fmt.short_date(week_end)}",
                fmt.money(st.adr),
                fmt.money(st.revpar),
                fmt.pct(st.occ),
            ]
        )
        d = d + timedelta(days=7)
    return ReportOutput(cols, rows)


def _run_cxns(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Code", "Guest", "Stay", "Status", "Source", "Value lost"]
    qs = Reservation.objects.filter(property=property).filter(
        Q(
            status=ReservationStatus.CANCELLED,
            cancelled_at__date__gte=start,
            cancelled_at__date__lte=end,
        )
        | Q(
            status=ReservationStatus.NO_SHOW,
            check_in__gte=start,
            check_in__lte=end,
        )
    ).select_related("guest")
    rows = []
    for r in qs:
        rows.append(
            [
                r.code,
                r.guest.name,
                f"{fmt.short_date(r.check_in)} → {fmt.short_date(r.check_out)}",
                STATUS_LABEL.get(r.status, r.status),
                r.get_source_display(),
                fmt.money(r.nightly_rate * reservation_nights(r)),
            ]
        )
    return ReportOutput(cols, rows)


def _run_source(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Source", "Bookings", "Room nights", "Revenue", "Share of revenue"]
    buckets = {k.value: {"n": 0, "nights": 0, "rev": Decimal("0")} for k in BookingSource}
    qs = Reservation.objects.filter(
        property=property,
        status__in=ACTIVE_STATUSES,
        check_in__gte=start,
        check_in__lte=end,
    )
    for r in qs:
        b = buckets.get(r.source) or buckets[BookingSource.OTHER.value]
        b["n"] += 1
        b["nights"] += reservation_nights(r)
        b["rev"] += r.nightly_rate * reservation_nights(r)
    tot = sum((x["rev"] for x in buckets.values()), Decimal("0"))
    rows = []
    for key, label in SOURCE_LABEL.items():
        x = buckets[key]
        rows.append(
            [
                label,
                x["n"],
                x["nights"],
                fmt.money(x["rev"]),
                fmt.pct(float(x["rev"] / tot) if tot else 0, 1),
            ]
        )
    return ReportOutput(cols, rows)


def _run_overrides(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["When", "Who", "Action", "Booking", "Before", "After", "Reason"]
    rows: list[list] = []
    events = AuditEvent.objects.filter(
        property=property,
        action__in=OVERRIDE_ACTIONS,
        at__date__gte=start,
        at__date__lte=end,
    ).select_related("actor")
    for a in events:
        who = a.actor_name or (a.actor.display_name if a.actor_id else "—")
        rows.append(
            [
                fmt.stamp(a.at),
                who,
                a.action,
                a.entity_id,
                a.before_value,
                a.after_value,
                a.reason,
            ]
        )
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    end_dt = timezone.make_aware(datetime.combine(end, time.max))
    disc = FolioLine.objects.filter(
        folio__reservation__property=property,
        is_discount=True,
        undone=False,
        posted_at__gte=start_dt,
        posted_at__lte=end_dt,
    ).select_related("folio__reservation", "posted_by")
    for line in disc:
        res = line.folio.reservation
        who = (
            line.posted_by.display_name
            if line.posted_by_id
            else "—"
        )
        rows.append(
            [
                fmt.stamp(line.posted_at),
                who,
                "Discount",
                res.code,
                "",
                fmt.money(line.amount),
                line.reason or line.description,
            ]
        )
    rows.sort(key=lambda r: r[0], reverse=True)
    return ReportOutput(cols, rows)


def _run_repeat(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Guest type", "Stays", "Room revenue", "Share of revenue"]
    first_ci: dict[int, date] = {}
    for res in (
        Reservation.objects.filter(
            property=property,
            status__in=(
                ReservationStatus.CHECKED_IN,
                ReservationStatus.CHECKED_OUT,
            ),
        )
        .order_by("check_in")
        .only("guest_id", "check_in")
    ):
        if res.guest_id not in first_ci:
            first_ci[res.guest_id] = res.check_in
    n_n = n_r = 0
    r_n = r_r = Decimal("0")
    for res in Reservation.objects.filter(
        property=property,
        status__in=(
            ReservationStatus.CHECKED_IN,
            ReservationStatus.CHECKED_OUT,
        ),
        check_in__gte=start,
        check_in__lte=end,
    ):
        val = res.nightly_rate * reservation_nights(res)
        if first_ci.get(res.guest_id) == res.check_in:
            n_n += 1
            r_n += val
        else:
            n_r += 1
            r_r += val
    tot = r_n + r_r
    return ReportOutput(
        cols,
        [
            [
                "New guests",
                n_n,
                fmt.money(r_n),
                fmt.pct(float(r_n / tot) if tot else 0, 1),
            ],
            [
                "Returning guests",
                n_r,
                fmt.money(r_r),
                fmt.pct(float(r_r / tot) if tot else 0, 1),
            ],
        ],
    )


def _run_topguests(property, _defn, **_kw) -> ReportOutput:
    cols = ["Guest", "Company", "Stays", "Nights", "Lifetime revenue"]
    stats: dict[int, dict] = defaultdict(
        lambda: {"stays": 0, "nights": 0, "rev": Decimal("0")}
    )
    for res in Reservation.objects.filter(
        property=property,
        status__in=(
            ReservationStatus.CHECKED_IN,
            ReservationStatus.CHECKED_OUT,
        ),
    ).select_related("guest"):
        s = stats[res.guest_id]
        s["stays"] += 1
        n = reservation_nights(res)
        s["nights"] += n
        s["rev"] += res.nightly_rate * n
    guests = {
        g.id: g
        for g in Guest.objects.filter(
            property=property, id__in=list(stats.keys())
        )
    }
    ranked = sorted(stats.items(), key=lambda x: x[1]["rev"], reverse=True)[:20]
    rows = []
    for gid, s in ranked:
        g = guests.get(gid)
        if not g:
            continue
        rows.append(
            [
                g.name,
                g.company or "—",
                s["stays"],
                s["nights"],
                fmt.money(s["rev"]),
            ]
        )
    return ReportOutput(cols, rows)


def _run_payin(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = [
        "When",
        "Booking",
        "Guest",
        "Method",
        "TrxID",
        "Amount",
        "Taken by",
    ]
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    end_dt = timezone.make_aware(datetime.combine(end, time.max))
    lines = FolioLine.objects.filter(
        folio__reservation__property=property,
        line_type=FolioLineType.PAYMENT,
        undone=False,
        posted_at__gte=start_dt,
        posted_at__lte=end_dt,
    ).select_related("folio__reservation__guest", "posted_by")
    rows_data = []
    tot: dict[str, Decimal] = defaultdict(Decimal)
    for line in lines:
        res = line.folio.reservation
        method = line.payment_method or PaymentMethod.CASH
        label = method
        if line.is_refund:
            label += " · refund"
        elif line.is_reversal:
            label += " · reversal"
        tot[method] += line.amount
        who = line.posted_by.display_name if line.posted_by_id else "—"
        rows_data.append(
            (
                line.posted_at,
                [
                    line.posted_at,
                    res.code,
                    res.guest.name,
                    label,
                    line.transaction_id or "—",
                    line.amount,
                    who,
                ],
            )
        )
    rows_data.sort(key=lambda x: x[0], reverse=True)
    rows = []
    for _, row in rows_data:
        row[0] = fmt.stamp(row[0])
        row[5] = fmt.money(row[5])
        rows.append(row)
    if rows:
        for method in (PaymentMethod.CASH, PaymentMethod.BKASH):
            rows.append(
                [
                    f"Total · {method}",
                    "",
                    "",
                    "",
                    "",
                    fmt.money(tot.get(method, Decimal("0"))),
                    "",
                ]
            )
    return ReportOutput(cols, rows)


def _run_payout(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Paid on", "Ref", "Paid to", "For", "Method", "TrxID", "Amount"]
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    end_dt = timezone.make_aware(datetime.combine(end, time.max))
    raw: list[tuple[datetime, list]] = []
    tot: dict[str, Decimal] = defaultdict(Decimal)

    purchases = Purchase.objects.filter(
        property=property, is_voided=False, is_paid=True
    ).select_related("supplier").prefetch_related("lines", "refunds")
    for p in purchases:
        if not p.paid_at or not (start_dt <= p.paid_at <= end_dt):
            continue
        amt = p.paid_total if p.paid_total is not None else _purchase_total(p)
        method = p.pay_method or "Cash"
        tot[method] += amt
        raw.append(
            (
                p.paid_at,
                [
                    p.paid_at,
                    p.number,
                    p.supplier.name,
                    "Stock purchase",
                    method,
                    p.pay_transaction_id or "—",
                    amt,
                ],
            )
        )
        for ref in p.refunds.all():
            if not (start_dt <= ref.at <= end_dt):
                continue
            tot[ref.method] -= ref.amount
            raw.append(
                (
                    ref.at,
                    [
                        ref.at,
                        p.number,
                        p.supplier.name,
                        "Money back from supplier",
                        ref.method,
                        ref.transaction_id or "—",
                        -ref.amount,
                    ],
                )
            )

    cat_labels = dict(ExpenseCategory.choices)
    for exp in Expense.objects.filter(
        property=property, is_voided=False, is_paid=True
    ):
        if not exp.paid_at or not (start_dt <= exp.paid_at <= end_dt):
            continue
        method = exp.pay_method or "Cash"
        tot[method] += exp.amount
        raw.append(
            (
                exp.paid_at,
                [
                    exp.paid_at,
                    exp.number,
                    exp.payee or "—",
                    cat_labels.get(exp.category, exp.category),
                    method,
                    exp.pay_transaction_id or "—",
                    exp.amount,
                ],
            )
        )

    raw.sort(key=lambda x: x[0], reverse=True)
    rows = []
    for _, row in raw:
        row[0] = fmt.short_date(row[0].date())
        row[6] = fmt.money(row[6])
        rows.append(row)
    if rows:
        for method in ("Cash", "bKash"):
            rows.append(
                ["Total · " + method, "", "", "", "", "", fmt.money(tot.get(method, Decimal("0")))]
            )
    return ReportOutput(cols, rows)


def _run_expcat(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Category", "Records", "Amount", "Unpaid"]
    rows = []
    expenses = list(
        Expense.objects.filter(
            property=property,
            is_voided=False,
            date__gte=start,
            date__lte=end,
        )
    )
    for cat, label in ExpenseCategory.choices:
        xs = [e for e in expenses if e.category == cat]
        if not xs:
            continue
        amt = sum((e.amount for e in xs), Decimal("0"))
        unpaid = sum((e.amount for e in xs if not e.is_paid), Decimal("0"))
        rows.append([label, len(xs), fmt.money(amt), fmt.money(unpaid)])
    return ReportOutput(cols, rows)


def _run_posup(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Supplier", "Purchases", "Value", "Still unpaid"]
    rows = []
    for sp in Supplier.objects.filter(property=property):
        ps = list(
            Purchase.objects.filter(
                property=property,
                supplier=sp,
                is_voided=False,
                order_date__gte=start,
                order_date__lte=end,
            ).prefetch_related("lines")
        )
        if not ps:
            continue
        val = sum((_purchase_total(p) for p in ps), Decimal("0"))
        unpaid = sum(
            (_purchase_total(p) for p in ps if not p.is_paid),
            Decimal("0"),
        )
        rows.append([sp.name, len(ps), fmt.money(val), fmt.money(unpaid)])
    return ReportOutput(cols, rows)


def _run_poitem(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Type", "Item", "Quantity", "Value"]
    agg: dict[int, dict] = defaultdict(lambda: {"q": Decimal("0"), "v": Decimal("0")})
    purchases = Purchase.objects.filter(
        property=property,
        is_voided=False,
        order_date__gte=start,
        order_date__lte=end,
    ).prefetch_related("lines__stock_item")
    for p in purchases:
        for line in p.lines.all():
            a = agg[line.stock_item_id]
            a["q"] += line.qty_ordered
            a["v"] += line.qty_ordered * line.unit_cost
            a["item"] = line.stock_item
    items = sorted(agg.values(), key=lambda x: x["item"].item_type)
    rows = []
    for x in items:
        it = x["item"]
        rows.append(
            [
                TYPE_LABEL.get(it.item_type, it.item_type),
                it.name,
                x["q"],
                fmt.money(x["v"]),
            ]
        )
    return ReportOutput(cols, rows)


def _run_stockmv(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = [
        "Item",
        "Receipts",
        "Used at check-in",
        "Sold to guests",
        "Written off",
        "Adjustments",
        "On hand now",
    ]
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    end_dt = timezone.make_aware(datetime.combine(end, time.max))
    rows = []
    for item in StockItem.objects.filter(property=property).order_by("name"):
        ms = StockMovement.objects.filter(
            stock_item=item,
            at__gte=start_dt,
            at__lte=end_dt,
        )

        def sum_type(t):
            return ms.filter(movement_type=t).aggregate(s=Sum("quantity"))["s"] or Decimal(
                "0"
            )

        rows.append(
            [
                item.name,
                sum_type(StockMovementType.RECEIPT),
                sum_type(StockMovementType.USAGE),
                sum_type(StockMovementType.SALE),
                sum_type(StockMovementType.WRITEOFF),
                sum_type(StockMovementType.ADJUSTMENT),
                item.qty_on_hand,
            ]
        )
    return ReportOutput(cols, rows)


def _run_mntroom(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = ["Room or area", "Repairs", "What was fixed", "Cost"]
    agg: dict[str, dict] = defaultdict(
        lambda: {"t": set(), "items": set(), "v": Decimal("0")}
    )
    expenses = Expense.objects.filter(
        property=property,
        is_voided=False,
        category=ExpenseCategory.MAINT,
        date__gte=start,
        date__lte=end,
        ticket__isnull=False,
    ).select_related("ticket__room")
    for exp in expenses:
        t = exp.ticket
        k = _ticket_where(t)
        agg[k]["t"].add(t.id)
        agg[k]["items"].add(t.item)
        agg[k]["v"] += exp.amount
    ranked = sorted(agg.items(), key=lambda x: x[1]["v"], reverse=True)
    rows = []
    for k, x in ranked:
        rows.append(
            [
                k,
                len(x["t"]),
                ", ".join(sorted(x["items"])),
                fmt.money(x["v"]),
            ]
        )
    return ReportOutput(cols, rows)


def _run_mntitem(property, _defn, *, start, end, **_kw) -> ReportOutput:
    cols = [
        "Item",
        "Reported",
        "Closed",
        "Still open",
        "Avg days to close",
        "Cost",
    ]
    tickets = list(
        MaintenanceTicket.objects.filter(
            property=property,
            reported_at__date__gte=start,
            reported_at__date__lte=end,
        )
    )
    by_item: dict[str, list[MaintenanceTicket]] = defaultdict(list)
    for t in tickets:
        by_item[t.item].append(t)
    rows = []
    for item, group in sorted(by_item.items()):
        if not group:
            continue
        closed = [t for t in group if not t.is_open]
        open_n = sum(1 for t in group if t.is_open)
        avg_days = "—"
        if closed:
            total_d = 0
            for t in closed:
                if t.closed_at:
                    total_d += (t.closed_at.date() - t.reported_at.date()).days
            avg_days = f"{total_d / len(closed):.1f}"
        cost = Decimal("0")
        for t in group:
            cost += t.expenses.filter(is_voided=False).aggregate(
                s=Sum("amount")
            )["s"] or Decimal("0")
        rows.append(
            [
                item,
                len(group),
                len(closed),
                open_n,
                avg_days,
                fmt.money(cost),
            ]
        )
    return ReportOutput(cols, rows)


_RUNNERS = {
    "arrivals": _run_arrivals,
    "departures": _run_departures,
    "inhouse": _run_inhouse,
    "avail": _run_avail,
    "mntopen": _run_mntopen,
    "occdate": _run_occdate,
    "rtperf": _run_rtperf,
    "adr": _run_adr,
    "cxns": _run_cxns,
    "source": _run_source,
    "overrides": _run_overrides,
    "repeat": _run_repeat,
    "topguests": _run_topguests,
    "payin": _run_payin,
    "payout": _run_payout,
    "expcat": _run_expcat,
    "posup": _run_posup,
    "poitem": _run_poitem,
    "stockmv": _run_stockmv,
    "mntroom": _run_mntroom,
    "mntitem": _run_mntitem,
}