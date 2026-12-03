from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.audit.utils import record_event
from apps.inventory.forms import ChargeCatalogPriceForm
from apps.inventory.models import ChargeCatalog, ChargeGroup
from apps.accounts.decorators import property_permission
from apps.inventory.services.permissions import can_manage_rooms, can_rate_override
from apps.inventory.views.mixins import PropertyShellMixin


def _shell(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    return mixin.get_shell_context("Rooms")


def _money(val):
    if val is None:
        return "Typed each time"
    return f"৳{val:,.0f}"


@require_http_methods(["GET", "POST"])
@property_permission(can_manage_rooms)
def room_charges(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    can_rate = can_rate_override(request, property)

    if request.method == "POST":
        if not can_rate:
            return HttpResponseForbidden()
        charge = get_object_or_404(
            ChargeCatalog, pk=request.POST.get("charge_id"), property=property
        )
        form = ChargeCatalogPriceForm(request.POST, instance=charge)
        if form.is_valid():
            reason = (form.cleaned_data.get("reason") or "").strip()
            new_price = form.cleaned_data["default_price"]
            if new_price is not None and not reason:
                messages.error(request, "Enter a reason for the price change.")
            else:
                old = charge.default_price
                charge.default_price = new_price
                charge.save(update_fields=["default_price"])
                record_event(
                    property,
                    "Charge price change",
                    "Charge",
                    charge.name,
                    user=request.user if request.user.is_authenticated else None,
                    before_value=_money(old),
                    after_value=_money(new_price),
                    reason=reason or "Edited in Charges & prices",
                )
                messages.success(request, f"{charge.name} price saved.")
                return redirect("inventory:room_charges")
        messages.error(request, form.errors.as_text())

    sections = []
    for group_key, group_label in ChargeGroup.choices:
        charges = ChargeCatalog.objects.filter(
            property=property, group=group_key
        ).order_by("name")
        rows = []
        for c in charges:
            rows.append(
                {
                    "charge": c,
                    "form": ChargeCatalogPriceForm(instance=c),
                }
            )
        sections.append({"label": group_label, "group": group_key, "rows": rows})

    context = _shell(request)
    context["page_subtitle"] = "Folio charges and default prices"
    context.update(
        {
            "rooms_tab": "charges",
            "sections": sections,
            "can_rate_override": can_rate,
        }
    )
    return render(request, "inventory/rooms/charges.html", context)