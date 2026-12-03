import json

from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from apps.inventory.models import HousekeepingStatus, Room
from apps.accounts.decorators import property_permission
from apps.inventory.services.permissions import (
    can_manage_rooms,
    can_mark_ready,
    can_room_board,
)
from apps.inventory.services.room_board import (
    HK_LABELS,
    RoomBoardError,
    back_in_service,
    build_room_board,
    build_room_board_sheet,
    next_hk_transition,
    set_housekeeping_status,
    set_out_of_service,
    toggle_dnd,
    toggle_inspection_step,
    toggle_notify_when_ready,
    toggle_priority,
)
from apps.inventory.views.mixins import PropertyShellMixin
from apps.properties.models import PropertySettings
from apps.reservations.services.permissions import can_edit_reservation


def _filter_mode(request) -> str:
    raw = (request.GET.get("filter") or request.POST.get("filter") or "all").strip()
    return "clean" if raw == "clean" else "all"


def _board_context(request, property) -> dict:
    can_board = can_room_board(request, property)
    can_edit_names = can_edit_reservation(request, property)
    can_manage = can_manage_rooms(request, property)
    settings_obj, _ = PropertySettings.objects.get_or_create(property=property)
    inspection_enabled = bool(settings_obj.housekeeping_inspection_enabled)
    can_ready = can_mark_ready(
        request, property, inspection_enabled=inspection_enabled
    )

    ctx = build_room_board(
        property,
        filter_mode=_filter_mode(request),
        can_board=can_board,
        can_ready=can_ready,
        can_edit_names=can_edit_names,
    )
    ctx.update(
        {
            "can_board": can_board,
            "can_manage_rooms": can_manage,
            "can_edit_names": can_edit_names,
            "board_panel_url": reverse("board:panel"),
            "inspection_toggle_url": reverse("board:toggle_inspection"),
        }
    )
    return ctx


def _sheet_context(request, property, room: Room) -> dict:
    can_board = can_room_board(request, property)
    can_edit_names = can_edit_reservation(request, property)
    settings_obj, _ = PropertySettings.objects.get_or_create(property=property)
    inspection_enabled = bool(settings_obj.housekeeping_inspection_enabled)
    can_ready = can_mark_ready(
        request, property, inspection_enabled=inspection_enabled
    )
    ctx = build_room_board_sheet(
        room,
        can_board=can_board,
        can_ready=can_ready,
        can_edit_names=can_edit_names,
        inspection_enabled=inspection_enabled,
    )
    ctx["filter_mode"] = _filter_mode(request)
    return ctx


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


@ensure_csrf_cookie
@require_GET
@property_permission(can_room_board)
def room_board(request):
    mixin = PropertyShellMixin()
    mixin.active_nav_id = "board"
    mixin.page_subtitle = "Housekeeping status, out-of-service flags, and priorities"
    mixin.request = request
    property = mixin.get_property()

    ctx = mixin.get_shell_context("Room board")
    ctx.update(_board_context(request, property))
    return render(request, "inventory/board/index.html", ctx)


