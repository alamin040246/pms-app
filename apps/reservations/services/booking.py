from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.audit.utils import record_event
from apps.guests.models import CompanyPays, Guest, GuestIdDocument, IdType
from apps.inventory.models import Room, RoomType
from apps.reservations.models import (
    BookingSource,
    Folio,
    FolioLine,
    FolioLineType,
    PaymentMethod,
    Reservation,
    ReservationEvent,
    ReservationSegment,
    ReservationStatus,
)
from apps.reservations.services.availability import availability_for_stay, room_is_free
from apps.reservations.services.folio import ensure_stay_room_charges

MAX_NIGHTS = 60


class BookingError(Exception):
    pass


def _nights(check_in: date, check_out: date) -> int:
    return (check_out - check_in).days


def _parse_check_in_now(data: dict) -> bool:
    raw = data.get("check_in_now")
    if raw is True:
        return True
    if isinstance(raw, str):
        return raw.strip().lower() in ("1", "true", "yes")
    return False


def next_reservation_code(property) -> str:
    today = timezone.localdate()
    yy = today.strftime("%y")
    prefix = f"SH{yy}"
    codes = (
        Reservation.objects.filter(property=property, code__startswith=prefix)
        .values_list("code", flat=True)
    )
    max_seq = 100
    for code in codes:
        tail = code[len(prefix) :]
        try:
            max_seq = max(max_seq, int(tail))
        except ValueError:
            continue
    return f"{prefix}{max_seq + 1}"


def default_source(*, check_in: date, guest: Guest | None) -> str:
    today = timezone.localdate()
    if guest and guest.company and guest.company_pays in (
        CompanyPays.ROOM,
        CompanyPays.ALL,
    ):
        return BookingSource.CORPORATE
    if check_in == today:
        return BookingSource.WALK_IN
    return BookingSource.PHONE


@dataclass
class BookingPayload:
    check_in: date
    check_out: date
    adults: int
    children: int
    room_type_id: int
    room_id: int | None
    guest_id: int | None
    guest_name: str
    guest_phone: str
    guest_email: str
    guest_id_type: str
    nightly_rate: Decimal
    rate_reason: str
    source: str
    pay_timing: str
    pay_amount: Decimal | None
    pay_method: str
    pay_txn: str
    check_in_now: bool = False


def _resolve_id_type(raw: str) -> str:
    value = (raw or "").strip()
    allowed = {c[0] for c in IdType.choices}
    if value in allowed:
        return value
    return IdType.NID


