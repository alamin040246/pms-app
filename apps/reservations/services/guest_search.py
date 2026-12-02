from __future__ import annotations

import re

from django.db.models import Count, Max

from apps.guests.models import Guest

_MIN_QUERY = 2


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def phone_key(raw: str) -> str:
    d = _digits(raw)
    return re.sub(r"^(00)?88(?=01)", "", d)


def is_phone_query(raw: str) -> bool:
    return bool(re.match(r"^[+\d\s()-]+$", raw)) and bool(_digits(raw))


def search_guests(
    property, query: str, *, limit: int = 5
) -> tuple[list[Guest], int]:
    raw = (query or "").strip()
    if len(raw) < _MIN_QUERY:
        return [], 0
    q = raw.lower()
    key = phone_key(raw)
    is_phone = is_phone_query(raw)

    if is_phone and len(key) < 4:
        return [], 0

    qs = Guest.objects.filter(property=property, merged_into__isnull=True)
    if is_phone:
        digit_q = _digits(raw)
        qs = qs.filter(phone__icontains=digit_q[-min(len(digit_q), 11) :])
    else:
        qs = qs.filter(name__icontains=raw)

    guests = list(
        qs.annotate(
            stay_count=Count("reservations", distinct=True),
            last_stay=Max("reservations__check_in"),
        )[:50]
    )
    if is_phone and key:
        guests.sort(
            key=lambda g: (
                0 if phone_key(g.phone) == key else 1,
                -g.stay_count,
                g.name.lower(),
            )
        )
    else:
        guests.sort(key=lambda g: (-g.stay_count, g.name.lower()))
    total = len(guests)
    return guests[:limit], total