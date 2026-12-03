from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone


@dataclass(frozen=True)
class PeriodRange:
    start: date
    end: date
    prev_start: date
    prev_end: date
    vs_label: str
    period_key: str


PERIOD_CHOICES = ("week", "month", "last", "custom")


def _first_of_month(d: date) -> date:
    return d.replace(day=1)


def _last_of_month(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _shift_months(d: date, delta: int) -> date:
    month = d.month + delta
    year = d.year
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def resolve_period(
    period_key: str,
    *,
    custom_from: date | None = None,
    custom_to: date | None = None,
    today: date | None = None,
) -> PeriodRange:
    today = today or timezone.localdate()
    key = period_key if period_key in PERIOD_CHOICES else "month"

    if key == "week":
        start = today - timedelta(days=today.weekday())
        end = today
        prev_start = start - timedelta(days=7)
        prev_end = end - timedelta(days=7)
        vs_label = "same days last week"
    elif key == "month":
        start = _first_of_month(today)
        end = today
        prev_month = _shift_months(start, -1)
        prev_start = prev_month
        span = (end - start).days + 1
        prev_end = min(prev_start + timedelta(days=span - 1), _last_of_month(prev_month))
        vs_label = f"same days in {prev_month.strftime('%B')}"
    elif key == "last":
        last_month_anchor = _shift_months(_first_of_month(today), -1)
        start = _first_of_month(last_month_anchor)
        end = _last_of_month(last_month_anchor)
        prior = _shift_months(start, -1)
        prev_start = _first_of_month(prior)
        prev_end = _last_of_month(prior)
        vs_label = prior.strftime("%B")
    else:
        start = custom_from or today
        end = custom_to if custom_to and custom_to >= start else start
        span = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)
        day_word = "day" if span == 1 else "days"
        vs_label = f"the previous {span} {day_word}"

    return PeriodRange(
        start=start,
        end=end,
        prev_start=prev_start,
        prev_end=prev_end,
        vs_label=vs_label,
        period_key=key,
    )