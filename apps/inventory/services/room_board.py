from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime

from django.db import transaction
from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.audit.utils import record_event
from apps.inventory.models import (
    HousekeepingLog,
    HousekeepingState,
    HousekeepingStatus,
    OutOfOrderPeriod,
    Room,
)
from apps.inventory.services.room_status import (
    active_ooo_for_room,
    arrival_today_reservation,
    business_today,
    current_reservation,
)
from apps.properties.models import PropertySettings
from apps.reservations.models import Reservation, ReservationStatus

HK_LABELS = dict(HousekeepingStatus.choices)


class RoomBoardError(Exception):
    """Domain validation error for Room Board transitions."""


def ordinal(n: int) -> str:
    if 10 < (n % 100) < 14:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def floor_heading(floor) -> str:
    if floor.name:
        return floor.name
    if floor.level is not None:
        return f"{ordinal(floor.level)} floor"
    return floor.code


def guest_surname(guest) -> str:
    name = (getattr(guest, "name", "") or "").strip()
    if not name:
        return ""
    return name.split()[-1]


def _actor_user(user):
    if user and getattr(user, "is_authenticated", False):
        return user
    return None


def _ensure_hk_state(room: Room) -> HousekeepingState:
    state, _ = HousekeepingState.objects.get_or_create(
        room=room,
        defaults={"status": HousekeepingStatus.TO_CLEAN},
    )
    return state


def next_hk_transition(
    hk_status: str,
    *,
    inspection_enabled: bool,
    user_can_ready: bool,
) -> tuple[str, str] | None:
    if hk_status == HousekeepingStatus.TO_CLEAN:
        if inspection_enabled:
            return (HousekeepingStatus.CLEANED, "Cleaned")
        return (HousekeepingStatus.READY, "Ready")
    if hk_status == HousekeepingStatus.CLEANED:
        if user_can_ready:
            return (HousekeepingStatus.READY, "Ready")
        return None
    return None


def oos_dates_for_hk(
    hk: HousekeepingState | None, fallback_date: date
) -> tuple[date | None, date | None]:
    if not hk or not (hk.out_of_service_reason or "").strip():
        return None, None
    start = hk.out_of_service_start
    if start is None:
        start = (
            timezone.localdate(hk.out_of_service_at)
            if hk.out_of_service_at
            else fallback_date
        )
    return start, hk.out_of_service_end


def _oos_covers_date(start: date | None, end: date | None, on_date: date) -> bool:
    if start is None:
        return False
    return start <= on_date and (end is None or end > on_date)


def _format_oos_range(start: date | None, end: date | None) -> str:
    if start is None:
        return ""
    start_lbl = start.strftime("%d %b").lstrip("0")
    if end is not None:
        end_lbl = end.strftime("%d %b").lstrip("0")
        return f"{start_lbl} → {end_lbl}"
    return f"from {start_lbl}"


def _is_first_in_line(
    hk: HousekeepingState | None,
    *,
    ooo_period: OutOfOrderPeriod | None,
    arrival_res: Reservation | None,
    today,
) -> bool:
    if not hk or not hk.priority_reservation_id:
        return False
    oos_start, oos_end = oos_dates_for_hk(hk, today)
    if ooo_period or _oos_covers_date(oos_start, oos_end, today):
        return False
    if hk.status == HousekeepingStatus.READY:
        return False
    res = hk.priority_reservation or arrival_res
    return bool(
        res
        and res.status == ReservationStatus.CONFIRMED
        and res.check_in == today
    )


