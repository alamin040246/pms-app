"""Default floor rows for a new property."""

from __future__ import annotations

from apps.inventory.models import Floor


def _ordinal_label(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix} floor"


def default_floor_rows(*, max_level: int = 4) -> list[tuple[str, str, int, int]]:
    """(code, name, level, sort_order) — Ground plus numeric floors 1…max_level."""
    rows: list[tuple[str, str, int, int]] = [
        ("G", "Ground / lobby", 0, 0),
    ]
    for n in range(1, max_level + 1):
        rows.append((str(n), _ordinal_label(n), n, n * 10))
    return rows


def ensure_default_floors(property, *, max_level: int = 4) -> list[Floor]:
    """Create missing default floors; existing rows are left unchanged."""
    created: list[Floor] = []
    for code, name, level, sort_order in default_floor_rows(max_level=max_level):
        floor, was_created = Floor.objects.get_or_create(
            property=property,
            code=code,
            defaults={"name": name, "level": level, "sort_order": sort_order},
        )
        if was_created:
            created.append(floor)
    return created