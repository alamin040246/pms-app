from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, render, redirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.models import BuiltinRole, PropertyMembership
from apps.accounts.views.nav import shell_context
from apps.finance.models import ExpenseCategory
from apps.finance.services import expenses as exp_svc
from apps.inventory.services.property_context import get_active_property
from apps.maintenance.forms import MaintenanceTicketCreateForm
from apps.maintenance.models import MaintenanceTicket, TicketHistory


class PropertyShellMixin:
    """Attach Bedlu shell context to maintenance views."""

    active_nav_id = "maintenance"
    page_subtitle = ""

    def get_property(self):
        return get_active_property(self.request)

    def get_shell_context(self, page_title):
        return shell_context(
            self.request,
            property=self.get_property(),
            active_id=self.active_nav_id,
            page_title=page_title,
            page_subtitle=self.page_subtitle,
        )


def _list_context(request, property, create_form=None, open_add_sheet=False):
    tickets = (
        MaintenanceTicket.objects.filter(property=property)
        .select_related("room", "reported_by")
        .order_by("-reported_at")
    )
    mixin = PropertyShellMixin()
    mixin.request = request
    context = mixin.get_shell_context("Maintenance")
    context["page_subtitle"] = "Open and closed maintenance tickets"
    context["tickets"] = tickets
    context["open_tickets"] = tickets.filter(is_open=True)
    context["create_form"] = create_form or MaintenanceTicketCreateForm(
        property=property
    )
    context["open_add_sheet"] = open_add_sheet
    return context


def tickets_list(request):
    prop = PropertyShellMixin()
    prop.request = request
    property = prop.get_property()
    create_form = MaintenanceTicketCreateForm(property=property)
    open_add_sheet = request.GET.get("add") == "1"
    return render(
        request,
        "maintenance/tickets/list.html",
        _list_context(request, property, create_form, open_add_sheet),
    )


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _can_fix(request, property):
    membership = None
    if request.user.is_authenticated:
        membership = (
            PropertyMembership.objects.filter(
                property=property,
                user=request.user,
                is_active=True,
            )
            .select_related("custom_role")
            .first()
        )
    if membership is None and settings.DEBUG:
        return True
    if not membership:
        return False
    if membership.can_fix:
        return True
    if membership.custom_role is None:
        return membership.builtin_role in (
            BuiltinRole.ADMIN,
            BuiltinRole.MANAGER,
        )
    return False


def _ticket_where(ticket):
    if ticket.room_id:
        return f"Room {ticket.room.number}"
    return ticket.area or "—"


def _user_label(user):
    if not user:
        return "System"
    return getattr(user, "display_name", None) or user.email or "System"


@require_GET
def ticket_panel(request):
    property = get_active_property(request)
    ticket_id = request.GET.get("id")
    action = request.GET.get("action", "")
    if not ticket_id:
        return render(request, "maintenance/tickets/_panel.html", status=404)

    ticket = get_object_or_404(
        MaintenanceTicket.objects.select_related("room", "reported_by", "closed_by"),
        pk=ticket_id,
        property=property,
    )
    can_fix = _can_fix(request, property)
    from django.db.models import Sum
    from django.db.models.functions import Coalesce

    cost = ticket.expenses.filter(is_voided=False).aggregate(
        t=Coalesce(Sum("amount"), Decimal("0"))
    )["t"]

    if action == "close":
        if not can_fix or not ticket.is_open:
            return HttpResponseForbidden("Forbidden")
        return render(
            request,
            "maintenance/tickets/_close_sheet.html",
            {
                "ticket": ticket,
                "ticket_where": _ticket_where(ticket),
                "today": timezone.localdate(),
                "payees": exp_svc.payee_suggestions(property),
                "can_fix": can_fix,
            },
        )

    return render(
        request,
        "maintenance/tickets/_panel.html",
        {
            "ticket": ticket,
            "ticket_where": _ticket_where(ticket),
            "can_fix": can_fix,
            "repair_cost": cost,
        },
    )


@require_POST
def ticket_close(request, pk):
    property = get_active_property(request)
    if not _can_fix(request, property):
        return HttpResponseForbidden("Forbidden")

    ticket = get_object_or_404(
        MaintenanceTicket, pk=pk, property=property, is_open=True
    )
    note = (request.POST.get("note") or "").strip()
    raw_amt = (request.POST.get("amount") or "").strip()
    try:
        amount = Decimal(raw_amt) if raw_amt else Decimal("0")
    except (InvalidOperation, TypeError):
        messages.error(request, "The cost cannot be negative.")
        return redirect("maintenance:tickets_list")
    if amount < 0:
        messages.error(request, "The cost cannot be negative.")
        return redirect("maintenance:tickets_list")

    pay_now = request.POST.get("pay_timing") == "now"
    pay_method = (request.POST.get("pay_method") or "cash").strip().lower()
    pay_txn = (request.POST.get("pay_transaction_id") or "").strip()
    due_date_raw = (request.POST.get("due_date") or "").strip()
    payee = (request.POST.get("payee") or "").strip()
    attachment = request.FILES.get("attachment")

    if amount > 0 and pay_now and pay_method == "bkash" and not pay_txn:
        messages.error(request, "Enter the bKash transaction ID.")
        return redirect("maintenance:tickets_list")

    user = request.user if request.user.is_authenticated else None
    now = timezone.now()

    if amount > 0:
        desc = note or f"{ticket.item} repair · {_ticket_where(ticket)}"
        due_date = None
        if not pay_now and due_date_raw:
            try:
                from datetime import date

                due_date = date.fromisoformat(due_date_raw)
            except ValueError:
                due_date = timezone.localdate()
        exp_svc.record_expense(
            property=property,
            user=user,
            category=ExpenseCategory.MAINT,
            expense_date=timezone.localdate(),
            description=desc,
            amount=amount,
            payee=payee,
            is_paid=pay_now,
            pay_method=pay_method if pay_now else "",
            pay_transaction_id=pay_txn if pay_now else "",
            due_date=due_date if not pay_now else None,
            ticket=ticket,
            attachment=attachment,
            history_note=f"Recorded · closing {ticket.number}",
        )

    ticket.is_open = False
    ticket.closed_at = now
    ticket.closed_by = user
    if note:
        ticket.note = note
    ticket.save(update_fields=["is_open", "closed_at", "closed_by", "note"])

    cost_msg = ""
    if amount > 0:
        unpaid = "" if pay_now else " (unpaid)"
        cost_msg = f"cost {amount}{unpaid}"
    else:
        cost_msg = "no cost"
    TicketHistory.objects.create(
        ticket=ticket,
        at=now,
        actor=_user_label(user),
        text=f"Closed · {cost_msg}" + (f" · {note}" if note else ""),
    )

    messages.success(
        request,
        f"{ticket.number} closed"
        + (f" · {amount} added to Expenses" if amount > 0 else ""),
    )
    return redirect("maintenance:tickets_list")


def ticket_create(request):
    prop = PropertyShellMixin()
    prop.request = request
    property = prop.get_property()

    if request.method != "POST":
        return redirect("maintenance:tickets_list")

    form = MaintenanceTicketCreateForm(request.POST, property=property)
    if form.is_valid():
        ticket = form.save(
            property=property,
            reported_by=request.user if request.user.is_authenticated else None,
        )
        messages.success(request, f"Ticket {ticket.number} created.")
        return redirect("maintenance:tickets_list")

    messages.error(request, form.errors.as_text())
    return render(
        request,
        "maintenance/tickets/list.html",
        _list_context(request, property, form, open_add_sheet=True),
    )
