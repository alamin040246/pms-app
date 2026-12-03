from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.reservations.models import (
    Folio,
    FolioLine,
    FolioLineType,
    FolioStatus,
    PaymentMethod,
    Reservation,
    ReservationEvent,
    ReservationStatus,
)


class FolioPaymentError(Exception):
    pass


@dataclass
class FolioRow:
    line: FolioLine
    is_payment: bool
    charge: Decimal | None
    payment: Decimal | None
    balance: Decimal
    posted_by: str
    reversed: bool


def reservation_nights(reservation: Reservation) -> int:
    return max(0, (reservation.check_out - reservation.check_in).days)


def _active_lines(folio: Folio):
    return (
        folio.lines.filter(undone=False)
        .select_related("posted_by")
        .prefetch_related("reversed_by")
        .order_by("posted_at", "pk")
    )


def folio_rows(folio: Folio) -> list[FolioRow]:
    run = Decimal("0")
    rows: list[FolioRow] = []
    for line in _active_lines(folio):
        is_pay = line.line_type == FolioLineType.PAYMENT
        if is_pay:
            run -= line.amount
            charge = None
            payment = line.amount
        else:
            run += line.amount
            charge = line.amount
            payment = None
        actor = ""
        if line.posted_by:
            actor = line.posted_by.display_name or line.posted_by.email
        rows.append(
            FolioRow(
                line=line,
                is_payment=is_pay,
                charge=charge,
                payment=payment,
                balance=run,
                posted_by=actor,
                reversed=line.reversed_by.exists() or line.is_reversal,
            )
        )
    return rows


def folio_totals(folio: Folio) -> tuple[Decimal, Decimal, Decimal]:
    charges = Decimal("0")
    payments = Decimal("0")
    for line in _active_lines(folio):
        if line.line_type == FolioLineType.PAYMENT:
            payments += line.amount
        else:
            charges += line.amount
    return charges, payments, charges - payments


def stay_room_total(reservation: Reservation) -> Decimal | None:
    nights = reservation_nights(reservation)
    if nights <= 0:
        return None
    return reservation.nightly_rate * nights


def posted_room_charges(folio: Folio) -> Decimal:
    total = Decimal("0")
    for line in _active_lines(folio):
        if line.line_type == FolioLineType.ROOM_CHARGE:
            total += line.amount
    return total


def unposted_room_charges(folio: Folio, reservation: Reservation) -> Decimal | None:
    """Room revenue for the stay not yet on the folio as room_charge lines."""
    if reservation.status not in (
        ReservationStatus.CONFIRMED,
        ReservationStatus.CHECKED_IN,
        ReservationStatus.CHECKED_OUT,
    ):
        return None
    stay = stay_room_total(reservation)
    if stay is None:
        return None
    gap = stay - posted_room_charges(folio)
    return max(gap, Decimal("0"))


def projected_room_total(folio: Folio, reservation: Reservation) -> Decimal | None:
    """Alias for template/footer: room charges still missing from the folio."""
    return unposted_room_charges(folio, reservation)


def balance_due_for_reservation(folio: Folio, reservation: Reservation) -> Decimal:
    _charges, _paid, balance = folio_totals(folio)
    unposted = unposted_room_charges(folio, reservation)
    if unposted is not None:
        balance = balance + unposted
    return max(balance, Decimal("0"))


def ensure_stay_room_charges(
    *,
    folio: Folio,
    reservation: Reservation,
    user,
) -> FolioLine | None:
    """Post lump-sum room charges for the stay when the guest is in-house."""
    stay = stay_room_total(reservation)
    if stay is None or stay <= 0:
        return None
    missing = stay - posted_room_charges(folio)
    if missing <= 0:
        return None
    nights = reservation_nights(reservation)
    night_label = "night" if nights == 1 else "nights"
    now = timezone.now()
    return FolioLine.objects.create(
        folio=folio,
        line_type=FolioLineType.ROOM_CHARGE,
        description=(
            f"Room · {nights} {night_label} × ৳ {reservation.nightly_rate:,.0f}"
        ),
        amount=missing,
        posted_at=now,
        posted_by=user if user and getattr(user, "is_authenticated", False) else None,
        night_date=reservation.check_in,
    )


def record_folio_payment(
    *,
    reservation: Reservation,
    amount: Decimal,
    method: str,
    txn: str,
    user,
) -> FolioLine:
    allowed = {
        ReservationStatus.CONFIRMED,
        ReservationStatus.CHECKED_IN,
        ReservationStatus.CHECKED_OUT,
    }
    if reservation.status not in allowed:
        raise FolioPaymentError("Payments can't be recorded on this booking.")

    if amount <= 0:
        raise FolioPaymentError("Enter an amount above zero.")

    valid_methods = {c[0] for c in PaymentMethod.choices}
    if method not in valid_methods:
        method = PaymentMethod.CASH

    txn_digits = ""
    if method == PaymentMethod.BKASH:
        txn_digits = re.sub(r"\D", "", (txn or "").strip())[-4:]
        if len(txn_digits) != 4:
            raise FolioPaymentError(
                "Enter the last 4 digits of the bKash transaction ID."
            )
        desc = f"Payment · bKash · TrxID …{txn_digits}"
    else:
        desc = "Payment · Cash"

    folio, _created = Folio.objects.get_or_create(reservation=reservation)
    now = timezone.now()

    cash_shift = None
    if method == PaymentMethod.CASH:
        from apps.finance.services.cash import get_open_shift

        cash_shift = get_open_shift(reservation.property)

    with transaction.atomic():
        line = FolioLine.objects.create(
            folio=folio,
            line_type=FolioLineType.PAYMENT,
            description=desc,
            amount=amount,
            posted_at=now,
            posted_by=user
            if user and getattr(user, "is_authenticated", False)
            else None,
            payment_method=method,
            transaction_id=txn_digits if method == PaymentMethod.BKASH else "",
            cash_shift=cash_shift,
        )
        actor = ""
        if user and getattr(user, "is_authenticated", False):
            actor = user.display_name or user.email
        ReservationEvent.objects.create(
            reservation=reservation,
            text=f"Payment of ৳ {amount:,.0f} recorded",
            actor=actor,
            at=now,
        )
        if balance_due_for_reservation(folio, reservation) <= Decimal("0"):
            folio.status = FolioStatus.SETTLED
            folio.settled_at = now
            folio.save(update_fields=["status", "settled_at"])
    return line


def parse_payment_amount(raw: str) -> Decimal:
    if raw in (None, ""):
        raise FolioPaymentError("Enter an amount above zero.")
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, TypeError) as exc:
        raise FolioPaymentError("Enter a valid amount.") from exc
    return amount