def _occupancy_info(
    *,
    checked_in_res: Reservation | None,
    arrival_res: Reservation | None,
    ooo_period: OutOfOrderPeriod | None,
    today,
) -> dict:
    if ooo_period:
        return {
            "kind": "ooo",
            "label": "Out of order",
            "dot_class": "is-ooo",
            "res": None,
            "arr": None,
            "ooo": ooo_period,
            "note": ooo_period.reason,
        }
    if checked_in_res and checked_in_res.check_out <= today:
        return {
            "kind": "dep",
            "label": "Leaving · arrival today" if arrival_res else "Leaving today",
            "dot_class": "is-occ is-dep",
            "res": checked_in_res,
            "arr": arrival_res,
            "ooo": None,
            "note": "",
        }
    if checked_in_res:
        return {
            "kind": "in",
            "label": "In house",
            "dot_class": "is-occ",
            "res": checked_in_res,
            "arr": None,
            "ooo": None,
            "note": "",
        }
    if arrival_res:
        return {
            "kind": "arr",
            "label": "Arriving today",
            "dot_class": "is-arr",
            "res": arrival_res,
            "arr": arrival_res,
            "ooo": None,
            "note": "",
        }
    return {
        "kind": "free",
        "label": "Free",
        "dot_class": "is-free",
        "res": None,
        "arr": None,
        "ooo": None,
        "note": "",
    }


def _cleaning_rank(tile: dict) -> int:
    if tile["is_ooo"]:
        return 99
    if tile["is_first"]:
        return 0
    if tile["has_arrival"]:
        return 1
    if tile["occ_kind"] == "free":
        return 2
    if tile["occ_kind"] == "dep":
        return 3
    if tile["dnd"]:
        return 9
    return 4


def _build_tile(
    room: Room,
    *,
    checked_in_res: Reservation | None,
    arrival_res: Reservation | None,
    ooo_period: OutOfOrderPeriod | None,
    inspection_enabled: bool,
    can_board: bool,
    can_ready: bool,
    can_edit_names: bool,
    today,
) -> dict:
    hk = getattr(room, "housekeeping", None)
    hk_status = hk.status if hk else HousekeepingStatus.TO_CLEAN
    oos_reason = (hk.out_of_service_reason or "").strip() if hk else ""
    oos_start, oos_end = oos_dates_for_hk(hk, today)
    is_oos = bool(oos_reason) and not ooo_period and _oos_covers_date(oos_start, oos_end, today)
    is_oos_scheduled = (
        bool(oos_reason)
        and not ooo_period
        and oos_start is not None
        and oos_start > today
        and (oos_end is None or oos_end > oos_start)
    )
    oos_date_label = (
        _format_oos_range(oos_start, oos_end)
        if (is_oos or is_oos_scheduled)
        else ""
    )
    is_ooo = bool(ooo_period)

    occ = _occupancy_info(
        checked_in_res=checked_in_res,
        arrival_res=arrival_res,
        ooo_period=ooo_period,
        today=today,
    )
    is_first = _is_first_in_line(
        hk,
        ooo_period=ooo_period,
        arrival_res=arrival_res,
        today=today,
    )
    dnd = bool(hk and hk.dnd) and not is_ooo
    needs_clean = not is_ooo and not is_oos and hk_status != HousekeepingStatus.READY
    urgent = needs_clean and (is_first or bool(occ["arr"]))

    nxt = (
        next_hk_transition(
            hk_status,
            inspection_enabled=inspection_enabled,
            user_can_ready=can_ready,
        )
        if (not is_ooo and not is_oos and can_board)
        else None
    )

    who = ""
    if can_edit_names and occ["res"]:
        who = guest_surname(occ["res"].guest)

    if is_oos:
        sub = f"{oos_reason} · {oos_date_label}" if oos_end else oos_reason
    elif is_ooo:
        sub = occ["note"]
    else:
        sub = ""
    state_key = "ooo" if is_ooo else ("oos" if is_oos else hk_status)

    return {
        "room": room,
        "hk": hk,
        "hk_status": hk_status,
        "hk_label": HK_LABELS.get(hk_status, hk_status),
        "is_ooo": is_ooo,
        "is_oos": is_oos,
        "is_oos_scheduled": is_oos_scheduled,
        "oos_reason": oos_reason,
        "oos_start": oos_start,
        "oos_end": oos_end,
        "oos_date_label": oos_date_label,
        "needs_clean": needs_clean,
        "urgent": urgent,
        "is_first": is_first,
        "priority_at": hk.priority_at if hk else None,
        "priority_by": hk.priority_by if hk else None,
        "dnd": dnd,
        "occ_kind": occ["kind"],
        "occ_label": occ["label"],
        "occ_dot_class": occ["dot_class"],
        "has_arrival": bool(occ["arr"]),
        "arrival_res": occ["arr"],
        "current_res": occ["res"],
        "ooo_period": ooo_period,
        "who": who,
        "sub": sub,
        "state_key": state_key,
        "next_action": nxt,
        "next_status": nxt[0] if nxt else "",
        "next_label": f"Mark {nxt[1].lower()}" if nxt else "",
    }


