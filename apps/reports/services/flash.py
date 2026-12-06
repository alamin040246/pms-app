from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from apps.analytics.services.stats import PropertyAnalytics
from apps.audit.models import AuditEvent
from apps.finance.models import CashShift, CashShiftStatus, Expense
from apps.finance.services.pnl import compute_pnl
from apps.inventory.models import Room
from apps.maintenance.models import MaintenanceTicket, TicketPriority
from apps.properties.models import PropertySettings
from apps.reservations.models import (
    FolioLine,
    Reservation,
    ReservationStatus,
)
from apps.reservations.services.folio import balance_due_for_reservation, reservation_nights

from apps.reports.services import format as fmt


@dataclass
class FlashAttention:
    label: str
    value: str


@dataclass
class FlashPreview:
    day: date
    property_name: str
    weekday: str
    verdict: str
    yesterday_revenue: Decimal
    yesterday_revenue_vs: str
    yesterday_occ: float
    yesterday_sold: int
    yesterday_sellable: int
    yesterday_adr: Decimal
    month_revenue: Decimal
    month_cost: Decimal
    month_profit: Decimal
    month_margin: Decimal
    month_occ: float
    month_profit_vs: str
    attention: list[FlashAttention] = field(default_factory=list)
    show_attention: bool = True
    all_clear: bool = False


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _vs_label(cur: Decimal, prev: Decimal, label: str) -> str:
    if not prev:
        return ""
    d = (cur - prev) / abs(prev)
    if abs(d) < 0.03:
        return f"about the same as {label}"
    if d > 0:
        return f"▲ {abs(round(d * 100))}% vs {label}"
    return f"▼ {abs(round(d * 100))}% vs {label}"


def flash_verdict(
    day: date,
    *,
    pd_net: Decimal,
    plw_net: Decimal,
    pm_profit: Decimal,
    pp_profit: Decimal,
    occ: float,
) -> str:
    wd = day.strftime("%A")
    last_wd = (day - timedelta(days=7)).strftime("%A")
    parts: list[str] = []
    if plw_net:
        d = (pd_net - plw_net) / abs(plw_net)
        if abs(d) < 0.03:
            parts.append(f"Yesterday earned about the same as last {last_wd}.")
        elif d > 0:
            parts.append(
                f"Yesterday earned {round(d * 100)}% more than last {last_wd}."
            )
        else:
            parts.append(
                f"Yesterday earned {round(-d * 100)}% less than last {last_wd}."
            )
    elif occ:
        parts.append(f"{fmt.pct(occ)} full yesterday.")
    if pm_profit < 0:
        parts.append("The month is running at a loss so far.")
    elif pp_profit:
        dm = (pm_profit - pp_profit) / abs(pp_profit)
        if abs(dm) < 0.03:
            parts.append("Month profit is about the same as last month.")
        elif dm > 0:
            parts.append(f"Month profit is {round(dm * 100)}% ahead of last month.")
        else:
            parts.append(f"Month profit is {round(-dm * 100)}% behind last month.")
    return " ".join(parts) or f"{fmt.pct(occ)} full yesterday."


