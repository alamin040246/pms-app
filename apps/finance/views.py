from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from urllib.parse import urlencode
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import property_permission
from apps.accounts.models import PropertyMembership
from apps.accounts.services.permissions import can_book
from apps.accounts.views.nav import shell_context
from apps.audit.utils import record_event
from apps.finance.models import CashDrop, CashShift, CashShiftStatus
from apps.finance.services import cash as cash_svc
from apps.inventory.services.property_context import get_active_property
from apps.inventory.templatetags.inventory_ui import money_bdt


def _cash_context(request, property, *, tab: str = "now"):
    open_shift = cash_svc.get_open_shift(property)
    show_expected = cash_svc.show_expected_in_drawer(request, property)
    ctx = shell_context(
        request,
        property=property,
        active_id="cash",
        page_title="Cash",
        page_subtitle="Front desk drawer",
    )
    ctx.update(
        {
            "tab": tab,
            "open_shift": open_shift,
            "show_expected": show_expected,
            "default_float": cash_svc.last_closed_counted(property)
            or Decimal("0"),
            "panel_url": reverse("finance:cash_panel"),
            "cash_drop_url": reverse("finance:cash_drop"),
            "shift_open_url": reverse("finance:shift_open"),
            "shift_close_url": reverse("finance:shift_close"),
        }
    )
    if tab == "past":
        past = (
            CashShift.objects.filter(
                property=property,
                status=CashShiftStatus.CLOSED,
            )
            .select_related("user")
            .order_by("-opened_at")
        )
        ctx["past_shifts"] = past
    elif open_shift:
        totals = cash_svc.shift_totals(open_shift)
        ctx["totals"] = totals
        ctx["other_payments"] = cash_svc.non_cash_totals(open_shift)
        ctx["events"] = list(reversed(totals.events))
    ctx["handover_members"] = _handover_choices(property, open_shift)
    ctx["close_step"] = request.GET.get("step", "count")
    raw_counted = request.GET.get("counted", "")
    if raw_counted:
        try:
            ctx["close_counted"] = Decimal(raw_counted)
        except (InvalidOperation, TypeError):
            ctx["close_counted"] = None
    else:
        ctx["close_counted"] = None
    if ctx.get("close_step") == "review" and open_shift and ctx.get("close_counted") is not None:
        close_totals = cash_svc.shift_totals(open_shift)
        ctx["close_totals"] = close_totals
        ctx["close_variance"] = ctx["close_counted"] - close_totals.expected
    return ctx


def _handover_choices(property, open_shift):
    qs = PropertyMembership.objects.filter(
        property=property,
        is_active=True,
    ).select_related("user")
    if open_shift:
        qs = qs.exclude(user_id=open_shift.user_id)
    return qs


def _user_label(user):
    return user.display_name or user.email


@require_GET
@property_permission(can_book)
def cash_index(request):
    property = get_active_property(request)
    tab = request.GET.get("tab", "now")
    if tab not in ("now", "past"):
        tab = "now"
    sheet = request.GET.get("sheet", "")
    ctx = _cash_context(request, property, tab=tab)
    ctx["sheet"] = sheet
    return render(request, "finance/cash/index.html", ctx)


@require_GET
@property_permission(can_book)
def cash_panel(request):
    property = get_active_property(request)
    kind = request.GET.get("kind", "shift")
    shift_id = request.GET.get("id")
    if kind == "shift" and shift_id:
        shift = get_object_or_404(
            CashShift,
            pk=shift_id,
            property=property,
        )
        totals = cash_svc.shift_totals(shift)
        return render(
            request,
            "finance/cash/_shift_sheet.html",
            {
                "shift": shift,
                "totals": totals,
                "show_expected": cash_svc.show_expected_in_drawer(request, property),
            },
        )
    if kind == "close":
        shift = cash_svc.get_open_shift(property)
        if not shift:
            return HttpResponse("No open shift", status=404)
        step = request.GET.get("step", "count")
        counted = request.GET.get("counted", "")
        return render(
            request,
            "finance/cash/_close_sheet.html",
            {
                "shift": shift,
                "step": step,
                "counted": counted,
                "handover_members": _handover_choices(property, shift),
            },
        )
    return HttpResponse(status=404)


@require_POST
@property_permission(can_book)
def shift_open(request):
    property = get_active_property(request)
    if cash_svc.get_open_shift(property):
        messages.error(request, "A shift is already open.")
        return redirect("finance:cash")

    raw = (request.POST.get("opening_float") or "").strip()
    try:
        opening_float = Decimal(raw)
    except (InvalidOperation, TypeError):
        messages.error(request, "Enter the cash in the drawer.")
        return redirect("finance:cash")

    if opening_float < 0:
        messages.error(request, "Enter the cash in the drawer.")
        return redirect("finance:cash")

    user = request.user if request.user.is_authenticated else None
    if not user:
        messages.error(request, "Sign in to open a shift.")
        return redirect("finance:cash")

    last_counted = cash_svc.last_closed_counted(property)
    with transaction.atomic():
        shift = CashShift.objects.create(
            property=property,
            number=cash_svc.next_shift_number(property),
            user=user,
            opened_at=timezone.now(),
            status=CashShiftStatus.OPEN,
            opening_float=opening_float,
        )
        if last_counted is not None and opening_float != last_counted:
            record_event(
                property,
                "Cash drawer opened with a different float",
                "Cash shift",
                shift.number,
                user=user,
                before_value=f"{money_bdt(last_counted)} left",
                after_value=f"{money_bdt(opening_float)} counted",
                reason="Counted at the start of the shift",
            )

    messages.success(
        request,
        f"{shift.number} open · {money_bdt(opening_float)} in the drawer",
    )
    return redirect("finance:cash")


