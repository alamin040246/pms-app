# Analytics (M5)

Route: `/analytics/` · `apps.analytics`

This module implements the Bedlu **Analytics** page: period picker, KPI tiles, occupancy/ADR chart, room-type performance table, and 14-day pickup.

## How metrics are calculated

### 1. Date range

[`services/periods.py`](services/periods.py) resolves the toolbar (`week` | `month` | `last` | `custom`) into:

- **Current range** — `start` → `end`
- **Comparison range** — `prev_start` → `prev_end` (for ▲/▼ on KPI tiles)

Examples:

| Selection   | Current range              | Comparison                          |
|------------|----------------------------|-------------------------------------|
| This week  | Monday → today             | Same weekdays, prior week           |
| This month | 1st of month → today       | Same day-count in previous month  |
| Last month | Full previous calendar month | Full month before that          |
| Custom     | `from` / `to` query params   | Preceding window of equal length    |

The view ([`views.py`](views.py)) computes stats for both ranges.

### 2. Sold room-nights and revenue

[`PropertyAnalytics`](services/stats.py) loads reservations for the active property that:

- Have status **confirmed**, **checked in**, or **checked out** (not cancelled / no-show)
- Overlap the stats window (`check_in` … `check_out`)

For each booking, a **room night** is each calendar day from `check_in` up to but **not including** `check_out`.

For each such night in range:

- **Rooms sold** += 1
- **Revenue** += the booking’s `Reservation.nightly_rate`

**Event hall** bookings (`RoomType.is_hall`) are excluded from main KPIs, chart, and room-type table. They are reported separately via `hall_metrics()` in the Event Hall footer row.

### 3. Sellable inventory

Per night, **sellable** = count of rooms that are:

- On this property
- Not an event hall (`is_hall = False`)
- Not out of order that day ([`OutOfOrderPeriod`](../../inventory/models.py), same idea as `active_ooo_for_room` in inventory services)

One room available for 7 nights contributes **7** sellable room-nights over a 7-day range.

### 4. KPI formulas (period totals)

[`range_stat`](services/stats.py) sums sold, revenue, and sellable across every day in the range, then:

| Metric                 | Formula              |
|------------------------|----------------------|
| Occupancy              | `sold ÷ sellable`    |
| ADR                    | `rev ÷ sold`         |
| RevPAR                 | `rev ÷ sellable`     |
| Total room revenue     | `rev` (sum of rates) |

Daily [`NightStat`](services/stats.py) uses the same ratios for the chart and pickup strip.

**Variance** on tiles: `(current − previous) ÷ previous`, rendered in [`templatetags/analytics_ui.py`](templatetags/analytics_ui.py). If the previous value is 0, the UI shows “no prior data”.

### 5. Page sections

- **Chart** — one night stat per day in the selected range (occupancy bars, ADR line); SVG from [`chart.py`](chart.py).
- **Room type table** — `range_stat` filtered by `room_type_id`; rows sorted by revenue; share % = type `rev ÷` total room `rev`.
- **Pickup (14 days)** — daily stats from **today** forward (includes confirmed future nights in sold counts).

### 6. Limitations (v1)

- Revenue uses **`nightly_rate` per night**, not folio lines, discounts, or posted charges.
- **Room moves** / `ReservationSegment` are not applied; the booking’s type and rate apply to every night between `check_in` and `check_out`.
- Cancelled and no-show stays are excluded.

Changing any of the above is a product decision on top of this service layer.

## Key files

| File | Role |
|------|------|
| `services/periods.py` | Period + comparison window |
| `services/stats.py` | Occupancy, ADR, RevPAR, aggregation |
| `chart.py` | Combo chart SVG |
| `views.py` | Request handling, template context |
| `templatetags/analytics_ui.py` | KPI tooltips, `pct`, variance tags |
| `templates/analytics/index.html` | Page markup |
| `static/analytics/css/analytics.css` | Analytics-specific layout |
| `tests.py` | Period + `range_stat` smoke tests |

Run tests: `py manage.py test apps.analytics`