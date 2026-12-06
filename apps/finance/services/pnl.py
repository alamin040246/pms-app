from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterator

from django.utils import timezone

from apps.finance.models import Expense, ExpenseCategory
from apps.reservations.models import FolioLine, FolioLineType, Reservation, ReservationStatus
from apps.reservations.services.folio import balance_due_for_reservation
from apps.stock.models import Purchase, PurchaseLine, StockMovement, StockMovementType

PNL_INCOME_LINES = (
    ("room", "Room revenue"),
    ("hall", "Hall hire"),
    ("service", "Services"),
    ("extra", "Extra toiletries"),
    ("shop", "Minibar & shop"),
    ("damage", "Damage & loss charges"),
    ("fee", "Cancellation & no-show fees"),
    ("adj", "Discounts & corrections"),
)

PNL_STOCK_LINES = (
    (StockMovementType.USAGE, "Guest amenities used"),
    (StockMovementType.SALE, "Minibar & shop sold (cost)"),
    (StockMovementType.WRITEOFF, "Linen written off"),
    (StockMovementType.ADJUSTMENT, "Stock count differences"),
)

PNL_STOCK_TYPES = {k for k, _ in PNL_STOCK_LINES}


@dataclass
class PnlSnapshot:
    inc: dict[str, Decimal] = field(default_factory=dict)
    gross: Decimal = Decimal("0")
    vat: Decimal = Decimal("0")
    net: Decimal = Decimal("0")
    stock: dict[str, Decimal] = field(default_factory=dict)
    stock_cost: Decimal = Decimal("0")
    exp: dict[str, Decimal] = field(default_factory=dict)
    exp_cost: Decimal = Decimal("0")
    cost: Decimal = Decimal("0")
    profit: Decimal = Decimal("0")
    margin: Decimal = Decimal("0")


@dataclass
class PnlRow:
    label: str = ""
    key: str = ""
    cur: Decimal = Decimal("0")
    prev: Decimal = Decimal("0")
    dir: int = 1
    sect: str | None = None
    sub: bool = False
    subtot: bool = False
    tot: bool = False
    big: bool = False
    pct: bool = False
    src: str | None = None

    @property
    def can_open(self) -> bool:
        return bool(self.src)


@dataclass
class PnlDetailItem:
    label: str
    meta: str
    value: Decimal
    url: str = ""
    warn: bool = False


@dataclass
class PnlNotes:
    owe: Decimal = Decimal("0")
    guests: Decimal = Decimal("0")
    stock_purchased: Decimal = Decimal("0")


def _vat_from_gross(gross: Decimal, vat_rate: Decimal) -> Decimal:
    if gross == 0 or vat_rate <= 0:
        return Decimal("0")
    divisor = Decimal("1") + vat_rate / Decimal("100")
    return gross - (gross / divisor)


def _line_accrual_date(line: FolioLine) -> date:
    if line.night_date:
        return line.night_date
    posted = line.posted_at
    if timezone.is_aware(posted):
        posted = timezone.localtime(posted)
    return posted.date()


def _income_bucket(line: FolioLine, *, is_hall: bool) -> str:
    if line.line_type == FolioLineType.ADJUSTMENT:
        return "adj"
    if line.is_fee:
        return "fee"
    if line.charge_catalog_id:
        group = line.charge_catalog.group if line.charge_catalog else "service"
        return group
    return "hall" if is_hall else "room"


def _iter_folio_lines(property, start: date, end: date) -> Iterator[tuple[Reservation, FolioLine, str]]:
    lines = (
        FolioLine.objects.filter(
            folio__reservation__property=property,
            undone=False,
        )
        .exclude(line_type=FolioLineType.PAYMENT)
        .select_related(
            "folio__reservation__room_type",
            "folio__reservation__guest",
            "charge_catalog",
        )
    )
    for line in lines:
        d = _line_accrual_date(line)
        if d < start or d > end:
            continue
        reservation = line.folio.reservation
        bucket = _income_bucket(line, is_hall=reservation.room_type.is_hall)
        yield reservation, line, bucket


