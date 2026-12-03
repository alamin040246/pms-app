from django import template

from apps.inventory.models import HousekeepingStatus

register = template.Library()

HK_LABELS = dict(HousekeepingStatus.choices)


@register.filter
def money_bdt(value):
    if value is None:
        return "—"
    return f"৳ {value:,.0f}"


@register.filter
def money_bdt_abs(value):
    if value is None:
        return "—"
    try:
        return f"৳ {abs(value):,.0f}"
    except TypeError:
        return "—"


@register.filter
def hk_label(status):
    return HK_LABELS.get(status, status or "")