def _summary_parts(
    *,
    to_clean_count: int,
    arrivals_not_ready_count: int,
    has_arrivals_today: bool,
    oos_count: int,
    ooo_count: int,
) -> list[dict]:
    parts = [
        {
            "text": f"{to_clean_count} room{'s' if to_clean_count != 1 else ''} to clean",
            "attn": False,
        }
    ]
    if arrivals_not_ready_count > 0:
        parts.append(
            {
                "text": f"{arrivals_not_ready_count} needed for today's arrivals",
                "attn": True,
            }
        )
    elif has_arrivals_today:
        parts.append({"text": "every arrival has a ready room", "attn": False})
    if oos_count > 0:
        parts.append(
            {
                "text": f"{oos_count} room{'s' if oos_count != 1 else ''} out of service",
                "attn": False,
            }
        )
    if ooo_count > 0:
        parts.append(
            {
                "text": f"{ooo_count} room{'s' if ooo_count != 1 else ''} out of order",
                "attn": False,
            }
        )
    return parts


def build_room_board(
    property,
    *,
    filter_mode: str = "all",
    can_board: bool = True,
    can_ready: bool = True,
    can_edit_names: bool = True,
    on_date=None,
) -> dict:
    """Build complete Room Board state grouped by floor or cleaning order."""
    today = on_date or business_today()
    settings_obj, _ = PropertySettings.objects.get_or_create(property=property)
    inspection_enabled = bool(settings_obj.housekeeping_inspection_enabled)

    ooo_qs = OutOfOrderPeriod.objects.filter(start_date__lte=today).filter(
        Q(end_date__isnull=True) | Q(end_date__gt=today)
    )
    rooms = list(
        Room.objects.filter(property=property, room_type__is_hall=False)
        .select_related(
            "room_type",
            "floor",
            "housekeeping",
            "housekeeping__priority_reservation",
            "housekeeping__priority_by",
            "housekeeping__updated_by",
        )
        .prefetch_related(
            Prefetch("out_of_order_periods", queryset=ooo_qs, to_attr="_active_ooo")
        )
        .order_by("floor__sort_order", "floor__level", "floor__code", "number")
    )

    room_ids = [r.id for r in rooms]
    checked_in_map = {
        r.room_id: r
        for r in Reservation.objects.filter(
            room_id__in=room_ids,
            status=ReservationStatus.CHECKED_IN,
        ).select_related("guest")
    }
    arrival_map = {
        r.room_id: r
        for r in Reservation.objects.filter(
            room_id__in=room_ids,
            status=ReservationStatus.CONFIRMED,
            check_in=today,
        ).select_related("guest")
    }

    tiles = []
    for room in rooms:
        active_ooo = getattr(room, "_active_ooo", None)
        ooo_period = active_ooo[0] if active_ooo else None
        tiles.append(
            _build_tile(
                room,
                checked_in_res=checked_in_map.get(room.id),
                arrival_res=arrival_map.get(room.id),
                ooo_period=ooo_period,
                inspection_enabled=inspection_enabled,
                can_board=can_board,
                can_ready=can_ready,
                can_edit_names=can_edit_names,
                today=today,
            )
        )

    need_tiles = [
        t
        for t in tiles
        if not t["is_ooo"] and t["hk_status"] != HousekeepingStatus.READY
    ]
    oos_tiles = [t for t in tiles if t["is_oos"]]
    ooo_tiles = [t for t in tiles if t["is_ooo"]]
    arrivals_not_ready = [
        t
        for t in tiles
        if t["has_arrival"]
        and (t["is_ooo"] or t["is_oos"] or t["hk_status"] != HousekeepingStatus.READY)
    ]

    first_in_line = sorted(
        [t for t in tiles if t["is_first"]],
        key=lambda t: (
            t["priority_at"] or datetime.max.replace(tzinfo=timezone.get_current_timezone()),
            t["room"].number,
        ),
    )

    clean_tiles = sorted(
        need_tiles,
        key=lambda t: (
            _cleaning_rank(t),
            t["priority_at"] or datetime.max.replace(tzinfo=timezone.get_current_timezone()),
            t["room"].number,
        ),
    )

    floor_groups_map: OrderedDict[int, dict] = OrderedDict()
    for t in tiles:
        floor = t["room"].floor
        if floor.id not in floor_groups_map:
            floor_groups_map[floor.id] = {
                "floor": floor,
                "heading": floor_heading(floor),
                "tiles": [],
            }
        floor_groups_map[floor.id]["tiles"].append(t)

    mode = "clean" if filter_mode == "clean" else "all"
    hint = (
        "Inspection step on: mark Cleaned, then someone checks and marks Ready."
        if inspection_enabled
        else "One tap marks a room Ready."
    )

    return {
        "filter_mode": mode,
        "inspection_enabled": inspection_enabled,
        "total_count": len(tiles),
        "to_clean_count": len(need_tiles),
        "summary_parts": _summary_parts(
            to_clean_count=len(need_tiles),
            arrivals_not_ready_count=len(arrivals_not_ready),
            has_arrivals_today=bool(arrival_map),
            oos_count=len(oos_tiles),
            ooo_count=len(ooo_tiles),
        ),
        "summary_hint": hint,
        "first_in_line": first_in_line,
        "floor_groups": list(floor_groups_map.values()),
        "clean_tiles": clean_tiles,
    }


