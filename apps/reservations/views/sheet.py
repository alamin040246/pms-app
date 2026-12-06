import json
from decimal import Decimal
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.reservations.models import Folio, Reservation, ReservationStatus
from apps.reservations.services.folio import (
    FolioPaymentError,
    balance_due_for_reservation,
    folio_rows,
    folio_totals,
    parse_payment_amount,
    projected_room_total,
    record_folio_payment,
    reservation_nights,
)
from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import (
    can_edit_reservation,
    can_view_reservation_sheet,
)
from apps.reservations.services.stay import StayActionError, check_in_reservation, check_out_reservation
from apps.reservations.views.mixins import PropertyShellMixin


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _fmt_bdt(value: Decimal) -> str:
    if value is None:
        return "—"
    return f"৳ {value:,.0f}"


def _footer_trigger_payload(ctx: dict) -> dict:
    projected = ctx.get("projected_room_total")
    charges = ctx["charges"]
    display_charges = charges + projected if projected else charges
    due = ctx["balance_due"]
    return {
        "charges_fmt": _fmt_bdt(display_charges),
        "paid_fmt": _fmt_bdt(ctx["paid"]),
        "due_fmt": _fmt_bdt(due),
        "due_zero": due <= 0,
        "can_record": bool(ctx.get("can_record_payment")) and due > 0,
    }


def _payment_fields(property, reservation: Reservation, request, payment_error: str = ""):
    folio, _ = Folio.objects.get_or_create(reservation=reservation)
    due = balance_due_for_reservation(folio, reservation)
    return {
        "reservation": reservation,
        "balance_due": due,
        "payment_error": payment_error,
        "payment_post_url": reverse(
            "reservations:record_payment", kwargs={"pk": reservation.pk}
        ),
        "default_pay_amount": due.quantize(Decimal("1")) if due > 0 else Decimal("1"),
        "can_record_payment": can_edit_reservation(request, property)
        and reservation.status
        in (
            ReservationStatus.CONFIRMED,
            ReservationStatus.CHECKED_IN,
            ReservationStatus.CHECKED_OUT,
        ),
    }


def _sheet_context(request, property, reservation: Reservation):
    folio, _created = Folio.objects.get_or_create(reservation=reservation)
    folio.refresh_from_db()
    charges, paid, balance = folio_totals(folio)
    projected = projected_room_total(folio, reservation)
    due = balance_due_for_reservation(folio, reservation)

    today = timezone.localdate()
    checked_in = reservation.status == ReservationStatus.CHECKED_IN
    leaving = checked_in and reservation.check_out <= today
    confirmed = reservation.status == ReservationStatus.CONFIRMED
    can_pay = can_edit_reservation(request, property) and (
        reservation.status
        in (
            ReservationStatus.CONFIRMED,
            ReservationStatus.CHECKED_IN,
            ReservationStatus.CHECKED_OUT,
        )
    )
    can_edit = can_edit_reservation(request, property)
    can_check_in = (
        can_edit
        and confirmed
        and reservation.check_in <= today
    )
    can_check_out = can_edit and checked_in

    return {
        "reservation": reservation,
        "folio": folio,
        "folio_rows": folio_rows(folio),
        "charges": charges,
        "paid": paid,
        "balance": balance,
        "balance_due": due,
        "projected_room_total": projected,
        "nights": reservation_nights(reservation),
        "events": list(reservation.events.all()),
        "leaving_today": leaving,
        "checked_in": checked_in,
        "confirmed": confirmed,
        "can_edit_reservation": can_edit_reservation(request, property),
        "can_record_payment": can_pay,
        "can_check_in": can_check_in,
        "can_check_out": can_check_out,
        "check_in_url": reverse("reservations:check_in", kwargs={"pk": reservation.pk}),
        "check_out_url": reverse(
            "reservations:check_out", kwargs={"pk": reservation.pk}
        ),
        "payment_modal_url": reverse(
            "reservations:payment_modal", kwargs={"pk": reservation.pk}
        ),
    }


