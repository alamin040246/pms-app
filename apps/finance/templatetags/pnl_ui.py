from decimal import Decimal

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


def _money_bdt(value):
    if value is None:
        return "—"
    return f"৳ {value:,.0f}"


@register.filter
def pnl_fmt(value, row_kind):
    """Format P&amp;L cell: margin row as pct, else money."""
    if row_kind == "margin":
        if value is None:
            return "—"
        try:
            return f"{float(value) * 100:.1f}%"
        except (TypeError, ValueError):
            return "—"
    return _money_bdt(value)


@register.simple_tag
def pnl_change_amt(cur, prev, direction):
    d_dir = int(direction)
    cur = Decimal(str(cur))
    prev = Decimal(str(prev))
    if d_dir == 0 and cur < 0 and prev < 0:
        d = abs(cur) - abs(prev)
    else:
        d = cur - prev
    if d == 0:
        return mark_safe('<span class="muted">—</span>')
    sign = "+" if d > 0 else "−"
    return mark_safe(f'<span class="chg-amt">{sign}{_money_bdt(abs(d))}</span>')


@register.simple_tag
def pnl_change_pct(cur, prev, direction, is_pct=False):
    if is_pct:
        cur_f = float(cur)
        prev_f = float(prev)
        d = (cur_f - prev_f) * 100
        if abs(d) < 0.05:
            return mark_safe('<span class="muted">—</span>')
        good = None
        d_dir = int(direction)
        if d_dir:
            good = (d > 0) == (d_dir > 0)
        arrow = "▲" if d > 0 else "▼"
        cls = ""
        if good is not None:
            cls = " chg-good" if good else " chg-bad"
        title = ""
        if good is not None:
            title = f' title="{"Better" if good else "Worse"}"'
        return mark_safe(
            f'<span class="chg{cls}"{title}>{arrow} {abs(d):.1f} pts</span>'
        )

    cur = Decimal(str(cur))
    prev = Decimal(str(prev))
    d_dir = int(direction)
    if d_dir == 0 and cur < 0 and prev < 0:
        d = abs(cur) - abs(prev)
    else:
        d = cur - prev
    if d == 0:
        return mark_safe('<span class="muted">—</span>')
    if prev == 0:
        return mark_safe('<span class="chg">New</span>')
    up = d > 0
    good = None
    if d_dir:
        good = up == (d_dir > 0)
    rel = abs(d / prev)
    pct_str = f"{float(rel * 100):.1f}".rstrip("0").rstrip(".")
    arrow = "▲" if up else "▼"
    cls = ""
    if good is not None:
        cls = " chg-good" if good else " chg-bad"
    title = ""
    if good is not None:
        title = f' title="{"Better" if good else "Worse"} than before"'
    return mark_safe(f'<span class="chg{cls}"{title}>{arrow} {pct_str}%</span>')


@register.simple_tag
def pnl_tile_cmp(cur, prev, direction):
    prev = Decimal(str(prev))
    if prev == 0:
        return ""
    cur = Decimal(str(cur))
    d_dir = int(direction)
    d = cur - prev
    if d == 0:
        return ""
    up = d > 0
    good = None
    if d_dir:
        good = up == (d_dir > 0)
    rel = abs(d / prev)
    pct_str = f"{float(rel * 100):.0f}"
    arrow = "▲" if up else "▼"
    cls = ""
    if good is not None:
        cls = " chg-good" if good else " chg-bad"
    return mark_safe(f'<span class="chg{cls}">{arrow} {pct_str}%</span>')