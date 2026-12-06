from datetime import date, datetime

from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_report
from apps.accounts.views.nav import shell_context
from apps.analytics.services.periods import resolve_period
from apps.analytics.views import format_long_date
from apps.finance.services import pnl as pnl_svc
from apps.inventory.services.property_context import get_active_property


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _period_url(
    period: str,
    custom_from: date | None = None,
    custom_to: date | None = None,
    *,
    today: date | None = None,
    open_keys: str = "",
):
    today = today or timezone.localdate()
    params = f"period={period}"
    if period == "custom" and custom_from and custom_to:
        params += f"&from={custom_from.isoformat()}&to={custom_to.isoformat()}"
    elif period == "custom":
        params += f"&from={today.isoformat()}&to={today.isoformat()}"
    if open_keys:
        params += f"&open={open_keys}"
    return f"{reverse('finance:pnl')}?{params}"


def _toggle_open(open_param: str, key: str) -> str:
    keys = [k for k in (open_param or "").split(",") if k]
    if key in keys:
        keys = [k for k in keys if k != key]
    else:
        keys.append(key)
    return ",".join(keys)


@property_permission(can_report)
def pnl_index(request):
    prop = get_active_property(request)
    today = timezone.localdate()
    period_key = request.GET.get("period", "month")
    custom_from = _parse_date(request.GET.get("from"))
    custom_to = _parse_date(request.GET.get("to"))
    open_param = (request.GET.get("open") or "").strip()

    period = resolve_period(
        period_key,
        custom_from=custom_from,
        custom_to=custom_to,
        today=today,
    )

    current = pnl_svc.compute_pnl(prop, period.start, period.end)
    previous = pnl_svc.compute_pnl(prop, period.prev_start, period.prev_end)
    rows = pnl_svc.build_rows(current, previous, vat_rate=prop.settings.vat_rate)
    why = pnl_svc.pnl_why(current, previous, rows, period.vs_label)
    notes = pnl_svc.pnl_notes(prop, period.start, period.end, as_of=min(period.end, today))

    open_set = {k for k in open_param.split(",") if k}
    for row in rows:
        row.detail_items = []  # type: ignore[attr-defined]
        if row.key in open_set and row.can_open and row.src:
            row.detail_items = pnl_svc.pnl_detail(  # type: ignore[attr-defined]
                prop, row.key, row.src, period.start, period.end
            )

    period_tabs = [
        {"key": "week", "label": "This week", "url": _period_url("week", today=today)},
        {"key": "month", "label": "This month", "url": _period_url("month", today=today)},
        {"key": "last", "label": "Last month", "url": _period_url("last", today=today)},
        {
            "key": "custom",
            "label": "Custom",
            "url": _period_url(
                "custom",
                period.start if period.period_key == "custom" else None,
                period.end if period.period_key == "custom" else None,
                today=today,
            ),
        },
    ]

    vs_col = period.vs_label.replace("the ", "").replace("same days in ", "Same days in ")
    if vs_col:
        vs_col = vs_col[0].upper() + vs_col[1:]

    range_label = (
        f"{format_long_date(period.start)} – {format_long_date(period.end)}"
        f" · compared with {period.vs_label}. Income when charged, costs when billed or used."
    )

    for row in rows:
        row.toggle_url = ""  # type: ignore[attr-defined]
        if row.can_open:
            new_open = _toggle_open(open_param, row.key)
            row.toggle_url = _period_url(  # type: ignore[attr-defined]
                period.period_key,
                period.start if period.period_key == "custom" else None,
                period.end if period.period_key == "custom" else None,
                today=today,
                open_keys=new_open,
            )

    context = shell_context(
        request,
        property=prop,
        active_id="pnl",
        page_title="Profit & Loss",
        page_subtitle="Income when charged, costs when billed or used",
    )
    context.update(
        {
            "period": period,
            "period_tabs": period_tabs,
            "range_label": range_label,
            "current": current,
            "previous": previous,
            "rows": rows,
            "why": why,
            "notes": notes,
            "vs_col": vs_col,
            "vs_label": period.vs_label,
            "open_set": open_set,
            "custom_from": (custom_from or period.start).isoformat(),
            "custom_to": (custom_to or period.end).isoformat(),
            "today": today,
            "vat_rate": prop.settings.vat_rate,
        }
    )
    return render(request, "finance/pnl/index.html", context)