from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.utils import timezone
from django.utils.html import escape

from apps.analytics.services.stats import NightStat


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def _fmt_money(value: Decimal) -> str:
    return f"৳ {float(value):,.0f}"


def _short_date(d: date) -> str:
    return d.strftime("%d %b")


def combo_chart_svg(series: list[NightStat], *, today: date | None = None) -> str:
    today = today or timezone.localdate()
    if not series:
        return (
            '<div class="empty-state">'
            '<p class="strong">No nights in this range</p>'
            '<p class="small muted">Pick another period.</p>'
            "</div>"
        )

    wd, h = 760, 250
    left, right_pad, top, bottom = 40, 92, 14, 30
    iw = wd - left - right_pad
    ih = h - top - bottom
    bw = iw / len(series)

    adrs = [float(x.adr) for x in series if x.sold]
    if adrs:
        lo = min(adrs)
        hi = max(adrs)
        lo = int(lo // 500) * 500 - 500
        hi = int((hi + 499) // 500) * 500 + 500
    else:
        lo, hi = 0.0, 1.0

    def y_occ(v: float) -> float:
        return top + ih - v * ih

    def y_adr(v: float) -> float:
        if hi == lo:
            return top + ih / 2
        return top + ih - (v - lo) / (hi - lo) * ih

    every = max(1, (len(series) + 9) // 10)
    parts: list[str] = []

    for pct in (0, 0.25, 0.5, 0.75, 1):
        y = y_occ(pct)
        parts.append(
            f'<line x1="{left}" x2="{left + iw}" y1="{y:.2f}" y2="{y:.2f}" class="gl"/>'
            f'<text x="{left - 6}" y="{y + 4:.2f}" class="ax" text-anchor="end">'
            f"{int(pct * 100)}%</text>"
        )

    has_future = False
    for i, x in enumerate(series):
        fut = x.day > today
        if fut:
            has_future = True
        bar_h = x.occ * ih
        y_top = y_occ(x.occ)
        bar_class = "bar-f" if fut else "bar-o"
        if x.day == today:
            bar_class += " bar-t"
        title = escape(
            f"{_short_date(x.day)} · {_fmt_pct(x.occ)} occupancy · ADR {_fmt_money(x.adr)}"
        )
        x0 = left + i * bw + bw * 0.14
        bar_w = max(1, bw * 0.72)
        parts.append(
            f'<rect x="{x0:.2f}" y="{y_top:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" '
            f'rx="2" class="{bar_class}"><title>{title}</title></rect>'
        )
        if i % every == 0:
            cx = left + i * bw + bw / 2
            parts.append(
                f'<text x="{cx:.2f}" y="{h - 10}" class="ax" text-anchor="middle">'
                f"{escape(_short_date(x.day))}</text>"
            )

    pts = []
    for i, x in enumerate(series):
        if x.sold:
            cx = left + i * bw + bw / 2
            pts.append(f"{cx:.2f},{y_adr(float(x.adr)):.2f}")
    if pts:
        parts.append(f'<polyline points="{" ".join(pts)}" class="adr-line" fill="none"/>')

    last = series[-1]
    lx = left + (len(series) - 1) * bw + bw / 2
    if last.sold:
        parts.append(
            f'<circle cx="{lx:.2f}" cy="{y_adr(float(last.adr)):.2f}" r="3.5" class="adr-dot"/>'
        )

    avg_occ = sum(x.occ for x in series) / len(series)
    ly_a = y_adr(float(last.adr)) if last.sold else top + 10
    ly_o = y_occ(avg_occ)
    if abs(ly_a - ly_o) < 30:
        if ly_a < ly_o:
            ly_a, ly_o = ly_a - 6, ly_o + 14
        else:
            ly_a, ly_o = ly_a + 14, ly_o - 6

    parts.append(
        f'<text x="{left + iw + 10:.2f}" y="{ly_a + 4:.2f}" class="lab-adr">'
        f"ADR {_fmt_money(last.adr)}</text>"
        f'<text x="{left + iw + 10:.2f}" y="{ly_o + 4:.2f}" class="lab-occ">Occupancy</text>'
        f'<text x="{left + iw + 10:.2f}" y="{ly_o + 18:.2f}" class="ax">'
        f"avg {_fmt_pct(avg_occ)}</text>"
    )

    svg = (
        f'<div class="chart-wrap"><svg viewBox="0 0 {wd} {h}" class="chart" role="img" '
        f'aria-label="Occupancy bars and ADR line by night">{"".join(parts)}</svg></div>'
    )
    if has_future:
        svg += '<p class="small muted">Lighter bars are future nights, booked so far.</p>'
    return svg