from __future__ import annotations

import csv
import io
from datetime import date, datetime

from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_report, can_view_admin
from apps.accounts.views.nav import shell_context
from apps.analytics.services.periods import resolve_period
from apps.analytics.views import format_long_date
from apps.inventory.services.property_context import get_active_property

from apps.reports.access import can_management_reports
from apps.reports.services.catalog import (
    DESK_REPORTS,
    MANAGEMENT_GROUPS,
    MANAGEMENT_REPORTS,
    get_report,
)
from apps.reports.services.flash import build_flash_preview
from apps.reports.services import format as fmt
from apps.reports.services.runners import run_report


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _period_url(
    report_id: str,
    period: str,
    custom_from: date | None = None,
    custom_to: date | None = None,
    *,
    today: date | None = None,
    q: str = "",
):
    today = today or timezone.localdate()
    base = reverse("reports:detail", kwargs={"report_id": report_id})
    params = f"period={period}"
    if period == "custom" and custom_from and custom_to:
        params += f"&from={custom_from.isoformat()}&to={custom_to.isoformat()}"
    elif period == "custom":
        params += f"&from={today.isoformat()}&to={today.isoformat()}"
    if q:
        params += f"&q={q}"
    return f"{base}?{params}"


def _detail_csv_url(request) -> str:
    q = request.GET.copy()
    q["format"] = "csv"
    return f"{request.path}?{q.urlencode()}"


def _filter_index_reports(
    *,
    q: str,
    desk,
    groups,
    show_flash: bool,
):
    qq = (q or "").strip().lower()
    if not qq:
        return desk, groups, show_flash
    desk_out = [
        r
        for r in desk
        if qq in r.name.lower() or qq in (r.desc or "").lower() or "desk" in qq
    ]
    group_out = []
    for label, reports in groups:
        hit_group = qq in label.lower()
        rs = [
            r
            for r in reports
            if hit_group
            or qq in r.name.lower()
            or qq in (r.group or "").lower()
        ]
        if rs:
            group_out.append((label, rs))
    show_flash_out = show_flash and (
        not qq or "flash" in qq or "morning" in qq or "daily" in qq
    )
    return desk_out, group_out, show_flash_out


@property_permission(can_report)
def reports_index(request):
    prop = get_active_property(request)
    q = (request.GET.get("q") or "").strip()
    manager = can_management_reports(request, prop)
    groups = []
    if manager:
        for label, ids in MANAGEMENT_GROUPS:
            reports = [r for r in MANAGEMENT_REPORTS if r.id in ids]
            if reports:
                groups.append((label, reports))
    desk, groups, show_flash = _filter_index_reports(
        q=q,
        desk=list(DESK_REPORTS),
        groups=groups,
        show_flash=manager,
    )
    settings = prop.settings
    flash = build_flash_preview(prop) if manager and (not q or show_flash) else None
    context = shell_context(
        request,
        property=prop,
        active_id="reports",
        page_title="Reports",
        page_subtitle="Operational lists and management tables",
    )
    flash_recipients = [
        x.strip()
        for x in (settings.flash_recipients or "").split(",")
        if x.strip()
    ]
    context.update(
        {
            "search_q": q,
            "desk_reports": desk,
            "mgmt_groups": groups,
            "show_flash": show_flash and flash is not None,
            "flash": flash,
            "flash_settings": settings,
            "flash_recipients": flash_recipients,
            "can_admin_settings": can_view_admin(request, prop),
            "manager": manager,
            "index_empty": q and not desk and not groups and not show_flash,
        }
    )
    return render(request, "reports/index.html", context)


def _csv_response(columns, rows, filename: str) -> HttpResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([str(c) for c in row])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


@property_permission(can_report)
def report_detail(request, report_id: str):
    prop = get_active_property(request)
    defn = get_report(report_id)
    if not defn:
        raise Http404
    if defn.tier == 3 and not can_management_reports(request, prop):
        return HttpResponseForbidden()

    today = timezone.localdate()
    q = (request.GET.get("q") or "").strip().lower()
    period_key = request.GET.get("period", "month")
    custom_from = _parse_date(request.GET.get("from"))
    custom_to = _parse_date(request.GET.get("to"))

    if defn.tier == 3:
        period = resolve_period(
            period_key,
            custom_from=custom_from,
            custom_to=custom_to,
            today=today,
        )
        start, end = period.start, period.end
    else:
        period = None
        start = end = today

    output = run_report(
        prop,
        report_id,
        today=today,
        start=start,
        end=end,
    )
    if not output:
        raise Http404

    all_rows = output.rows
    if q:
        filtered = [
            r
            for r in all_rows
            if not fmt.is_total_row(r)
            and any(q in str(c).lower() for c in r)
        ]
    else:
        filtered = all_rows

    if request.GET.get("format") == "csv":
        return _csv_response(output.columns, filtered, f"{report_id}.csv")

    num_cols = fmt.numeric_columns(output.columns, all_rows)
    column_headers = [
        {"name": c, "is_num": num_cols[i] if i < len(num_cols) else False}
        for i, c in enumerate(output.columns)
    ]
    totals_hidden = q and any(fmt.is_total_row(r) for r in all_rows)

    period_tabs = []
    if defn.tier == 3 and period:
        period_tabs = [
            {
                "key": "week",
                "label": "This week",
                "url": _period_url(report_id, "week", today=today, q=q),
            },
            {
                "key": "month",
                "label": "This month",
                "url": _period_url(report_id, "month", today=today, q=q),
            },
            {
                "key": "last",
                "label": "Last month",
                "url": _period_url(report_id, "last", today=today, q=q),
            },
            {
                "key": "custom",
                "label": "Custom",
                "url": _period_url(
                    report_id,
                    "custom",
                    period.start if period.period_key == "custom" else None,
                    period.end if period.period_key == "custom" else None,
                    today=today,
                    q=q,
                ),
            },
        ]

    if defn.tier == 3 and period:
        meta_parts = [
            f"{format_long_date(period.start)} – {format_long_date(period.end)}"
        ]
    else:
        meta_parts = [f"{today.strftime('%A')} {format_long_date(today)}"]
    data_rows = [r for r in all_rows if not fmt.is_total_row(r)]
    if data_rows:
        if q:
            meta_parts.append(
                f"{len(filtered)} of {fmt.plural(len(data_rows), 'row')}"
            )
        else:
            meta_parts.append(fmt.plural(len(data_rows), "row"))
    if totals_hidden:
        meta_parts.append("totals hidden while searching")

    context = shell_context(
        request,
        property=prop,
        active_id="reports",
        page_title=defn.name,
        page_subtitle=" · ".join(meta_parts),
    )
    context.update(
        {
            "report": defn,
            "column_headers": column_headers,
            "rows": filtered,
            "search_q": request.GET.get("q") or "",
            "period": period,
            "period_tabs": period_tabs,
            "custom_from": (custom_from or (period.start if period else today)).isoformat(),
            "custom_to": (custom_to or (period.end if period else today)).isoformat(),
            "csv_url": _detail_csv_url(request),
            "totals_hidden": totals_hidden,
            "has_rows": bool(filtered),
            "no_match": q and not filtered and bool(data_rows),
            "empty_period": not data_rows and not q and defn.tier == 3,
            "empty_today": not data_rows and not q and defn.tier == 2,
        }
    )
    return render(request, "reports/detail.html", context)