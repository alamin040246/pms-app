from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.audit.utils import record_event
from apps.inventory.forms import RoomTypeCreateForm, RoomTypeEditForm, RoomTypeRateForm
from apps.inventory.models import Room, RoomType
from apps.accounts.decorators import property_permission
from apps.inventory.services.permissions import can_manage_rooms, can_rate_override
from apps.inventory.views.mixins import PropertyShellMixin


def _shell(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    return mixin.get_shell_context("Rooms")


@require_http_methods(["GET", "POST"])
@property_permission(can_manage_rooms)
def room_types(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    can_edit = can_manage_rooms(request, property)
    can_rate = can_rate_override(request, property)

    create_form = RoomTypeCreateForm(property=property)
    open_add_sheet = False
    panel_edit_pk = None
    panel_rate_pk = None
    failed_edit_forms = {}
    failed_rate_forms = {}

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            if not can_edit:
                return HttpResponseForbidden()
            create_form = RoomTypeCreateForm(request.POST, property=property)
            if create_form.is_valid():
                rt = create_form.save()
                record_event(
                    property,
                    "Room type added",
                    "Room type",
                    rt.name,
                    user=request.user if request.user.is_authenticated else None,
                    after_value=f"{rt.base_rate} a night",
                    reason="Added in Rooms",
                )
                messages.success(request, f"{rt.name} added.")
                return redirect("inventory:room_types")
            open_add_sheet = True
            messages.error(request, "Fix the errors below and try again.")
        elif action == "edit":
            if not can_edit:
                return HttpResponseForbidden()
            pk = request.POST.get("room_type_id")
            rt = get_object_or_404(RoomType, pk=pk, property=property)
            form = RoomTypeEditForm(request.POST, instance=rt, property=property)
            if form.is_valid():
                before = f"{rt.name} · sleeps {rt.max_occupancy}"
                form.save()
                rt.refresh_from_db()
                record_event(
                    property,
                    "Room type changed",
                    "Room type",
                    rt.name,
                    user=request.user if request.user.is_authenticated else None,
                    before_value=before,
                    after_value=f"{rt.name} · sleeps {rt.max_occupancy}",
                    reason="Edited in Rooms",
                )
                messages.success(request, f"{rt.name} saved.")
                return redirect("inventory:room_types")
            failed_edit_forms[rt.pk] = form
            panel_edit_pk = rt.pk
            messages.error(request, "Fix the errors below and try again.")
        elif action == "rate":
            if not can_rate:
                return HttpResponseForbidden()
            pk = request.POST.get("room_type_id")
            rt = get_object_or_404(RoomType, pk=pk, property=property)
            form = RoomTypeRateForm(request.POST)
            if form.is_valid():
                new_rate = form.cleaned_data["base_rate"]
                reason = form.cleaned_data["reason"].strip()
                if not reason:
                    failed_rate_forms[rt.pk] = form
                    panel_rate_pk = rt.pk
                    messages.error(request, "Enter a reason for the rate change.")
                else:
                    old = rt.base_rate
                    rt.base_rate = new_rate
                    rt.save(update_fields=["base_rate"])
                    record_event(
                        property,
                        "Base rate change",
                        "Room type",
                        rt.name,
                        user=request.user if request.user.is_authenticated else None,
                        before_value=str(old),
                        after_value=str(new_rate),
                        reason=reason,
                    )
                    messages.success(
                        request, f"{rt.name} is now {new_rate} per night."
                    )
                    return redirect("inventory:room_types")
            else:
                failed_rate_forms[rt.pk] = form
                panel_rate_pk = rt.pk
                messages.error(request, "Fix the errors below and try again.")

    types = []
    for rt in RoomType.objects.filter(property=property).order_by(
        "sort_order", "code"
    ):
        room_count = Room.objects.filter(property=property, room_type=rt).count()
        types.append(
            {
                "room_type": rt,
                "room_count": room_count,
                "edit_form": failed_edit_forms.get(rt.pk)
                or RoomTypeEditForm(instance=rt, property=property),
                "rate_form": failed_rate_forms.get(rt.pk)
                or RoomTypeRateForm(initial={"base_rate": rt.base_rate}),
            }
        )

    context = _shell(request)
    context["page_subtitle"] = "Room types, base rates, and descriptions"
    context.update(
        {
            "rooms_tab": "types",
            "types": types,
            "create_form": create_form,
            "open_add_sheet": open_add_sheet,
            "panel_edit_pk": panel_edit_pk,
            "panel_rate_pk": panel_rate_pk,
            "can_manage_rooms": can_edit,
            "can_rate_override": can_rate,
        }
    )
    return render(request, "inventory/rooms/types.html", context)