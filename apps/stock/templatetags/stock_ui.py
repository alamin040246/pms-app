from decimal import Decimal

from django import template
from django.utils.safestring import mark_safe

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


def _fully_received(lines):
    line_list = list(lines)
    if not line_list:
        return False
    for line in line_list:
        if line.qty_received < line.qty_ordered:
            return False
    return True


def _partial_receipt(lines):
    for line in lines:
        if line.qty_received > 0 and line.qty_received < line.qty_ordered:
            return True
    return False


@register.filter
def is_fully_received(lines):
    """True when every line has qty_received >= qty_ordered."""
    return _fully_received(lines)


@register.filter
def purchase_receive_primary(purchase, today):
    if purchase.is_voided or _fully_received(purchase.lines.all()):
        return False
    expected = purchase.expected_date
    return expected is not None and expected <= today


@register.filter
def purchase_pay_method_label(purchase):
    method = (purchase.pay_method or "cash").strip().lower()
    if method == "bkash":
        txn = (purchase.pay_transaction_id or "").strip()
        if txn:
            return f"bKash · TrxID …{txn[-4:]}" if len(txn) > 4 else f"bKash · TrxID …{txn}"
        return "bKash"
    if method == "bank":
        return "Bank"
    if method == "card":
        return "Card"
    return "Cash"


def _po_status_cell(pill_mod, title, sub=""):
    sub_html = f'<span class="po-cell-sub">{sub}</span>' if sub else ""
    return mark_safe(
        f'<div class="po-cell"><span class="po-pill {pill_mod}">{title}</span>{sub_html}</div>'
    )


@register.simple_tag
def purchase_delivery_html(purchase, today):
    if purchase.is_voided:
        return _po_status_cell("po-pill--muted", "Cancelled")

    lines = purchase.lines.all()
    if _fully_received(lines):
        dt = (
            purchase.received_at.date()
            if purchase.received_at
            else purchase.order_date
        )
        sub = f"{dt.day} {dt.strftime('%b')}"
        return _po_status_cell("po-pill--ok", "Received", sub)

    partial = _partial_receipt(lines)
    expected = purchase.expected_date

    if expected:
        late_days = (today - expected).days
        if late_days > 0:
            late = "1 day late" if late_days == 1 else f"{late_days} days late"
            title = "Part received" if partial else "Late"
            return _po_status_cell("po-pill--warn", title, late)
        if late_days == 0:
            sub = "Expected today" if not partial else "Finish receiving"
            title = "Due today" if not partial else "Part received"
            return _po_status_cell("po-pill--warn", title, sub)
        due = f"{expected.strftime('%a')} {expected.day} {expected.strftime('%b')}"
        title = "Part received" if partial else "On its way"
        return _po_status_cell("po-pill--wait", title, f"Due {due}")

    if partial:
        return _po_status_cell("po-pill--warn", "Part received", "Finish receiving")
    return _po_status_cell("po-pill--wait", "Awaiting delivery")


@register.simple_tag
def purchase_payment_html(purchase, today):
    if purchase.is_voided:
        return _po_status_cell("po-pill--muted", "Cancelled")
    if purchase.is_paid:
        label = purchase_pay_method_label(purchase)
        return _po_status_cell("po-pill--ok", "Paid", label)
    return _po_status_cell("po-pill--warn", "Unpaid", "Mark paid when settled")


def _purchase_total(purchase):
    total = Decimal("0")
    for line in purchase.lines.all():
        total += Decimal(str(line.qty_ordered)) * Decimal(str(line.unit_cost))
    return total


@register.inclusion_tag("stock/_purchases_meta.html", takes_context=False)
def purchase_list_meta(purchases):
    grand = Decimal("0")
    owed = Decimal("0")
    open_recv = 0
    for purchase in purchases:
        pt = _purchase_total(purchase)
        grand += pt
        if purchase.is_voided:
            continue
        if not purchase.is_paid:
            owed += pt
        if not _fully_received(purchase.lines.all()):
            open_recv += 1
    return {
        "count": len(purchases),
        "grand_total": grand,
        "owed_total": owed,
        "open_recv": open_recv,
    }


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