def last_unit_costs_for_items(item_ids: set[int]) -> dict[int, Decimal]:
    if not item_ids:
        return {}
    costs: dict[int, Decimal] = {}
    lines = (
        PurchaseLine.objects.filter(stock_item_id__in=item_ids)
        .select_related("purchase")
        .order_by("stock_item_id", "-purchase__order_date", "-id")
    )
    for line in lines:
        if line.stock_item_id not in costs:
            costs[line.stock_item_id] = line.unit_cost
    return costs


def compute_pnl(property, start: date, end: date) -> PnlSnapshot:
    settings = property.settings
    vat_rate = settings.vat_rate

    inc = {k: Decimal("0") for k, _ in PNL_INCOME_LINES}
    for _res, line, bucket in _iter_folio_lines(property, start, end):
        if bucket not in inc:
            bucket = "service"
        inc[bucket] += line.amount

    gross = sum(inc.values(), Decimal("0"))
    vat = _vat_from_gross(gross, vat_rate)
    net = gross - vat

    exp = {c.value: Decimal("0") for c in ExpenseCategory}
    expenses = Expense.objects.filter(
        property=property,
        is_voided=False,
        date__gte=start,
        date__lte=end,
    )
    for expense in expenses:
        exp[expense.category] = exp.get(expense.category, Decimal("0")) + expense.amount

    stock = {k: Decimal("0") for k, _ in PNL_STOCK_LINES}
    movements = StockMovement.objects.filter(
        stock_item__property=property,
        movement_type__in=PNL_STOCK_TYPES,
        at__date__gte=start,
        at__date__lte=end,
    ).select_related("stock_item")
    item_ids = {m.stock_item_id for m in movements}
    unit_costs = last_unit_costs_for_items(item_ids)
    for movement in movements:
        unit = unit_costs.get(movement.stock_item_id, Decimal("0"))
        cost = (-movement.quantity) * unit
        key = movement.movement_type
        stock[key] = stock.get(key, Decimal("0")) + cost

    stock_cost = sum(stock.values(), Decimal("0"))
    exp_cost = sum(exp.values(), Decimal("0"))
    cost = stock_cost + exp_cost
    profit = net - cost
    margin = (profit / net) if net else Decimal("0")

    return PnlSnapshot(
        inc=inc,
        gross=gross,
        vat=vat,
        net=net,
        stock=stock,
        stock_cost=stock_cost,
        exp=exp,
        exp_cost=exp_cost,
        cost=cost,
        profit=profit,
        margin=margin,
    )


def _row(
    label: str,
    key: str,
    cur: Decimal,
    prev: Decimal,
    *,
    dir: int = 1,
    sub: bool = False,
    subtot: bool = False,
    tot: bool = False,
    big: bool = False,
    pct: bool = False,
    src: str | None = None,
) -> PnlRow:
    return PnlRow(
        label=label,
        key=key,
        cur=cur,
        prev=prev,
        dir=dir,
        sub=sub,
        subtot=subtot,
        tot=tot,
        big=big,
        pct=pct,
        src=src,
    )


def build_rows(current: PnlSnapshot, previous: PnlSnapshot, *, vat_rate: Decimal) -> list[PnlRow]:
    rows: list[PnlRow] = []
    c, p = current, previous

    rows.append(PnlRow(sect="Income"))

    inc_pairs = [
        (k, label, c.inc.get(k, Decimal("0")), p.inc.get(k, Decimal("0")))
        for k, label in PNL_INCOME_LINES
        if c.inc.get(k) or p.inc.get(k)
    ]
    inc_pairs.sort(key=lambda x: x[2], reverse=True)
    for key, label, cur, prev in inc_pairs:
        rows.append(_row(label, key, cur, prev, sub=True, src="inc"))

    rows.append(_row("Total charged (incl. VAT)", "gross", c.gross, p.gross, subtot=True))
    rows.append(
        _row(
            f"Less VAT {vat_rate.normalize():g}%",
            "vat",
            -c.vat,
            -p.vat,
            sub=True,
            dir=0,
        )
    )
    rows.append(_row("Net revenue", "net", c.net, p.net, tot=True))

    rows.append(PnlRow(sect="Costs"))

    cost_pairs: list[tuple[str, str, Decimal, Decimal, str]] = []
    for cat in ExpenseCategory:
        cur = c.exp.get(cat.value, Decimal("0"))
        prev = p.exp.get(cat.value, Decimal("0"))
        if cur or prev:
            cost_pairs.append((cat.value, cat.label, cur, prev, "exp"))
    for key, label in PNL_STOCK_LINES:
        cur = c.stock.get(key, Decimal("0"))
        prev = p.stock.get(key, Decimal("0"))
        if cur or prev:
            cost_pairs.append((key, label, cur, prev, "stock"))
    cost_pairs.sort(key=lambda x: x[2], reverse=True)
    for key, label, cur, prev, src in cost_pairs:
        rows.append(_row(label, key, cur, prev, sub=True, dir=-1, src=src))

    rows.append(_row("Total costs", "cost", c.cost, p.cost, tot=True, dir=-1))
    rows.append(PnlRow(sect="Result"))
    rows.append(
        _row(
            "Profit" if c.profit >= 0 else "Loss",
            "profit",
            c.profit,
            p.profit,
            tot=True,
            big=True,
        )
    )
    rows.append(_row("Margin", "margin", c.margin, p.margin, pct=True))
    return rows