def build_room_board_sheet(
    room: Room,
    *,
    can_board: bool,
    can_ready: bool,
    can_edit_names: bool,
    inspection_enabled: bool,
    on_date=None,
) -> dict:
    """Build detail context for a single room's Room Board slide-over sheet."""
    today = on_date or business_today()
    ooo_period = active_ooo_for_room(room.id, today)
    checked_in_res = current_reservation(room)
    arrival_res = arrival_today_reservation(room, today)

    tile = _build_tile(
        room,
        checked_in_res=checked_in_res,
        arrival_res=arrival_res,
        ooo_period=ooo_period,
        inspection_enabled=inspection_enabled,
        can_board=can_board,
        can_ready=can_ready,
        can_edit_names=can_edit_names,
        today=today,
    )

    hk = tile["hk"]
    logs = list(
        HousekeepingLog.objects.filter(room=room)
        .select_related("actor")
        .order_by("-at")[:8]
    )
    history = []
    for entry in logs:
        actor_name = ""
        if entry.actor:
            actor_name = entry.actor.display_name or entry.actor.email
        history.append({"at": entry.at, "actor": actor_name or "System", "message": entry.message})
    if not history and hk and hk.updated_at:
        updater = ""
        if hk.updated_by:
            updater = hk.updated_by.display_name or hk.updated_by.email
        history.append(
            {
                "at": hk.updated_at,
                "actor": updater or "System",
                "message": tile["hk_label"],
            }
        )

    can_mark_back = (
        can_board
        and not tile["is_ooo"]
        and tile["hk_status"] == HousekeepingStatus.READY
    )
    can_send_back = (
        can_board
        and not tile["is_ooo"]
        and tile["hk_status"] == HousekeepingStatus.CLEANED
        and inspection_enabled
        and can_ready
    )
    can_toggle_dnd = (
        can_board
        and not tile["is_ooo"]
        and checked_in_res is not None
    )
    can_priority_or_notify = (
        can_edit_names
        and tile["needs_clean"]
        and not tile["is_oos"]
        and arrival_res is not None
    )

    oos_actor = ""
    if hk and hk.out_of_service_by:
        oos_actor = hk.out_of_service_by.display_name or hk.out_of_service_by.email
    elif hk and hk.updated_by:
        oos_actor = hk.updated_by.display_name or hk.updated_by.email

    hk_actor = ""
    if hk and hk.updated_by:
        hk_actor = hk.updated_by.display_name or hk.updated_by.email

    return {
        "tile": tile,
        "room": room,
        "floor_label": floor_heading(room.floor),
        "checked_in_res": checked_in_res,
        "arrival_res": arrival_res,
        "ooo_period": ooo_period,
        "hk": hk,
        "hk_actor": hk_actor,
        "oos_actor": oos_actor,
        "history": history,
        "can_board": can_board,
        "can_edit_names": can_edit_names,
        "inspection_enabled": inspection_enabled,
        "can_mark_back": can_mark_back,
        "can_send_back": can_send_back,
        "can_set_oos": can_board and not tile["is_ooo"] and not tile["is_oos"],
        "can_back_in_service": can_board
        and not tile["is_ooo"]
        and (tile["is_oos"] or tile["is_oos_scheduled"]),
        "can_toggle_dnd": can_toggle_dnd,
        "can_priority_or_notify": can_priority_or_notify,
        "notify_when_ready": bool(hk and hk.notify_when_ready),
        "oos_arrival_warning": bool(tile["is_oos"] and arrival_res),
        "today_iso": today.isoformat(),
    }