def create_booking(
    property,
    user,
    payload: BookingPayload,
    *,
    can_rate_override: bool,
    guest_id_front=None,
    guest_id_back=None,
) -> Reservation:
    today = timezone.localdate()
    if payload.check_in < today:
        raise BookingError("Check-in must be today or later.")
    if payload.check_out <= payload.check_in:
        raise BookingError("Check-out must be after check-in.")
    nights = _nights(payload.check_in, payload.check_out)
    if nights > MAX_NIGHTS:
        raise BookingError(f"Stay cannot exceed {MAX_NIGHTS} nights.")
    if payload.adults < 1:
        raise BookingError("At least one adult is required.")
    if not payload.room_type_id:
        raise BookingError("Choose a room type.")

    try:
        room_type = RoomType.objects.get(pk=payload.room_type_id, property=property)
    except RoomType.DoesNotExist as exc:
        raise BookingError("Unknown room type.") from exc

    if room_type.max_occupancy < payload.adults:
        raise BookingError("This room type does not fit the number of adults.")

    avail = availability_for_stay(
        property,
        payload.check_in,
        payload.check_out,
        payload.adults,
    )
    type_av = next((a for a in avail if a.type_id == room_type.id), None)
    if not type_av or not type_av.rooms:
        raise BookingError("No room of this type is free for these dates.")

    room: Room | None = None
    if payload.room_id:
        try:
            room = Room.objects.get(
                pk=payload.room_id, property=property, room_type=room_type
            )
        except Room.DoesNotExist as exc:
            raise BookingError("Invalid room selection.") from exc
        if not room_is_free(room, payload.check_in, payload.check_out):
            raise BookingError(
                f"Room {room.number} is not free for these dates."
            )
    else:
        first = type_av.rooms[0]
        room = Room.objects.get(pk=first.id)

    base_rate = room_type.base_rate
    nightly = payload.nightly_rate
    if nightly <= 0:
        raise BookingError("Enter a rate per night.")
    if nightly < base_rate:
        if not can_rate_override:
            raise BookingError("Rate below published rate needs manager approval.")
        reason = (payload.rate_reason or "").strip()
        if len(reason) <= 2:
            raise BookingError("Give a reason for the lower rate.")

    guest: Guest | None = None
    if payload.guest_id:
        try:
            guest = Guest.objects.get(pk=payload.guest_id, property=property)
        except Guest.DoesNotExist as exc:
            raise BookingError("Guest not found.") from exc
    else:
        name = (payload.guest_name or "").strip()
        phone = (payload.guest_phone or "").strip()
        if len(name) <= 1:
            raise BookingError("Enter the guest's name.")
        if len(phone) < 7:
            raise BookingError("Enter a valid mobile number.")
        id_type = _resolve_id_type(payload.guest_id_type)
        guest = Guest.objects.create(
            property=property,
            name=name,
            phone=phone,
            email=(payload.guest_email or "").strip(),
            id_type=id_type,
        )
        if guest_id_front:
            GuestIdDocument.objects.create(
                guest=guest,
                side=GuestIdDocument.Side.FRONT,
                file=guest_id_front,
                id_type=id_type,
                uploaded_by=user,
            )
        if guest_id_back and id_type != IdType.PASSPORT:
            GuestIdDocument.objects.create(
                guest=guest,
                side=GuestIdDocument.Side.BACK,
                file=guest_id_back,
                id_type=id_type,
                uploaded_by=user,
            )

    source = payload.source or default_source(check_in=payload.check_in, guest=guest)
    valid_sources = {c[0] for c in BookingSource.choices}
    if source not in valid_sources:
        source = default_source(check_in=payload.check_in, guest=guest)

    with transaction.atomic():
        code = next_reservation_code(property)
        check_in_now = (
            payload.check_in_now
            and payload.check_in == today
        )
        res = Reservation.objects.create(
            property=property,
            code=code,
            guest=guest,
            room_type=room_type,
            room=room,
            check_in=payload.check_in,
            check_out=payload.check_out,
            status=(
                ReservationStatus.CHECKED_IN
                if check_in_now
                else ReservationStatus.CONFIRMED
            ),
            source=source,
            adults=payload.adults,
            children=max(0, payload.children),
            base_rate=base_rate,
            nightly_rate=nightly,
            created_by=user,
            check_in_by=user if check_in_now else None,
        )
        ReservationSegment.objects.create(
            reservation=res,
            room=room,
            from_date=payload.check_in,
            to_date=payload.check_out,
        )
        folio = Folio.objects.create(reservation=res)

        now = timezone.now()
        if payload.pay_timing == "now":
            pay_amt = payload.pay_amount
            if pay_amt is None or pay_amt <= 0:
                raise BookingError("Enter the amount to collect.")
            method = payload.pay_method or PaymentMethod.CASH
            if method not in {c[0] for c in PaymentMethod.choices}:
                method = PaymentMethod.CASH
            txn = (payload.pay_txn or "").strip()
            if method == PaymentMethod.BKASH and len(re.sub(r"\D", "", txn)) != 4:
                raise BookingError(
                    "Enter the last 4 digits of the bKash transaction ID."
                )
            txn_digits = re.sub(r"\D", "", txn)[-4:]
            desc = (
                f"Payment · bKash · TrxID …{txn_digits}"
                if method == PaymentMethod.BKASH
                else "Payment · Cash"
            )
            FolioLine.objects.create(
                folio=folio,
                line_type=FolioLineType.PAYMENT,
                description=desc,
                amount=pay_amt,
                posted_at=now,
                posted_by=user,
                payment_method=method,
                transaction_id=txn_digits if method == PaymentMethod.BKASH else "",
            )
            ReservationEvent.objects.create(
                reservation=res,
                text=f"Payment of ৳ {pay_amt} recorded",
                actor=user.display_name if user else "",
                at=now,
            )
        label = dict(BookingSource.choices).get(source, source)
        ReservationEvent.objects.create(
            reservation=res,
            text=f"Booking created · {label}",
            actor=user.display_name if user else "",
            at=now,
        )
        if check_in_now:
            ensure_stay_room_charges(folio=folio, reservation=res, user=user)
            ReservationEvent.objects.create(
                reservation=res,
                text="Checked in",
                actor=user.display_name if user else "",
                at=now,
            )

        if nightly < base_rate:
            record_event(
                property=property,
                action="Rate override",
                entity_type="Reservation",
                entity_id=code,
                user=user,
                before_value=f"৳ {base_rate}/night",
                after_value=f"৳ {nightly}/night",
                reason=(payload.rate_reason or "").strip(),
            )

    return res


def parse_payload(data: dict) -> BookingPayload:
    def parse_date(key: str) -> date:
        raw = data.get(key)
        if not raw:
            raise BookingError(f"Missing {key}.")
        try:
            return date.fromisoformat(str(raw))
        except ValueError as exc:
            raise BookingError(f"Invalid {key}.") from exc

    try:
        nightly = Decimal(str(data.get("nightly_rate") or 0))
    except (InvalidOperation, TypeError) as exc:
        raise BookingError("Invalid rate.") from exc

    pay_timing = str(data.get("pay_timing") or "arrival")
    if pay_timing not in ("arrival", "now"):
        pay_timing = "arrival"
    pay_amount_raw = data.get("pay_amount")
    pay_amount = None
    if pay_amount_raw not in (None, ""):
        try:
            pay_amount = Decimal(str(pay_amount_raw))
        except (InvalidOperation, TypeError) as exc:
            raise BookingError("Invalid payment amount.") from exc

    return BookingPayload(
        check_in=parse_date("check_in"),
        check_out=parse_date("check_out"),
        adults=int(data.get("adults") or 1),
        children=int(data.get("children") or 0),
        room_type_id=int(data.get("room_type_id") or 0),
        room_id=int(data["room_id"]) if data.get("room_id") else None,
        guest_id=int(data["guest_id"]) if data.get("guest_id") else None,
        guest_name=str(data.get("guest_name") or ""),
        guest_phone=str(data.get("guest_phone") or ""),
        guest_email=str(data.get("guest_email") or ""),
        guest_id_type=str(data.get("guest_id_type") or IdType.NID),
        nightly_rate=nightly,
        rate_reason=str(data.get("rate_reason") or ""),
        source=str(data.get("source") or ""),
        pay_timing=pay_timing,
        pay_amount=pay_amount,
        pay_method=str(data.get("pay_method") or PaymentMethod.CASH),
        pay_txn=str(data.get("pay_txn") or ""),
        check_in_now=_parse_check_in_now(data),
    )