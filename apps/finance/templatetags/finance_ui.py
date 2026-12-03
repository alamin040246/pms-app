from datetime import date

from django import template
from django.utils import timezone

from apps.finance.models import ExpenseCategory

register = template.Library()


@register.filter
def expense_category_label(code):
    return dict(ExpenseCategory.choices).get(code, code)


@register.simple_tag
def expense_payment_status(expense):
    if expense.is_paid:
        method = (expense.pay_method or "cash").strip().lower()
        if method == "bkash" and expense.pay_transaction_id:
            return f"Paid · bKash · {expense.pay_transaction_id}"
        if method == "bkash":
            return "Paid · bKash"
        return "Paid · Cash"
    today = timezone.localdate()
    if expense.due_date and expense.due_date < today:
        days = (today - expense.due_date).days
        word = "day" if days == 1 else "days"
        return f"Unpaid · {days} {word} overdue"
    if expense.due_date:
        return f"Unpaid · due {expense.due_date.strftime('%d %b')}"
    return "Unpaid"


@register.filter
def expense_payment_attn(expense):
    if expense.is_paid:
        return False
    today = timezone.localdate()
    return bool(expense.due_date and expense.due_date < today)


@register.filter
def expense_ticket_where(ticket):
    if ticket.room_id:
        return f"Room {ticket.room.number}"
    return ticket.area or "—"