def build_flash_preview(property, day: date | None = None) -> FlashPreview:
    day = day or (timezone.localdate() - timedelta(days=1))
    settings: PropertySettings = property.settings
    lw = day - timedelta(days=7)
    ms = _month_start(day)
    pm_start = ms
    pm_end = day
    lm_a = (ms - timedelta(days=1)).replace(day=1)
    span = (day - ms).days + 1
    lm_b = min(lm_a + timedelta(days=span - 1), ms - timedelta(days=1))

    pd = compute_pnl(property, day, day)
    plw = compute_pnl(property, lw, lw)
    pm = compute_pnl(property, pm_start, pm_end)
    pp = compute_pnl(property, lm_a, lm_b)

    window_start = min(day, lw, ms, lm_a)
    window_end = max(day, lw, pm_end)
    analytics = PropertyAnalytics(
        property, window_start=window_start, window_end=window_end
    )
    night = analytics.night_stat(day)
    mtd = analytics.range_stat(pm_start, pm_end)

    prev_month_name = lm_a.strftime("%B")
    vs_profit = _vs_label(pm.profit, pp.profit, f"same days in {prev_month_name}")
    vs_rev = _vs_label(pd.net, plw.net, f"last {day.strftime('%A')}")

    attention: list[FlashAttention] = []
    if settings.flash_include_exceptions:
        overdue = Expense.objects.filter(
            property=property,
            is_voided=False,
            is_paid=False,
            due_date__lt=day,
        )
        overdue_n = overdue.count()
        if overdue_n:
            val = sum((e.amount for e in overdue), Decimal("0"))
            attention.append(
                FlashAttention(
                    fmt.plural(overdue_n, "bill") + " overdue",
                    fmt.money(val),
                )
            )

        owing = []
        owing_val = Decimal("0")
        for res in Reservation.objects.filter(
            property=property,
            status=ReservationStatus.CHECKED_OUT,
            check_out=day,
        ).select_related("folio"):
            try:
                folio = res.folio
            except Exception:
                continue
            due = balance_due_for_reservation(folio, res)
            if due > 0:
                owing.append(res)
                owing_val += due
        if owing:
            attention.append(
                FlashAttention(
                    fmt.plural(len(owing), "guest") + " left without paying in full",
                    fmt.money(owing_val),
                )
            )

        override_events = AuditEvent.objects.filter(
            property=property,
            action="Rate override",
            at__date=day,
        )
        ovr_n = override_events.count()
        ovr_val = Decimal("0")
        for ev in override_events:
            res = Reservation.objects.filter(
                property=property, code=ev.entity_id
            ).first()
            if res:
                ovr_val += (res.base_rate - res.nightly_rate) * reservation_nights(res)
        day_start = timezone.make_aware(datetime.combine(day, time.min))
        day_end = timezone.make_aware(datetime.combine(day, time.max))
        disc_lines = FolioLine.objects.filter(
            folio__reservation__property=property,
            is_discount=True,
            undone=False,
            posted_at__gte=day_start,
            posted_at__lte=day_end,
        )
        disc_n = disc_lines.count()
        for line in disc_lines:
            ovr_val += abs(line.amount)
        disc_audit = AuditEvent.objects.filter(
            property=property, action="Discount", at__date=day
        ).count()
        ovr_total_n = max(ovr_n + disc_n, disc_audit)
        if ovr_total_n:
            attention.append(
                FlashAttention(
                    fmt.plural(ovr_total_n, "discount or rate cut", "discounts or rate cuts"),
                    fmt.money(ovr_val) + " given",
                )
            )

        lost = list(
            Reservation.objects.filter(
                property=property,
            ).filter(
                Q(status=ReservationStatus.CANCELLED, cancelled_at__date=day)
                | Q(status=ReservationStatus.NO_SHOW, check_in=day)
            )
        )
        if lost:
            lost_val = sum(
                (r.nightly_rate * reservation_nights(r) for r in lost),
                Decimal("0"),
            )
            attention.append(
                FlashAttention(
                    fmt.plural(len(lost), "booking") + " cancelled or no-show",
                    fmt.money(lost_val) + " lost",
                )
            )

        ooo_ids = analytics._ooo_on_date.get(day, set())
        if ooo_ids:
            nums = list(
                Room.objects.filter(id__in=ooo_ids).values_list("number", flat=True)
            )
            attention.append(
                FlashAttention(
                    fmt.plural(len(nums), "room") + " out of order",
                    ("Room " if len(nums) == 1 else "Rooms ") + ", ".join(nums),
                )
            )

        urgent = MaintenanceTicket.objects.filter(
            property=property,
            is_open=True,
            priority=TicketPriority.URGENT,
            reported_at__date__lte=day,
        ).select_related("room")
        if urgent.exists():
            bits = []
            for t in urgent:
                where = (
                    f"Room {t.room.number}"
                    if t.room_id
                    else (t.area or "—")
                )
                bits.append(f"{t.item} · {where}")
            attention.append(
                FlashAttention(
                    fmt.plural(urgent.count(), "urgent repair") + " open",
                    ", ".join(bits),
                )
            )

        shifts = CashShift.objects.filter(
            property=property,
            status=CashShiftStatus.CLOSED,
            closed_at__date=day,
        ).exclude(variance=0).exclude(variance__isnull=True).select_related("user")
        if shifts.exists():
            bits = []
            for s in shifts:
                name = s.user.display_name or s.user.email if s.user_id else "—"
                sign = "short" if (s.variance or 0) < 0 else "over"
                bits.append(f"{name} · {fmt.money(abs(s.variance))} {sign}")
            attention.append(
                FlashAttention(
                    fmt.plural(shifts.count(), "cash count") + " didn't match",
                    ", ".join(bits),
                )
            )

    return FlashPreview(
        day=day,
        property_name=property.name,
        weekday=day.strftime("%A"),
        verdict=flash_verdict(
            day,
            pd_net=pd.net,
            plw_net=plw.net,
            pm_profit=pm.profit,
            pp_profit=pp.profit,
            occ=night.occ,
        ),
        yesterday_revenue=pd.net,
        yesterday_revenue_vs=vs_rev,
        yesterday_occ=night.occ,
        yesterday_sold=night.sold,
        yesterday_sellable=night.sellable,
        yesterday_adr=night.adr,
        month_revenue=pm.net,
        month_cost=pm.cost,
        month_profit=pm.profit,
        month_margin=pm.margin,
        month_occ=mtd.occ,
        month_profit_vs=vs_profit,
        attention=attention,
        show_attention=settings.flash_include_exceptions,
        all_clear=settings.flash_include_exceptions and not attention,
    )