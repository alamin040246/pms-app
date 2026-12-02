from django.contrib import messages
from django.shortcuts import render, redirect

from apps.accounts.views.nav import shell_context
from apps.inventory.services.property_context import get_active_property
from apps.maintenance.forms import MaintenanceTicketCreateForm
from apps.maintenance.models import MaintenanceTicket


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
