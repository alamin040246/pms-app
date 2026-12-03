from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.finance.models import CashDrop, CashShift, CashShiftStatus, Expense
from apps.reservations.models import FolioLine, FolioLineType, PaymentMethod
from apps.stock.models import Purchase


@dataclass
class CashEvent:
    at: Any
    amount: Decimal
    label: str
    actor: str


@dataclass
class ShiftTotals:
    cash_in: Decimal
    cash_out: Decimal
    n_in: int
    n_out: int
    expected: Decimal
    events: list[CashEvent]


def get_open_shift(property) -> CashShift | None:
    return (
        CashShift.objects.filter(
            property=property,
            status=CashShiftStatus.OPEN,
        )
        .select_related("user")
        .first()
    )


def next_shift_number(property) -> str:
    last = (
        CashShift.objects.filter(property=property)
        .order_by("-id")
        .values_list("number", flat=True)
        .first()
    )
    if not last:
        return "SHF-001"
    prefix, _, tail = last.partition("-")
    try:
        n = int(tail) + 1
    except ValueError:
        n = CashShift.objects.filter(property=property).count() + 1
    return f"{prefix or 'SHF'}-{n:03d}"


def last_closed_counted(property) -> Decimal | None:
    shift = (
        CashShift.objects.filter(
            property=property,
            status=CashShiftStatus.CLOSED,
            counted_cash__isnull=False,
        )
        .order_by("-closed_at")
        .values_list("counted_cash", flat=True)
        .first()
    )
    return shift


def shift_window(shift: CashShift):
    end = shift.closed_at or timezone.now()
    return shift.opened_at, end


def _is_cash_method(method: str) -> bool:
    return (method or "").strip().lower() in ("cash",)


def _folio_events(shift: CashShift, start, end) -> list[CashEvent]:
    prop = shift.property_id
    lines = (
        FolioLine.objects.filter(
            line_type=FolioLineType.PAYMENT,
            payment_method=PaymentMethod.CASH,
            folio__reservation__property_id=prop,
            undone=False,
        )
        .filter(
            Q(cash_shift_id=shift.pk)
            | Q(cash_shift__isnull=True, posted_at__gte=start, posted_at__lt=end)
        )
        .select_related("folio__reservation", "posted_by")
        .order_by("posted_at", "pk")
    )
    out: list[CashEvent] = []
    for line in lines:
        res = line.folio.reservation
        room = ""
        if res.room_id:
            room = getattr(res.room, "number", str(res.room_id))
        if line.amount < 0 or line.is_refund or line.is_reversal:
            kind = "Refund" if line.is_refund else "Reversal"
            what = f"{kind} · {res.code} · {room}".strip(" · ")
        else:
            what = f"Payment · {res.code} · {room}".strip(" · ")
        actor = ""
        if line.posted_by:
            actor = line.posted_by.display_name or line.posted_by.email
        out.append(
            CashEvent(
                at=line.posted_at,
                amount=line.amount,
                label=what,
                actor=actor,
            )
        )
    return out


def _expense_events(shift: CashShift, start, end) -> list[CashEvent]:
    expenses = Expense.objects.filter(
        property=shift.property,
        is_paid=True,
        is_voided=False,
        paid_at__gte=start,
        paid_at__lt=end,
    )
    out: list[CashEvent] = []
    for x in expenses:
        if not _is_cash_method(x.pay_method):
            continue
        out.append(
            CashEvent(
                at=x.paid_at,
                amount=-abs(x.amount),
                label=f"{x.number} · {x.description[:80]}",
                actor="",
            )
        )
    return out


def _purchase_total(purchase: Purchase) -> Decimal:
    if purchase.paid_total is not None:
        return purchase.paid_total
    total = Decimal("0")
    for line in purchase.lines.all():
        total += line.qty_ordered * line.unit_price
    return total


def _purchase_events(shift: CashShift, start, end) -> list[CashEvent]:
    purchases = (
        Purchase.objects.filter(
            property=shift.property,
            is_paid=True,
            is_voided=False,
            paid_at__gte=start,
            paid_at__lt=end,
        )
        .select_related("supplier")
        .prefetch_related("lines")
    )
    out: list[CashEvent] = []
    for p in purchases:
        if not _is_cash_method(p.pay_method):
            continue
        actor = ""
        if p.ordered_by:
            actor = p.ordered_by.display_name or p.ordered_by.email
        out.append(
            CashEvent(
                at=p.paid_at,
                amount=-_purchase_total(p),
                label=f"{p.number} · {p.supplier.name}",
                actor=actor,
            )
        )
    return out


def _drop_events(shift: CashShift) -> list[CashEvent]:
    drops = CashDrop.objects.filter(shift=shift).select_related("by")
    out: list[CashEvent] = []
    for d in drops:
        actor = ""
        if d.by:
            actor = d.by.display_name or d.by.email
        note = f" · {d.note}" if d.note else ""
        out.append(
            CashEvent(
                at=d.at,
                amount=-abs(d.amount),
                label=f"Cash drop · to {d.handed_to}{note}",
                actor=actor,
            )
        )
    return out


def shift_events(shift: CashShift) -> list[CashEvent]:
    start, end = shift_window(shift)
    events = (
        _folio_events(shift, start, end)
        + _expense_events(shift, start, end)
        + _purchase_events(shift, start, end)
        + _drop_events(shift)
    )
    events.sort(key=lambda e: (e.at, e.label))
    return events


def shift_totals(shift: CashShift) -> ShiftTotals:
    events = shift_events(shift)
    cash_in = Decimal("0")
    cash_out = Decimal("0")
    n_in = 0
    n_out = 0
    for e in events:
        if e.amount > 0:
            cash_in += e.amount
            n_in += 1
        elif e.amount < 0:
            cash_out += -e.amount
            n_out += 1
    expected = shift.opening_float + cash_in - cash_out
    return ShiftTotals(
        cash_in=cash_in,
        cash_out=cash_out,
        n_in=n_in,
        n_out=n_out,
        expected=expected,
        events=events,
    )


def non_cash_totals(shift: CashShift) -> dict[str, dict[str, Any]]:
    start, end = shift_window(shift)
    lines = FolioLine.objects.filter(
        line_type=FolioLineType.PAYMENT,
        folio__reservation__property=shift.property,
        posted_at__gte=start,
        posted_at__lt=end,
        undone=False,
    ).exclude(payment_method=PaymentMethod.CASH)
    totals: dict[str, dict[str, Any]] = {}
    for line in lines:
        method = line.payment_method or "Other"
        bucket = totals.setdefault(method, {"n": 0, "amt": Decimal("0")})
        bucket["n"] += 1
        bucket["amt"] += line.amount
    return totals


def show_expected_in_drawer(request, property) -> bool:
    """Managers see expected drawer balance during an open shift (prototype: can refund)."""
    if getattr(request.user, "is_superuser", False):
        return True
    if request.user.is_authenticated and property:
        membership = (
            request.user.property_memberships.filter(
                property=property,
                is_active=True,
            )
            .first()
        )
        if membership and membership.can_refund:
            return True
    return getattr(request.user, "is_staff", False)