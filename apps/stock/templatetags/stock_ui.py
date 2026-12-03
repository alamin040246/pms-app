from decimal import Decimal
from django import template

register = template.Library()


@register.filter
def dict_get(mapping, key):
    if mapping is None:
        return None
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def multiply(value, arg):
    """Multiply two values."""
    try:
        return Decimal(str(value)) * Decimal(str(arg))
    except (ValueError, TypeError):
        return 0


@register.filter
def sum_line_total(lines):
    """Calculate total for purchase lines (qty_ordered * unit_cost)."""
    total = Decimal('0')
    for line in lines:
        total += Decimal(str(line.qty_ordered)) * Decimal(str(line.unit_cost))
    return total


@register.filter
def sum_attr(queryset, attr):
    """Sum an attribute across a queryset."""
    total = Decimal('0')
    for obj in queryset:
        val = getattr(obj, attr, None)
        if val is not None:
            total += Decimal(str(val))
    return total


@register.filter
def has_partial_receipt(lines):
    """Check if any line has been partially received."""
    for line in lines:
        if line.qty_received > 0 and line.qty_received < line.qty_ordered:
            return True
    return False


@register.filter
def sum_owed(purchases):
    """Calculate total owed for unpaid purchases."""
    total = Decimal('0')
    for purchase in purchases:
        for line in purchase.lines.all():
            total += (Decimal(str(line.qty_ordered)) - Decimal(str(line.qty_received))) * Decimal(str(line.unit_cost))
    return total


@register.filter
def qty_still_due(ordered, received):
    try:
        return Decimal(str(ordered)) - Decimal(str(received))
    except (ValueError, TypeError):
        return Decimal("0")


@register.filter
def rule_per_label(per):
    if per == "guest":
        return "per guest"
    return "per room"


@register.filter
def rule_when_label(when):
    if when == "night":
        return "each night"
    return "once per stay"


@register.simple_tag
def calculate_kit_take(amenities, guests, nights):
    """Calculate what a check-in takes based on amenity rules."""
    try:
        guests = int(guests)
        nights = int(nights)
    except (ValueError, TypeError):
        return []
    result = []
    for item in amenities:
        rule = item.usage_rule
        if rule and rule.get('qty', 0) > 0:
            per = rule.get('per', 'room')
            when = rule.get('when', 'stay')
            qty = rule['qty']
            if per == 'guest':
                qty *= max(1, guests)
            if when == 'night':
                qty *= nights
            result.append((item.name, qty))
    return result