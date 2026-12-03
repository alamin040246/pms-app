from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.analytics.services.periods import resolve_period
from apps.audit.utils import record_event
from apps.finance.models import Expense, ExpenseCategory, ExpenseHistory
from apps.stock.models import Purchase


def _user_label(user) -> str:
    if not user:
        return "System"
    name = getattr(user, "display_name", None) or user.get_full_name()
    if name:
        return name
    return user.email or "System"


def next_expense_number(property) -> str:
    prefix = "EXP-"
    existing = (
        Expense.objects.filter(property=property, number__startswith=prefix)
        .values_list("number", flat=True)
    )
    max_n = 0
    for num in existing:
        try:
            max_n = max(max_n, int(num.rsplit("-", 1)[-1]))
        except (ValueError, IndexError):
            continue
    return f"{prefix}{max_n + 1:03d}"


def _append_history(expense: Expense, text: str, user) -> None:
    ExpenseHistory.objects.create(
        expense=expense,
        at=timezone.now(),
        actor=_user_label(user),
        text=text,
    )


@transaction.atomic
def record_expense(
    *,
    property,
    user,
    category: str,
    expense_date: date,
    description: str,
    amount: Decimal,
    payee: str = "",
    is_paid: bool = False,
    pay_method: str = "",
    pay_transaction_id: str = "",
    due_date: date | None = None,
    ticket=None,
    attachment=None,
    history_note: str = "",
) -> Expense:
    expense = Expense.objects.create(
        property=property,
        number=next_expense_number(property),
        category=category,
        date=expense_date,
        description=description.strip(),
        amount=amount,
        payee=(payee or "").strip(),
        is_paid=is_paid,
        paid_at=timezone.now() if is_paid else None,
        pay_method=(pay_method or "").strip() if is_paid else "",
        pay_transaction_id=(pay_transaction_id or "").strip() if is_paid else "",
        due_date=None if is_paid else due_date,
        ticket=ticket,
    )
    if attachment:
        expense.attachment = attachment
        expense.save(update_fields=["attachment"])
    note = history_note or "Recorded"
    if ticket:
        note = f"{note} · for {ticket.number}"
    _append_history(expense, note, user)
    if is_paid:
        _append_history(
            expense,
            f"Paid {amount} · {_pay_label(pay_method, pay_transaction_id)}",
            user,
        )
    record_event(
        property,
        "Expense recorded",
        "Expense",
        expense.number,
        user=user,
        after_value=str(amount),
    )
    return expense


def _pay_label(method: str, txn: str = "") -> str:
    m = (method or "cash").strip().lower()
    if m == "bkash" and txn:
        return f"bKash · {txn}"
    if m == "bkash":
        return "bKash"
    return "Cash"


@transaction.atomic
def mark_paid(
    expense: Expense,
    *,
    user,
    pay_method: str,
    pay_transaction_id: str = "",
) -> None:
    if expense.is_voided:
        raise ValueError("Cannot pay a voided expense.")
    if expense.is_paid:
        raise ValueError("Already paid.")
    method = (pay_method or "cash").strip().lower()
    if method not in ("cash", "bkash"):
        method = "cash"
    expense.is_paid = True
    expense.paid_at = timezone.now()
    expense.pay_method = method
    expense.pay_transaction_id = (
        pay_transaction_id.strip() if method == "bkash" else ""
    )
    expense.due_date = None
    expense.save(
        update_fields=[
            "is_paid",
            "paid_at",
            "pay_method",
            "pay_transaction_id",
            "due_date",
        ]
    )
    label = _pay_label(method, expense.pay_transaction_id)
    _append_history(expense, f"Paid {expense.amount} · {label}", user)
    record_event(
        expense.property,
        "Expense paid",
        "Expense",
        expense.number,
        user=user,
        after_value=label,
    )


@transaction.atomic
def void_expense(expense: Expense, *, user, reason: str) -> None:
    if expense.is_voided:
        return
    expense.is_voided = True
    expense.save(update_fields=["is_voided"])
    _append_history(expense, f"Voided · “{reason.strip()}”", user)
    record_event(
        expense.property,
        "Expense voided",
        "Expense",
        expense.number,
        user=user,
        before_value=str(expense.amount),
        after_value="Voided",
        reason=reason.strip(),
    )


def _purchase_total(purchase: Purchase) -> Decimal:
    if purchase.paid_total is not None:
        return purchase.paid_total
    total = Decimal("0")
    for line in purchase.lines.all():
        total += line.qty_ordered * line.unit_cost
    return total


@dataclass
class CategorySummaryRow:
    label: str
    count: int
    amount: Decimal
    unpaid: Decimal


