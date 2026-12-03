from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.audit.utils import record_event
from apps.inventory.forms import RoomCreateForm, RoomUpdateForm
from apps.inventory.models import Floor, HousekeepingState, Room, RoomType
from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_book
from apps.inventory.services.permissions import can_manage_rooms
from apps.inventory.services.room_status import (
    count_by_status,
    grouped_room_rows,
    room_can_delete,
)
from apps.inventory.views.mixins import PropertyShellMixin


def _shell(request, page_title):
    mixin = PropertyShellMixin()
    mixin.request = request
    return mixin.get_shell_context(page_title)


def render_rooms_list(
    request,
    *,
    property,
    create_form,
    open_add_sheet=False,
    open_edit_room_id=None,
    status_filter=None,
):
    status_filter = (
        status_filter
        if status_filter is not None
        else request.GET.get("status", "")
    )
    counts, total = count_by_status(property)
    can_edit = can_manage_rooms(request, property)
    groups, _rows = grouped_room_rows(property, status_filter=status_filter)
    context = _shell(request, "Rooms")
    context["page_subtitle"] = "Room list, status, and housekeeping summary"
    context.update(
        {
            "rooms_tab": "list",
            "status_filter": status_filter,
            "status_counts": counts,
            "total_rooms": total,
            "groups": groups,
            "create_form": create_form,
            "can_manage_rooms": can_edit,
            "open_add_sheet": open_add_sheet,
            "open_edit_room_id": open_edit_room_id,
            "property_floors": Floor.objects.filter(property=property).order_by(
                "sort_order", "code"
            ),
            "property_room_types": RoomType.objects.filter(property=property).order_by(
                "sort_order", "name"
            ),
            "has_rows": any(g["rows"] for g in groups),
        }
    )
    return render(request, "inventory/rooms/list.html", context)


@require_http_methods(["GET", "POST"])
@property_permission(can_book)
def rooms_list(request):
    prop = PropertyShellMixin()
    prop.request = request
    property = prop.get_property()
    can_edit = can_manage_rooms(request, property)

    create_form = RoomCreateForm(property=property)
    open_add_sheet = request.GET.get("add") == "1"

    if request.method == "POST":
        if not can_edit:
            return HttpResponseForbidden("You cannot manage rooms.")
        action = request.POST.get("action")
        room = get_object_or_404(
            Room, pk=request.POST.get("room_id"), property=property
        )

        if action == "delete":
            number = room.number
            if not room_can_delete(room):
                messages.error(
                    request,
                    f"Room {number} can't be removed while it appears on a booking or move.",
                )
                return redirect("inventory:rooms_list")
            record_event(
                property,
                "Room removed",
                "Room",
                number,
                user=request.user if request.user.is_authenticated else None,
                before_value=f"{room.room_type.name} · floor {room.floor.code}",
                reason="Deleted in Rooms",
            )
            room.delete()
            messages.success(request, f"Room {number} removed.")
            return redirect("inventory:rooms_list")

        before = f"{room.room_type.name} · floor {room.floor.code}"
        form = RoomUpdateForm(request.POST, instance=room, property=property)
        if form.is_valid():
            form.save()
            room.refresh_from_db()
            record_event(
                property,
                "Room changed",
                "Room",
                room.number,
                user=request.user if request.user.is_authenticated else None,
                before_value=before,
                after_value=f"{room.room_type.name} · floor {room.floor.code}",
                reason="Edited in Rooms",
            )
            messages.success(request, f"Room {room.number} saved.")
        else:
            messages.error(request, form.errors.as_text())
            url = reverse("inventory:rooms_list")
            qs = [f"edit={room.pk}"]
            status = request.POST.get("status_filter", "").strip()
            if status:
                qs.append(f"status={status}")
            return redirect(f"{url}?{'&'.join(qs)}")

        return redirect("inventory:rooms_list")

    open_edit_room_id = request.GET.get("edit")
    return render_rooms_list(
        request,
        property=property,
        create_form=create_form,
        open_add_sheet=open_add_sheet,
        open_edit_room_id=open_edit_room_id,
    )


@require_http_methods(["POST"])
@property_permission(can_manage_rooms)
def room_create(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    form = RoomCreateForm(request.POST, property=property)
    if form.is_valid():
        room = form.save()
        if not room.room_type.is_hall:
            HousekeepingState.objects.get_or_create(room=room)
        record_event(
            property,
            "Room added",
            "Room",
            room.number,
            user=request.user if request.user.is_authenticated else None,
            after_value=room.room_type.name,
            reason="Added in Rooms",
        )
        messages.success(request, f"Room {room.number} added.")
        return redirect("inventory:rooms_list")
    return render_rooms_list(
        request,
        property=property,
        create_form=form,
        open_add_sheet=True,
    )