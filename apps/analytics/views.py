from datetime import date, datetime, timedelta

from django.shortcuts import render
from django.utils import timezone

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_report
from apps.accounts.views.nav import shell_context
from apps.analytics.chart import combo_chart_svg
from apps.analytics.services.periods import resolve_period
from apps.analytics.services.stats import PropertyAnalytics
from apps.inventory.services.property_context import get_active_property


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def format_long_date(d: date) -> str:
    try:
        return d.strftime("%#d %b %Y")
    except ValueError:
        return d.strftime("%d %b %Y").lstrip("0")


def _period_url(
    period: str,
    custom_from: date | None = None,
    custom_to: date | None = None,
    *,
    today: date | None = None,
):
    from django.urls import reverse

    today = today or timezone.localdate()
    params = f"period={period}"
    if period == "custom" and custom_from and custom_to:
        params += f"&from={custom_from.isoformat()}&to={custom_to.isoformat()}"
    elif period == "custom":
        params += f"&from={today.isoformat()}&to={today.isoformat()}"
    return f"{reverse('analytics:index')}?{params}"


@property_permission(can_report)
def analytics_index(request):
    prop = get_active_property(request)
    today = timezone.localdate()
    period_key = request.GET.get("period", "month")
    custom_from = _parse_date(request.GET.get("from"))
    custom_to = _parse_date(request.GET.get("to"))

    period = resolve_period(
        period_key,
        custom_from=custom_from,
        custom_to=custom_to,
        today=today,
    )

    pickup_end = today + timedelta(days=13)
    window_start = min(period.start, period.prev_start)
    window_end = max(period.end, pickup_end)

    analytics = PropertyAnalytics(
        prop, window_start=window_start, window_end=window_end
    )

    current = analytics.range_stat(period.start, period.end)
    previous = analytics.range_stat(period.prev_start, period.prev_end)
    series = analytics.daily_series(period.start, period.end)
    chart_html = combo_chart_svg(series, today=today)
    room_type_rows = analytics.room_type_rows(period.start, period.end)
    hall_days, hall_rev = analytics.hall_metrics(period.start, period.end)
    pickup = analytics.pickup_series(from_date=today, days=14)

    range_days = (period.end - period.start).days + 1
    hall_occ_of_days = hall_days / range_days if range_days and hall_days else 0.0
    hall_adr = hall_rev / hall_days if hall_days else None

    subtitle = f"{format_long_date(period.start)} – {format_long_date(period.end)}"
    if period.end >= today:
        subtitle += " · includes tonight and confirmed future nights"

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

    default_custom_from = (custom_from or period.start).isoformat()
    default_custom_to = (custom_to or period.end).isoformat()

    context = shell_context(
        request,
        property=prop,
        active_id="analytics",
        page_title="Analytics",
        page_subtitle="Occupancy, ADR, RevPAR, and pickup",
    )
    context.update(
        {
            "period": period,
            "period_tabs": period_tabs,
            "range_subtitle": subtitle,
            "current": current,
            "previous": previous,
            "vs_label": period.vs_label,
            "chart_html": chart_html,
            "room_type_rows": room_type_rows,
            "hall_days": hall_days,
            "hall_rev": hall_rev,
            "hall_occ_of_days": hall_occ_of_days,
            "hall_adr": hall_adr,
            "pickup": pickup,
            "today": today,
            "custom_from": default_custom_from,
            "custom_to": default_custom_to,
            "revenue_total": current.rev,
        }
    )
    return render(request, "analytics/index.html", context)