def _log_hk(room: Room, message: str, user) -> None:
    HousekeepingLog.objects.create(
        room=room,
        message=message,
        actor=_actor_user(user),
        at=timezone.now(),
    )


def set_housekeeping_status(
    room: Room,
    *,
    new_status: str,
    user,
    reason: str = "",
) -> tuple[HousekeepingState, bool]:
    if room.room_type.is_hall:
        raise RoomBoardError("Event hall does not use housekeeping status.")
    if new_status not in HK_LABELS:
        raise RoomBoardError("Unknown housekeeping status.")

    actor = _actor_user(user)
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        told_desk = bool(
            new_status == HousekeepingStatus.READY
            and (hk.priority_reservation_id or hk.notify_when_ready)
        )
        hk.status = new_status
        hk.updated_by = actor
        if new_status == HousekeepingStatus.READY:
            hk.priority_reservation = None
            hk.priority_at = None
            hk.priority_by = None
            hk.notify_when_ready = False
        hk.save()
        msg = HK_LABELS[new_status] + (f" · {reason}" if reason else "")
        _log_hk(room, msg, user)
    return hk, told_desk


def _parse_oos_date(raw: date | str | None, *, label: str) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise RoomBoardError(f"Enter a valid {label}.") from exc


def set_out_of_service(
    room: Room,
    *,
    reason: str,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
    user,
) -> HousekeepingState:
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise RoomBoardError("Say what is wrong with the room.")
    if room.room_type.is_hall:
        raise RoomBoardError("Event hall cannot be marked out of service.")

    today = business_today()
    parsed_start = _parse_oos_date(start_date, label="start date") or today
    parsed_end = _parse_oos_date(end_date, label="end date")
    if parsed_end is not None and parsed_end <= parsed_start:
        raise RoomBoardError("End date must be after start date.")

    ooo_overlap = OutOfOrderPeriod.objects.filter(room_id=room.id).filter(
        Q(end_date__isnull=True) | Q(end_date__gt=parsed_start)
    )
    if parsed_end is not None:
        ooo_overlap = ooo_overlap.filter(start_date__lt=parsed_end)
    if ooo_overlap.exists():
        raise RoomBoardError("This room is already out of order.")

    actor = _actor_user(user)
    date_label = _format_oos_range(parsed_start, parsed_end)
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        hk.out_of_service_reason = clean_reason
        hk.out_of_service_start = parsed_start
        hk.out_of_service_end = parsed_end
        hk.out_of_service_at = timezone.now()
        hk.out_of_service_by = actor
        hk.updated_by = actor
        hk.save()
        _log_hk(room, f"Out of service · {clean_reason} · {date_label}", user)
        record_event(
            room.property,
            "Room out of service",
            "Room",
            f"Room {room.number}",
            user=actor,
            before_value="In service",
            after_value=f"Out of service ({date_label})",
            reason=clean_reason,
        )
    return hk


