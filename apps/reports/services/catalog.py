from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReportDef:
    id: str
    tier: int
    name: str
    desc: str = ""
    group: str = ""


DESK_REPORTS: tuple[ReportDef, ...] = (
    ReportDef(
        "arrivals",
        2,
        "Arrivals list",
        "Today's arrivals with balance",
    ),
    ReportDef(
        "departures",
        2,
        "Departures list",
        "Today's departures and what is owed",
    ),
    ReportDef(
        "inhouse",
        2,
        "In-house list",
        "Who is in the building",
    ),
    ReportDef(
        "avail",
        2,
        "Availability sheet",
        "Free rooms by type, next 14 nights",
    ),
    ReportDef(
        "mntopen",
        2,
        "Open maintenance tickets",
        "What is broken right now",
    ),
)

MANAGEMENT_REPORTS: tuple[ReportDef, ...] = (
    ReportDef(
        "occdate",
        3,
        "Occupancy & revenue by date",
        group="Rooms and revenue",
    ),
    ReportDef(
        "rtperf",
        3,
        "Room type performance",
        group="Rooms and revenue",
    ),
    ReportDef(
        "adr",
        3,
        "ADR & RevPAR trend",
        group="Rooms and revenue",
    ),
    ReportDef(
        "source",
        3,
        "Booking source report",
        group="Rooms and revenue",
    ),
    ReportDef(
        "cxns",
        3,
        "Cancellation & no-show report",
        group="Rooms and revenue",
    ),
    ReportDef(
        "overrides",
        3,
        "Rate override & discount log",
        group="Rooms and revenue",
    ),
    ReportDef(
        "repeat",
        3,
        "Repeat guest report",
        group="Guests",
    ),
    ReportDef(
        "topguests",
        3,
        "Top guests by revenue",
        group="Guests",
    ),
    ReportDef(
        "payin",
        3,
        "Payments received",
        group="Money in and out",
    ),
    ReportDef(
        "payout",
        3,
        "Payments made",
        group="Money in and out",
    ),
    ReportDef(
        "expcat",
        3,
        "Expenses by category",
        group="Money in and out",
    ),
    ReportDef(
        "stockmv",
        3,
        "Stock movement report",
        group="Stock and repairs",
    ),
    ReportDef(
        "posup",
        3,
        "Purchases by supplier",
        group="Stock and repairs",
    ),
    ReportDef(
        "poitem",
        3,
        "Purchases by item",
        group="Stock and repairs",
    ),
    ReportDef(
        "mntroom",
        3,
        "Maintenance cost by room",
        group="Stock and repairs",
    ),
    ReportDef(
        "mntitem",
        3,
        "Repairs by item",
        group="Stock and repairs",
    ),
)

ALL_REPORTS: dict[str, ReportDef] = {
    r.id: r for r in (*DESK_REPORTS, *MANAGEMENT_REPORTS)
}

MANAGEMENT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Rooms and revenue",
        ("occdate", "rtperf", "adr", "source", "cxns", "overrides"),
    ),
    ("Guests", ("repeat", "topguests")),
    ("Money in and out", ("payin", "payout", "expcat")),
    (
        "Stock and repairs",
        ("stockmv", "posup", "poitem", "mntroom", "mntitem"),
    ),
)


def get_report(report_id: str) -> ReportDef | None:
    return ALL_REPORTS.get(report_id)