@dataclass
class RepairRoomRow:
    label: str
    repair_count: int
    cost: Decimal


@dataclass
class ExpenseSummary:
    start: date
    end: date
    total_out: Decimal
    total_unpaid: Decimal
    repair_total: Decimal
    category_rows: list[CategorySummaryRow]
    repair_by_room: list[RepairRoomRow]


def summary_for_period(property, start: date, end: date) -> ExpenseSummary:
    expenses = Expense.objects.filter(
        property=property,
        is_voided=False,
        date__gte=start,
        date__lte=end,
    ).select_related("ticket", "ticket__room")

    purchases = (
        Purchase.objects.filter(
            property=property,
            is_voided=False,
            order_date__gte=start,
            order_date__lte=end,
        )
        .prefetch_related("lines")
    )

    category_rows: list[CategorySummaryRow] = []
    expense_totals = Decimal("0")
    expense_unpaid = Decimal("0")
    repair_total = Decimal("0")

    for code, label in ExpenseCategory.choices:
        qs = expenses.filter(category=code)
        agg = qs.aggregate(
            cnt=Count("id"),
            amt=Coalesce(Sum("amount"), Decimal("0")),
        )
        unpaid_agg = qs.filter(is_paid=False).aggregate(
            u=Coalesce(Sum("amount"), Decimal("0")),
        )
        cnt = agg["cnt"] or 0
        amt = agg["amt"] or Decimal("0")
        unpaid = unpaid_agg["u"] or Decimal("0")
        if cnt:
            category_rows.append(
                CategorySummaryRow(label=label, count=cnt, amount=amt, unpaid=unpaid)
            )
        expense_totals += amt
        expense_unpaid += unpaid
        if code == ExpenseCategory.MAINT:
            repair_total += amt

    pur_cnt = purchases.count()
    pur_amt = sum((_purchase_total(p) for p in purchases), Decimal("0"))
    pur_unpaid = sum(
        (_purchase_total(p) for p in purchases if not p.is_paid),
        Decimal("0"),
    )
    if pur_cnt:
        category_rows.append(
            CategorySummaryRow(
                label="Stock purchases",
                count=pur_cnt,
                amount=pur_amt,
                unpaid=pur_unpaid,
            )
        )

    total_out = expense_totals + pur_amt
    total_unpaid = expense_unpaid + pur_unpaid

    rooms: dict[str, dict] = {}
    for exp in expenses.filter(category=ExpenseCategory.MAINT, ticket__isnull=False):
        t = exp.ticket
        if t.room_id:
            key = f"Room {t.room.number}"
        elif t.area:
            key = t.area
        else:
            key = "Other"
        bucket = rooms.setdefault(key, {"tickets": set(), "cost": Decimal("0")})
        bucket["tickets"].add(t.id)
        bucket["cost"] += exp.amount

    repair_by_room = [
        RepairRoomRow(
            label=k,
            repair_count=len(v["tickets"]),
            cost=v["cost"],
        )
        for k, v in sorted(rooms.items(), key=lambda x: -x[1]["cost"])
    ][:5]

    return ExpenseSummary(
        start=start,
        end=end,
        total_out=total_out,
        total_unpaid=total_unpaid,
        repair_total=repair_total,
        category_rows=category_rows,
        repair_by_room=repair_by_room,
    )


def filter_expenses_queryset(
    property,
    *,
    pay_filter: str = "all",
    category: str = "",
    search: str = "",
    period_key: str = "all",
    custom_from: date | None = None,
    custom_to: date | None = None,
):
    qs = (
        Expense.objects.filter(property=property, is_voided=False)
        .select_related("ticket", "ticket__room")
        .order_by("-date", "-number")
    )
    if pay_filter == "unpaid":
        qs = qs.filter(is_paid=False)
    if category and category in dict(ExpenseCategory.choices):
        qs = qs.filter(category=category)
    if period_key and period_key != "all":
        period = resolve_period(
            period_key,
            custom_from=custom_from,
            custom_to=custom_to,
        )
        qs = qs.filter(date__gte=period.start, date__lte=period.end)
    if search:
        q = search.strip()
        if q:
            qs = qs.filter(
                Q(number__icontains=q)
                | Q(description__icontains=q)
                | Q(payee__icontains=q)
                | Q(ticket__number__icontains=q)
                | Q(ticket__item__icontains=q)
            )
    return qs


def payee_suggestions(property) -> list[str]:
    from apps.stock.models import Supplier

    names: set[str] = set(
        Supplier.objects.filter(property=property).values_list("name", flat=True)
    )
    for p in Expense.objects.filter(property=property).exclude(payee="").values_list(
        "payee", flat=True
    ):
        if p:
            names.add(p)
    return sorted(names)