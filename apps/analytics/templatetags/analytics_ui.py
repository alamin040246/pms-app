from decimal import Decimal

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

KPI_TIPS = {
    "aOcc": "Rooms sold ÷ rooms available, added up over every night in the period. "
    "Out-of-order rooms and the event hall are left out.",
    "aAdr": "Average Daily Rate: room revenue ÷ rooms sold for the period. "
    "Shows the price you achieved, not how full you were.",
    "aRevpar": "Revenue per available room: room revenue ÷ rooms available. "
    "Equal to ADR × occupancy, so it rises with both price and how full you are.",
    "aRev": "Total of nightly rates for every room sold in the period. "
    "Event hall income is not included.",
}


@register.simple_tag
def analytics_info(key, right=False):
    tip = KPI_TIPS.get(key, "")
    align = " r" if right else ""
    return mark_safe(
        f'<span class="info{align}" role="button" tabindex="0" '
        f'data-act="info" aria-label="What does this mean?">'
        f'i<span class="tip" role="tooltip">{tip}</span></span>'
    )


@register.filter
def pct(value, decimals=0):
    if value is None:
        return "—"
    try:
        n = float(value)
    except (TypeError, ValueError):
        return "—"
    if decimals:
        return f"{n * 100:.{decimals}f}%"
    return f"{n * 100:.0f}%"


@register.filter
def occ_bar_width(value):
    try:
        return int(float(value or 0) * 100)
    except (TypeError, ValueError):
        return 0


@register.filter
def revenue_share_pct(part, total):
    try:
        t = float(total)
        if t == 0:
            return 0
        return float(part) / t * 100
    except (TypeError, ValueError):
        return 0


@register.filter
def num_int(value):
    if value is None:
        return "0"
    return f"{int(value):,}"


def _to_float(value) -> float:
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


@register.simple_tag
def analytics_var(current, previous, vs_label):
    prev = _to_float(previous)
    cur = _to_float(current)
    if prev == 0:
        return mark_safe('<span class="var">no prior data</span>')
    delta = (cur - prev) / prev
    arrow = "▲" if delta >= 0 else "▼"
    strong = " strong" if abs(delta) >= 0.1 else ""
    text = f"{arrow} {abs(delta) * 100:.1f}% vs {vs_label}"
    return mark_safe(f'<span class="var{strong}">{text}</span>')