def _sheet_htmx_response(
    request,
    property,
    reservation: Reservation,
    *,
    close_pay=False,
    refresh_grid=False,
):
    ctx = _sheet_context(request, property, reservation)
    response = render(
        request,
        "reservations/partials/reservation_sheet.html",
        ctx,
    )
    trigger = {"resPaymentApplied": _footer_trigger_payload(ctx)}
    if close_pay:
        trigger["resPayClose"] = True
    if refresh_grid:
        trigger["resGridRefresh"] = True
    response["HX-Trigger"] = json.dumps(trigger)
    return response


@require_GET
@property_permission(can_view_reservation_sheet)
def reservation_sheet(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    reservation = get_object_or_404(
        Reservation.objects.select_related("guest", "room", "room_type").prefetch_related(
            "events"
        ),
        pk=pk,
        property=property,
    )
    ctx = _sheet_context(request, property, reservation)
    if not _is_htmx(request):
        return redirect(f"{reverse('accounts:home')}?res={pk}")
    return render(
        request,
        "reservations/partials/reservation_sheet.html",
        ctx,
    )


@require_GET
@property_permission(can_edit_reservation)
def payment_modal(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    reservation = get_object_or_404(
        Reservation.objects.select_related("guest"),
        pk=pk,
        property=property,
    )
    ctx = _payment_fields(property, reservation, request)
    if not ctx["can_record_payment"]:
        return HttpResponseForbidden()
    return render(
        request,
        "reservations/partials/reservation_payment_modal.html",
        ctx,
    )


@require_POST
@property_permission(can_edit_reservation)
def record_payment(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    reservation = get_object_or_404(
        Reservation.objects.select_related("guest", "room", "room_type").prefetch_related(
            "events"
        ),
        pk=pk,
        property=property,
    )

    try:
        amount = parse_payment_amount(request.POST.get("amount"))
        record_folio_payment(
            reservation=reservation,
            amount=amount,
            method=(request.POST.get("pay_method") or "").strip(),
            txn=(request.POST.get("pay_txn") or "").strip(),
            user=request.user,
        )
    except FolioPaymentError as exc:
        response = render(
            request,
            "reservations/partials/reservation_payment_modal.html",
            _payment_fields(property, reservation, request, payment_error=str(exc)),
        )
        response["HX-Retarget"] = "#res-pay-modal-host"
        response["HX-Reswap"] = "innerHTML"
        return response

    reservation.refresh_from_db()
    return _sheet_htmx_response(
        request,
        property,
        reservation,
        close_pay=True,
        refresh_grid=True,
    )


@require_POST
@property_permission(can_edit_reservation)
def check_in(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    reservation = get_object_or_404(
        Reservation.objects.select_related("guest", "room", "room_type").prefetch_related(
            "events"
        ),
        pk=pk,
        property=property,
    )
    try:
        check_in_reservation(reservation=reservation, user=request.user)
    except StayActionError as exc:
        response = _sheet_htmx_response(request, property, reservation)
        response["HX-Trigger"] = json.dumps(
            {
                "resPaymentApplied": _footer_trigger_payload(
                    _sheet_context(request, property, reservation)
                ),
                "resSheetToast": str(exc),
            }
        )
        return response

    reservation.refresh_from_db()
    response = _sheet_htmx_response(
        request, property, reservation, refresh_grid=True
    )
    triggers = json.loads(response["HX-Trigger"])
    triggers["resSheetToast"] = f"Checked in · Room {reservation.room.number}"
    response["HX-Trigger"] = json.dumps(triggers)
    return response


@require_POST
@property_permission(can_edit_reservation)
def check_out(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    reservation = get_object_or_404(
        Reservation.objects.select_related("guest", "room", "room_type").prefetch_related(
            "events"
        ),
        pk=pk,
        property=property,
    )
    try:
        check_out_reservation(reservation=reservation, user=request.user)
    except StayActionError as exc:
        response = _sheet_htmx_response(request, property, reservation)
        response["HX-Trigger"] = json.dumps(
            {
                "resPaymentApplied": _footer_trigger_payload(
                    _sheet_context(request, property, reservation)
                ),
                "resSheetToast": str(exc),
            }
        )
        return response

    reservation.refresh_from_db()
    response = _sheet_htmx_response(
        request, property, reservation, refresh_grid=True
    )
    triggers = json.loads(response["HX-Trigger"])
    triggers["resSheetToast"] = "Checked out"
    response["HX-Trigger"] = json.dumps(triggers)
    return response