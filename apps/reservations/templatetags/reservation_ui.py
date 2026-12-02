from django import template

register = template.Library()

DOW = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MON = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


@register.filter
def guest_surname(name: str) -> str:
    parts = (name or "").strip().split()
    return parts[-1] if parts else name


@register.filter
def grid_dow(d) -> str:
    return DOW[d.weekday()]


RES_STATUS_CHIP = {
    "confirmed": "out",
    "checked_in": "ok",
    "checked_out": "ink",
    "cancelled": "block",
    "no_show": "block",
}


@register.filter
def res_status_chip(status: str) -> str:
    return RES_STATUS_CHIP.get(status, "out")


@register.filter
def grid_day_label(d, index) -> str:
    """First column or 1st of month shows month."""
    try:
        index = int(index)
    except (TypeError, ValueError):
        index = 0
    if index == 0 or d.day == 1:
        return f"{grid_dow(d)} · {MON[d.month]}"
    return grid_dow(d)