from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal


def money(value) -> str:
    if value is None:
        return "—"
    try:
        return f"৳ {value:,.0f}"
    except (TypeError, ValueError):
        return "—"


def pct(value, decimals: int = 0) -> str:
    if value is None:
        return "—"
    try:
        n = float(value)
    except (TypeError, ValueError):
        return "—"
    if decimals:
        return f"{n * 100:.{decimals}f}%"
    return f"{round(n * 100)}%"


def short_date(d: date) -> str:
    try:
        return d.strftime("%#d %b")
    except ValueError:
        return d.strftime("%d %b").lstrip("0")


def long_date(d: date) -> str:
    try:
        return d.strftime("%#d %b %Y")
    except ValueError:
        return d.strftime("%d %b %Y").lstrip("0")


def stamp(dt: datetime) -> str:
    return dt.strftime("%#d %b %Y %H:%M").replace("  ", " ")


def plural(n: int, singular: str, plural_form: str | None = None) -> str:
    if n == 1:
        return f"1 {singular}"
    return f"{n} {plural_form or singular + 's'}"


def is_total_row(row: list) -> bool:
    if not row:
        return False
    return str(row[0]).startswith("Total")


NUM_RX = r"^[−+-]?(৳\s?)?[\d,.]+(%| pts)?$|^—$"


def numeric_columns(columns: list[str], rows: list[list]) -> list[bool]:
    import re

    rx = re.compile(NUM_RX)

    def cell_numeric(val) -> bool:
        if val is None or val == "" or val == "—":
            return True
        return bool(rx.match(str(val).replace("\u00a0", " ")))

    out = [False]
    for i in range(1, len(columns)):
        has_data = any(
            not is_total_row(r)
            and len(r) > i
            and r[i] not in ("", "—")
            for r in rows
        )
        if not has_data:
            out.append(False)
            continue
        all_num = all(
            is_total_row(r)
            or len(r) <= i
            or r[i] in ("", "—")
            or cell_numeric(r[i])
            for r in rows
        )
        out.append(all_num)
    return out