from __future__ import annotations

import json
from datetime import date

from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.reservations.services.guest_search import is_phone_query, phone_key

from apps.inventory.services.permissions import can_rate_override
from apps.reservations.services.availability import availability_for_stay
from apps.reservations.services.booking import BookingError, create_booking, parse_payload
from apps.reservations.services.guest_search import search_guests
from apps.reservations.services.permissions import can_book
from apps.reservations.views.mixins import PropertyShellMixin


def _property_or_403(request):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()
    if not can_book(request, property):
        return None, None, HttpResponseForbidden()
    return mixin, property, None


def _type_availability_json(avail):
    return [
        {
            "type_id": a.type_id,
            "name": a.name,
            "is_hall": a.is_hall,
            "base_rate": str(a.base_rate),
            "max_occupancy": a.max_occupancy,
            "free_count": a.free_count,
            "fits": a.fits,
            "sold_out": a.sold_out,
            "rooms": [
                {
                    "id": r.id,
                    "number": r.number,
                    "floor_code": r.floor_code,
                }
                for r in a.rooms
            ],
        }
        for a in avail
    ]


@require_GET
def booking_availability(request):
    denied = _property_or_403(request)
    _, property, resp = denied
    if resp:
        return resp

    ci_raw = request.GET.get("ci", "")
    co_raw = request.GET.get("co", "")
    try:
        adults = max(1, int(request.GET.get("adults") or 1))
    except ValueError:
        adults = 1
    try:
        check_in = date.fromisoformat(ci_raw)
        check_out = date.fromisoformat(co_raw)
    except ValueError:
        return JsonResponse({"error": "Invalid dates."}, status=400)

    avail = availability_for_stay(property, check_in, check_out, adults)
    return JsonResponse({"types": _type_availability_json(avail)})


@require_GET
def booking_guest_search(request):
    denied = _property_or_403(request)
    _, property, resp = denied
    if resp:
        return resp

    q = request.GET.get("q", "")
    guests, total = search_guests(property, q)
    raw = (q or "").strip()
    is_phone = is_phone_query(raw)
    key = phone_key(raw)
    query_ready = len(raw) >= 2 and not (is_phone and len(key) < 4)
    phone_ok = len(key) == 11 and key.startswith("01")
    payload = {
        "guests": guests,
        "query": raw,
        "query_ready": query_ready,
        "is_phone_query": is_phone,
        "phone_ok": phone_ok,
        "more": max(0, total - len(guests)),
        "q_err": "",
    }
    if request.headers.get("HX-Request"):
        return render(
            request, "reservations/partials/guest_suggestions.html", payload
        )
    return JsonResponse(
        {
            "guests": [
                {
                    "id": g.id,
                    "name": g.name,
                    "phone": g.phone,
                    "email": g.email,
                    "company": g.company,
                    "company_pays": g.company_pays,
                    "stay_count": g.stay_count,
                    "last_stay": g.last_stay.isoformat() if g.last_stay else None,
                }
                for g in guests
            ],
            "total": total,
            "more": payload["more"],
        }
    )


@require_POST
def booking_create(request):
    mixin, property, resp = _property_or_403(request)
    if resp:
        return resp

    content_type = request.content_type or ""
    guest_id_front = None
    guest_id_back = None
    if "multipart/form-data" in content_type:
        raw = request.POST.get("data", "")
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid request body."}, status=400)
        guest_id_front = request.FILES.get("guest_id_front")
        guest_id_back = request.FILES.get("guest_id_back")
    else:
        try:
            data = json.loads(request.body.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({"error": "Invalid request body."}, status=400)

    try:
        payload = parse_payload(data)
        res = create_booking(
            property,
            request.user,
            payload,
            can_rate_override=can_rate_override(request, property),
            guest_id_front=guest_id_front,
            guest_id_back=guest_id_back,
        )
    except BookingError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(
        {
            "code": res.code,
            "reservation_id": res.pk,
            "redirect": reverse("reservations:grid"),
            "message": f"Booked {res.code} · {res.room.number}",
        }
    )