@require_GET
@property_permission(can_room_board)
def room_board_panel(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    return render(
        request,
        "inventory/board/_board_content.html",
        _board_context(request, property),
    )


@require_GET
@property_permission(can_room_board)
def room_board_sheet(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    room = get_object_or_404(
        Room.objects.select_related("room_type", "floor", "housekeeping"),
        pk=pk,
        property=property,
        room_type__is_hall=False,
    )
    return render(
        request,
        "inventory/board/_room_sheet.html",
        _sheet_context(request, property, room),
    )


@require_POST
@property_permission(can_room_board)
def room_board_action(request, pk: int):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    room = get_object_or_404(
        Room.objects.select_related("room_type", "floor", "housekeeping"),
        pk=pk,
        property=property,
        room_type__is_hall=False,
    )
    action = (request.POST.get("action") or "").strip()
    source = (request.POST.get("source") or "tile").strip()
    filter_mode = _filter_mode(request)

    can_board = can_room_board(request, property)
    can_names = can_edit_reservation(request, property)

    if action in ("priority", "notify"):
        if not can_names:
            return HttpResponseForbidden("You cannot update desk priorities.")
    elif not can_board:
        return HttpResponseForbidden("You cannot update the room board.")

    settings_obj, _ = PropertySettings.objects.get_or_create(property=property)
    inspection_enabled = bool(settings_obj.housekeeping_inspection_enabled)
    can_ready = can_mark_ready(
        request, property, inspection_enabled=inspection_enabled
    )

    toast_text = ""
    toast_kind = "ok"
    undo_payload = None
    open_oos_form = False

    try:
        if action == "next":
            current_hk = (
                room.housekeeping.status
                if hasattr(room, "housekeeping") and room.housekeeping
                else HousekeepingStatus.TO_CLEAN
            )
            nxt = next_hk_transition(
                current_hk,
                inspection_enabled=inspection_enabled,
                user_can_ready=can_ready,
            )
            if not nxt:
                raise RoomBoardError("No status update available for this room.")
            target_status, _label = nxt
            _hk, told = set_housekeeping_status(
                room, new_status=target_status, user=request.user
            )
            if target_status == HousekeepingStatus.READY:
                toast_text = f"Room {room.number} is ready." + (
                    " The desk has been told." if told else ""
                )
            else:
                toast_text = (
                    f"Room {room.number} is cleaned. It is ready once someone checks it."
                )
            undo_payload = {
                "url": reverse("board:room_action", kwargs={"pk": room.pk}),
                "undo_status": current_hk,
                "source": source,
            }
        elif action == "to_clean":
            current_hk = (
                room.housekeeping.status
                if hasattr(room, "housekeeping") and room.housekeeping
                else HousekeepingStatus.TO_CLEAN
            )
            if current_hk == HousekeepingStatus.CLEANED and not can_ready:
                return HttpResponseForbidden("You cannot send cleaned rooms back.")
            why = (
                "sent back to clean"
                if current_hk == HousekeepingStatus.CLEANED
                else "marked by hand"
            )
            set_housekeeping_status(
                room,
                new_status=HousekeepingStatus.TO_CLEAN,
                user=request.user,
                reason=why,
            )
            toast_text = f"Room {room.number} is on the cleaning list."
            undo_payload = {
                "url": reverse("board:room_action", kwargs={"pk": room.pk}),
                "undo_status": current_hk,
                "source": source,
            }
        elif action == "undo":
            restore = (request.POST.get("undo_status") or "").strip()
            if restore not in HK_LABELS:
                raise RoomBoardError("Nothing to undo.")
            set_housekeeping_status(
                room, new_status=restore, user=request.user, reason="undone"
            )
            toast_text = (
                f"Undone. Room {room.number} is back to {HK_LABELS[restore]}."
            )
        elif action == "oos":
            reason = request.POST.get("oos_reason", "")
            start_date = request.POST.get("oos_start_date", "")
            end_date = request.POST.get("oos_end_date", "")
            set_out_of_service(
                room,
                reason=reason,
                start_date=start_date,
                end_date=end_date,
                user=request.user,
            )
            toast_text = f"Room {room.number} is out of service."
        elif action == "oos_end":
            back_in_service(room, user=request.user)
            toast_text = (
                f"Room {room.number} is back in service and on the cleaning list."
            )
        elif action == "dnd":
            hk = toggle_dnd(room, user=request.user)
            toast_text = (
                f"Room {room.number} marked Do not disturb today."
                if hk.dnd
                else f"Do not disturb cleared for Room {room.number}."
            )
        elif action == "priority":
            _hk, turned_on = toggle_priority(room, user=request.user)
            toast_text = (
                f"Room {room.number} is first in line on the Room board."
                if turned_on
                else f"Room {room.number} is no longer first in line."
            )
        elif action == "notify":
            hk = toggle_notify_when_ready(room, user=request.user)
            toast_text = (
                f"You will be told when Room {room.number} is ready."
                if hk.notify_when_ready
                else f"You will not be told about Room {room.number}."
            )
        else:
            raise RoomBoardError("Unknown action.")
    except RoomBoardError as exc:
        toast_text = str(exc)
        toast_kind = "bad"
        if action == "oos":
            open_oos_form = True

    room.refresh_from_db()

    if not _is_htmx(request):
        if toast_kind == "bad":
            messages.error(request, toast_text)
        elif toast_text:
            messages.success(request, toast_text)
        url = reverse("board:index")
        if filter_mode == "clean":
            url = f"{url}?filter=clean"
        return redirect(url)

    triggers: dict = {
        "boardToast": {
            "text": toast_text,
            "kind": toast_kind,
            "undo": undo_payload,
        }
    }
    if source == "sheet":
        triggers["boardRefresh"] = True
        sheet_ctx = _sheet_context(request, property, room)
        sheet_ctx["open_oos_form"] = open_oos_form
        sheet_ctx["oos_error"] = toast_text if open_oos_form else ""
        if open_oos_form:
            sheet_ctx["oos_reason_value"] = request.POST.get("oos_reason", "")
            sheet_ctx["oos_start_value"] = request.POST.get("oos_start_date", "")
            sheet_ctx["oos_end_value"] = request.POST.get("oos_end_date", "")
        response = render(request, "inventory/board/_room_sheet.html", sheet_ctx)
    else:
        response = render(
            request,
            "inventory/board/_board_content.html",
            _board_context(request, property),
        )

    response["HX-Trigger"] = json.dumps(triggers)
    return response


@require_POST
@property_permission(can_manage_rooms)
def room_board_toggle_inspection(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    if not can_manage_rooms(request, property):
        return HttpResponseForbidden("You cannot change room settings.")

    enabled = toggle_inspection_step(property, user=request.user)
    msg = (
        "Inspection step on. Rooms go Cleaned, then Ready after a check."
        if enabled
        else "Inspection step off. One tap marks a room Ready."
    )
    if not _is_htmx(request):
        messages.success(request, msg)
        url = reverse("board:index")
        if _filter_mode(request) == "clean":
            url = f"{url}?filter=clean"
        return redirect(url)

    response = render(
        request,
        "inventory/board/_board_content.html",
        _board_context(request, property),
    )
    response["HX-Trigger"] = json.dumps(
        {"boardToast": {"text": msg, "kind": "ok", "undo": None}}
    )
    return response