@require_POST
@property_permission(can_book)
def shift_close(request):
    property = get_active_property(request)
    shift = cash_svc.get_open_shift(property)
    if not shift:
        messages.error(request, "No open shift to close.")
        return redirect("finance:cash")

    step = request.POST.get("step", "count")
    if step == "count":
        raw = (request.POST.get("counted") or "").strip()
        try:
            counted = Decimal(raw)
        except (InvalidOperation, TypeError):
            messages.error(request, "Enter the cash you counted.")
            return redirect(f"{reverse('finance:cash')}?sheet=close")
        if counted < 0:
            messages.error(request, "Enter the cash you counted.")
            return redirect(f"{reverse('finance:cash')}?sheet=close")
        q = urlencode(
            {
                "tab": "now",
                "sheet": "close",
                "step": "review",
                "counted": str(counted),
            }
        )
        return redirect(f"{reverse('finance:cash')}?{q}")

    raw_counted = (request.POST.get("counted") or "").strip()
    try:
        counted = Decimal(raw_counted)
    except (InvalidOperation, TypeError):
        messages.error(request, "Enter the cash you counted.")
        return redirect("finance:cash?sheet=close")

    totals = cash_svc.shift_totals(shift)
    expected = totals.expected
    variance = counted - expected
    reason = (request.POST.get("variance_reason") or "").strip()
    handover_id = (request.POST.get("handover_user") or "").strip()

    if variance != 0 and not reason:
        messages.error(request, "Say why the count is different.")
        q = urlencode(
            {
                "tab": "now",
                "sheet": "close",
                "step": "review",
                "counted": str(counted),
            }
        )
        return redirect(f"{reverse('finance:cash')}?{q}")

    handed_to = ""
    next_user = None
    if handover_id:
        membership = (
            PropertyMembership.objects.filter(
                user_id=handover_id,
                property=property,
                is_active=True,
            )
            .select_related("user")
            .first()
        )
        if membership:
            next_user = membership.user
            handed_to = _user_label(next_user)

    user = request.user if request.user.is_authenticated else None
    now = timezone.now()

    with transaction.atomic():
        shift.counted_cash = counted
        shift.expected_cash = expected
        shift.variance = variance
        shift.variance_reason = reason
        shift.closed_at = now
        shift.status = CashShiftStatus.CLOSED
        shift.handed_to = handed_to
        shift.save()

        if variance != 0:
            record_event(
                property,
                "Cash shift closed with a difference",
                "Cash shift",
                shift.number,
                user=user,
                before_value=f"{money_bdt(expected)} expected",
                after_value=f"{money_bdt(counted)} counted",
                reason=reason,
            )

        next_shift = None
        if next_user:
            next_shift = CashShift.objects.create(
                property=property,
                number=cash_svc.next_shift_number(property),
                user=next_user,
                opened_at=now,
                status=CashShiftStatus.OPEN,
                opening_float=counted,
                drawer_name=shift.drawer_name,
            )

    msg = f"{shift.number} closed · "
    if variance == 0:
        msg += "the count matches"
    else:
        sign = "short" if variance < 0 else "over"
        msg += f"{money_bdt(abs(variance))} {sign}"
    if next_shift:
        msg += f" · {_user_label(next_user)} has the drawer"
    else:
        msg += " · the drawer is closed"
    messages.success(request, msg)
    return redirect("finance:cash")


@require_POST
@property_permission(can_book)
def cash_drop(request):
    property = get_active_property(request)
    shift = cash_svc.get_open_shift(property)
    if not shift:
        messages.error(request, "Open a shift before recording a cash drop.")
        return redirect("finance:cash")

    raw = (request.POST.get("amount") or "").strip()
    try:
        amount = Decimal(raw)
    except (InvalidOperation, TypeError):
        messages.error(request, "Enter the amount taken out.")
        return redirect("finance:cash?sheet=drop")

    if amount <= 0:
        messages.error(request, "Enter the amount taken out.")
        return redirect("finance:cash?sheet=drop")

    totals = cash_svc.shift_totals(shift)
    if amount > totals.expected:
        messages.error(
            request,
            "Check the amount: it is more than the drawer should hold.",
        )
        return redirect("finance:cash?sheet=drop")

    handed_to = (request.POST.get("handed_to") or "").strip()
    if not handed_to:
        messages.error(request, "Choose who received the cash.")
        return redirect("finance:cash?sheet=drop")

    note = (request.POST.get("note") or "").strip()
    user = request.user if request.user.is_authenticated else None

    CashDrop.objects.create(
        shift=shift,
        amount=amount,
        handed_to=handed_to,
        at=timezone.now(),
        by=user,
        note=note,
    )
    messages.success(
        request,
        f"{money_bdt(amount)} handed to {handed_to} · recorded on {shift.number}",
    )
    return redirect("finance:cash")