def back_in_service(room: Room, *, user) -> HousekeepingState:
    actor = _actor_user(user)
    today = business_today()
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        old_reason = (hk.out_of_service_reason or "").strip()
        old_start, old_end = oos_dates_for_hk(hk, today)
        was_active = _oos_covers_date(old_start, old_end, today)
        hk.out_of_service_reason = ""
        hk.out_of_service_start = None
        hk.out_of_service_end = None
        hk.out_of_service_at = None
        hk.out_of_service_by = None
        if was_active:
            hk.status = HousekeepingStatus.TO_CLEAN
        hk.updated_by = actor
        hk.save()
        _log_hk(
            room,
            "To clean · back in service" if was_active else "Scheduled out of service cancelled",
            user,
        )
        record_event(
            room.property,
            "Room back in service",
            "Room",
            f"Room {room.number}",
            user=actor,
            before_value=f"Out of service · {old_reason}" if old_reason else "Out of service",
            after_value="In service",
            reason="Fixed" if was_active else "Cancelled",
        )
    return hk


def toggle_dnd(room: Room, *, user) -> HousekeepingState:
    actor = _actor_user(user)
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        hk.dnd = not hk.dnd
        hk.updated_by = actor
        hk.save(update_fields=["dnd", "updated_by", "updated_at"])
        _log_hk(
            room,
            "Do not disturb today" if hk.dnd else "Do not disturb cleared",
            user,
        )
    return hk


def toggle_priority(room: Room, *, user, today=None) -> tuple[HousekeepingState, bool]:
    today = today or business_today()
    actor = _actor_user(user)
    arrival_res = arrival_today_reservation(room, today)
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        turn_on = not bool(hk.priority_reservation_id)
        if turn_on:
            if not arrival_res:
                raise RoomBoardError("No arrival today to put first in line.")
            hk.priority_reservation = arrival_res
            hk.priority_at = timezone.now()
            hk.priority_by = actor
        else:
            hk.priority_reservation = None
            hk.priority_at = None
            hk.priority_by = None
        hk.updated_by = actor
        hk.save()
        _log_hk(
            room,
            "First in line · guest waiting" if turn_on else "Taken out of first in line",
            user,
        )
    return hk, turn_on


def toggle_notify_when_ready(room: Room, *, user) -> HousekeepingState:
    actor = _actor_user(user)
    with transaction.atomic():
        hk = _ensure_hk_state(room)
        hk.notify_when_ready = not hk.notify_when_ready
        hk.updated_by = actor
        hk.save(update_fields=["notify_when_ready", "updated_by", "updated_at"])
        _log_hk(
            room,
            "Desk asked to be told when ready"
            if hk.notify_when_ready
            else "Desk no longer asked to be told",
            user,
        )
    return hk


def toggle_inspection_step(property, *, user) -> bool:
    actor = _actor_user(user)
    with transaction.atomic():
        settings_obj, _ = PropertySettings.objects.get_or_create(property=property)
        was = bool(settings_obj.housekeeping_inspection_enabled)
        settings_obj.housekeeping_inspection_enabled = not was
        settings_obj.save(update_fields=["housekeeping_inspection_enabled"])
        record_event(
            property,
            "Setting changed",
            "Property",
            "Inspection step",
            user=actor,
            before_value="On" if was else "Off",
            after_value="On" if settings_obj.housekeeping_inspection_enabled else "Off",
            reason="Changed on the Room board",
        )
    return settings_obj.housekeeping_inspection_enabled