def pnl_why(current: PnlSnapshot, previous: PnlSnapshot, rows: list[PnlRow], vs_label: str) -> str:
    if not previous.profit:
        return ""
    delta = (current.profit - previous.profit) / abs(previous.profit)
    base = vs_label
    if base.lower().startswith("same"):
        base = "the " + base

    lines = [
        {"r": r, "impact": (r.cur - r.prev) * Decimal(r.dir)}
        for r in rows
        if r.sub and r.dir
    ]
    lines = [x for x in lines if x["impact"]]
    worst = min(lines, key=lambda x: x["impact"], default=None)
    best = max(lines, key=lambda x: x["impact"], default=None)

    def amt(r: PnlRow) -> Decimal:
        return abs(r.cur - r.prev)

    def because(x) -> str:
        r = x["r"]
        up = r.cur > r.prev
        if r.dir > 0:
            word = "rose" if up else "fell"
        else:
            word = "went up" if up else "came down"
        return f"{r.label} {word} ৳{int(amt(r)):,}"

    def offset(x) -> str:
        r = x["r"]
        up = r.cur > r.prev
        return f"{r.label} {'up' if up else 'down'} ৳{int(amt(r)):,}"

    if abs(delta) < Decimal("0.005"):
        return f"Profit is about the same as {base}."
    rel = abs(delta)
    p100 = f"{float(rel * 100):.1f}".rstrip("0").rstrip(".")
    if current.profit < 0:
        lead = "The period is at a loss"
    else:
        lead = f"Profit is {p100}% {'below' if delta < 0 else 'above'} {base}"
    main = worst if delta < 0 else best
    other = best if delta < 0 else worst
    text = lead
    if main:
        text += f", mainly because {because(main)}"
    if other and other != main:
        text += f", partly offset by {offset(other)}"
    return text + "."


def _purchase_total(purchase: Purchase) -> Decimal:
    total = Decimal("0")
    for line in purchase.lines.all():
        total += line.qty_ordered * line.unit_cost
    return total


def pnl_notes(property, start: date, end: date, *, as_of: date | None = None) -> PnlNotes:
    as_of = min(as_of or end, timezone.localdate())

    owe_exp = Expense.objects.filter(
        property=property,
        is_voided=False,
        is_paid=False,
        date__lte=as_of,
    )
    owe = sum((e.amount for e in owe_exp), Decimal("0"))

    purchases = Purchase.objects.filter(
        property=property,
        is_voided=False,
        is_paid=False,
        order_date__lte=as_of,
    ).prefetch_related("lines")
    for purchase in purchases:
        owe += _purchase_total(purchase)

    guest_total = Decimal("0")
    reservations = Reservation.objects.filter(
        property=property,
        status__in=(ReservationStatus.CHECKED_IN, ReservationStatus.CHECKED_OUT),
    ).select_related("folio", "room_type")
    for res in reservations:
        guest_total += balance_due_for_reservation(res.folio, res)

    stock_purchased = Decimal("0")
    period_purchases = Purchase.objects.filter(
        property=property,
        is_voided=False,
        order_date__gte=start,
        order_date__lte=end,
    ).prefetch_related("lines")
    for purchase in period_purchases:
        stock_purchased += _purchase_total(purchase)

    return PnlNotes(owe=owe, guests=guest_total, stock_purchased=stock_purchased)


def pnl_detail(
    property,
    key: str,
    src: str,
    start: date,
    end: date,
) -> list[PnlDetailItem]:
    if src == "exp":
        items: list[PnlDetailItem] = []
        for expense in Expense.objects.filter(
            property=property,
            is_voided=False,
            category=key,
            date__gte=start,
            date__lte=end,
        ).order_by("-amount"):
            meta = f"{expense.number} · {expense.date.strftime('%d %b')}"
            if expense.payee:
                meta += f" · {expense.payee}"
            meta += " · paid" if expense.is_paid else " · unpaid"
            items.append(
                PnlDetailItem(
                    label=expense.description,
                    meta=meta,
                    value=expense.amount,
                    warn=not expense.is_paid,
                )
            )
        return items

    if src == "stock":
        by_item: dict[int, dict] = {}
        movements = StockMovement.objects.filter(
            stock_item__property=property,
            movement_type=key,
            at__date__gte=start,
            at__date__lte=end,
        ).select_related("stock_item")
        unit_costs = last_unit_costs_for_items({m.stock_item_id for m in movements})
        for movement in movements:
            item = movement.stock_item
            unit = unit_costs.get(item.id, Decimal("0"))
            value = (-movement.quantity) * unit
            entry = by_item.get(item.id)
            if not entry:
                entry = {
                    "label": item.name,
                    "qty": Decimal("0"),
                    "uom": item.unit,
                    "n": 0,
                    "value": Decimal("0"),
                }
                by_item[item.id] = entry
            entry["qty"] += -movement.quantity
            entry["n"] += 1
            entry["value"] += value
        result = []
        for entry in by_item.values():
            n = entry["n"]
            move_word = "move" if n == 1 else "moves"
            result.append(
                PnlDetailItem(
                    label=entry["label"],
                    meta=f"{entry['qty'].normalize()} {entry['uom']} · {n} {move_word}",
                    value=entry["value"],
                )
            )
        result.sort(key=lambda x: abs(x.value), reverse=True)
        return result

    # income
    by_key: dict[str, dict] = {}
    for reservation, line, bucket in _iter_folio_lines(property, start, end):
        if bucket != key:
            continue
        if key == "room":
            rk = str(reservation.room_type_id)
            entry = by_key.get(rk)
            if not entry:
                entry = {
                    "label": reservation.room_type.name,
                    "value": Decimal("0"),
                    "n": 0,
                }
                by_key[rk] = entry
            entry["value"] += line.amount
            entry["n"] += 1
        elif key == "adj":
            by_key[str(line.id)] = {
                "label": line.description,
                "meta": (
                    f"{reservation.code} · {reservation.guest.name} · "
                    f"{line.posted_at.date().strftime('%d %b')}"
                ),
                "value": line.amount,
                "url": f"/reservations/sheet/{reservation.pk}/",
            }
        elif key == "hall":
            rk = str(reservation.id)
            entry = by_key.get(rk)
            if not entry:
                entry = {
                    "label": reservation.guest.name,
                    "meta": f"{reservation.code} · {reservation.check_in.strftime('%d %b')}",
                    "value": Decimal("0"),
                    "url": f"/reservations/sheet/{reservation.pk}/",
                }
                by_key[rk] = entry
            entry["value"] += line.amount
        else:
            label = line.description.split(" · Room")[0]
            entry = by_key.get(label)
            if not entry:
                entry = {"label": label, "value": Decimal("0"), "n": 0}
                by_key[label] = entry
            entry["value"] += line.amount
            entry["n"] = entry.get("n", 0) + 1

    items = []
    for entry in by_key.values():
        meta = entry.get("meta", "")
        if not meta and key == "room":
            n = entry["n"]
            meta = f"{n} night" if n == 1 else f"{n} nights"
        elif not meta:
            n = entry.get("n", 0)
            meta = f"{n} charge" if n == 1 else f"{n} charges"
        items.append(
            PnlDetailItem(
                label=entry["label"],
                meta=meta,
                value=entry["value"],
                url=entry.get("url", ""),
            )
        )
    items.sort(key=lambda x: abs(x.value), reverse=True)
    return items