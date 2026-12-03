from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.models import BuiltinRole, PropertyMembership
from apps.accounts.views.nav import shell_context
from apps.analytics.services.periods import resolve_period
from apps.finance.models import Expense, ExpenseCategory, ExpenseHistory
from apps.finance.services import expenses as exp_svc
from apps.inventory.services.property_context import get_active_property


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _can_spend(request, property):
    from django.conf import settings

    membership = None
    if request.user.is_authenticated:
        membership = (
            PropertyMembership.objects.filter(
                property=property,
                user=request.user,
                is_active=True,
            )
            .select_related("custom_role")
            .first()
        )
    if membership is None and settings.DEBUG:
        return True
    if not membership:
        return False
    if membership.can_spend:
        return True
    if membership.custom_role is None:
        return membership.builtin_role in (
            BuiltinRole.ADMIN,
            BuiltinRole.MANAGER,
        )
    return False


def _parse_date(raw: str) -> date | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _list_params(request):
    tab = request.GET.get("tab", "list")
    if tab not in ("list", "summary"):
        tab = "list"
    pay_filter = request.GET.get("pay", "all")
    if pay_filter not in ("all", "unpaid"):
        pay_filter = "all"
    category = (request.GET.get("category") or "").strip()
    period_key = request.GET.get("period", "all")
    custom_from = _parse_date(request.GET.get("from"))
    custom_to = _parse_date(request.GET.get("to"))
    search = (request.GET.get("q") or "").strip()
    summary_period = request.GET.get("sp", "month")
    return {
        "tab": tab,
        "pay_filter": pay_filter,
        "category": category,
        "period_key": period_key,
        "custom_from": custom_from,
        "custom_to": custom_to,
        "search": search,
        "summary_period": summary_period,
    }


def _expense_shell(request, property, page_subtitle=""):
    return shell_context(
        request,
        property=property,
        active_id="expenses",
        page_title="Expenses",
        page_subtitle=page_subtitle or "Money out that is not stock",
    )


def _build_list_context(request, property, params):
    expenses = list(
        exp_svc.filter_expenses_queryset(
            property,
            pay_filter=params["pay_filter"],
            category=params["category"],
            search=params["search"],
            period_key=params["period_key"],
            custom_from=params["custom_from"],
            custom_to=params["custom_to"],
        )
    )
    total_amt = sum((e.amount for e in expenses), Decimal("0"))
    owed = sum((e.amount for e in expenses if not e.is_paid), Decimal("0"))
    unpaid_all = Expense.objects.filter(
        property=property, is_voided=False, is_paid=False
    ).count()
    return {
        "expenses": expenses,
        "total_amt": total_amt,
        "owed": owed,
        "unpaid_count": unpaid_all,
        "categories": ExpenseCategory.choices,
        "today": timezone.localdate(),
        **params,
    }


def _build_summary_context(request, property, params):
    period = resolve_period(
        params["summary_period"],
        custom_from=params["custom_from"],
        custom_to=params["custom_to"],
    )
    summary = exp_svc.summary_for_period(property, period.start, period.end)
    return {
        "summary": summary,
        "period": period,
        "period_choices": [
            ("week", "This week"),
            ("month", "This month"),
            ("last", "Last month"),
            ("custom", "Custom…"),
        ],
        **params,
    }


@require_GET
def expenses_index(request):
    property = get_active_property(request)
    params = _list_params(request)
    can_spend = _can_spend(request, property)

    if _is_htmx(request):
        if params["tab"] == "summary":
            ctx = _build_summary_context(request, property, params)
            ctx["can_spend"] = can_spend
            return render(request, "finance/expenses/_summary.html", ctx)
        ctx = _build_list_context(request, property, params)
        ctx["can_spend"] = can_spend
        return render(request, "finance/expenses/_tab_body.html", ctx)

    ctx = _expense_shell(request, property)
    ctx.update(_build_list_context(request, property, params))
    if params["tab"] == "summary":
        ctx.update(_build_summary_context(request, property, params))
    ctx.update(
        {
            "can_spend": can_spend,
            "panel_url": reverse("finance:expense_panel"),
            "page_url": reverse("finance:expenses"),
            "payees": exp_svc.payee_suggestions(property),
        }
    )
    return render(request, "finance/expenses/index.html", ctx)


@require_GET
def expense_panel(request):
    property = get_active_property(request)
    can_spend = _can_spend(request, property)
    is_new = request.GET.get("new") == "1"
    expense_id = request.GET.get("id")
    action = request.GET.get("action", "")

    if is_new:
        if not can_spend:
            return HttpResponseForbidden("Forbidden")
        today = timezone.localdate()
        return render(
            request,
            "finance/expenses/_new_sheet.html",
            {
                "can_spend": can_spend,
                "categories": ExpenseCategory.choices,
                "today": today,
                "default_due": today + timedelta(days=15),
                "payees": exp_svc.payee_suggestions(property),
                "pay_now": True,
                "pay_method": "cash",
            },
        )

    if not expense_id:
        return HttpResponse(status=404)

    expense = get_object_or_404(
        Expense.objects.prefetch_related("history", "ticket", "ticket__room"),
        pk=expense_id,
        property=property,
        is_voided=False,
    )

    if action == "pay":
        if not can_spend or expense.is_paid:
            return HttpResponseForbidden("Forbidden")
        return render(
            request,
            "finance/expenses/_pay_sheet.html",
            {"expense": expense, "can_spend": can_spend},
        )

    if action == "void":
        if not can_spend:
            return HttpResponseForbidden("Forbidden")
        return render(
            request,
            "finance/expenses/_void_sheet.html",
            {"expense": expense, "can_spend": can_spend},
        )

    sub_tab = request.GET.get("tab", "detail")
    return render(
        request,
        "finance/expenses/_panel.html",
        {
            "expense": expense,
            "can_spend": can_spend,
            "sub_tab": sub_tab,
        },
    )


@require_POST
def expense_create(request):
    property = get_active_property(request)
    if not _can_spend(request, property):
        return HttpResponseForbidden("Forbidden")

    category = (request.POST.get("category") or "").strip()
    if category not in dict(ExpenseCategory.choices):
        messages.error(request, "Choose a category.")
        return redirect("finance:expenses")

    description = (request.POST.get("description") or "").strip()
    if not description:
        messages.error(request, "Say what the money was for.")
        return redirect("finance:expenses")

    expense_date = _parse_date(request.POST.get("date")) or timezone.localdate()
    if expense_date > timezone.localdate():
        messages.error(request, "The bill date can't be in the future.")
        return redirect("finance:expenses")

    try:
        amount = Decimal((request.POST.get("amount") or "0").strip())
    except (InvalidOperation, TypeError):
        messages.error(request, "Enter the amount paid.")
        return redirect("finance:expenses")
    if amount <= 0:
        messages.error(request, "Enter the amount paid.")
        return redirect("finance:expenses")

    pay_now = request.POST.get("pay_timing") == "now"
    pay_method = (request.POST.get("pay_method") or "cash").strip().lower()
    pay_txn = (request.POST.get("pay_transaction_id") or "").strip()
    due_date = _parse_date(request.POST.get("due_date"))
    payee = (request.POST.get("payee") or "").strip()
    attachment = request.FILES.get("attachment")

    if pay_now and pay_method == "bkash" and not pay_txn:
        messages.error(request, "Enter the bKash transaction ID.")
        return redirect("finance:expenses")
    if not pay_now and not due_date:
        due_date = expense_date  # reasonable default

    expense = exp_svc.record_expense(
        property=property,
        user=request.user if request.user.is_authenticated else None,
        category=category,
        expense_date=expense_date,
        description=description,
        amount=amount,
        payee=payee,
        is_paid=pay_now,
        pay_method=pay_method if pay_now else "",
        pay_transaction_id=pay_txn if pay_now else "",
        due_date=due_date if not pay_now else None,
        attachment=attachment,
    )
    messages.success(
        request,
        f"{expense.number} saved · {amount} · {'paid' if pay_now else 'unpaid'}",
    )
    return redirect("finance:expenses")


@require_POST
def expense_pay(request, pk):
    property = get_active_property(request)
    if not _can_spend(request, property):
        return HttpResponseForbidden("Forbidden")

    expense = get_object_or_404(
        Expense, pk=pk, property=property, is_voided=False
    )
    method = (request.POST.get("pay_method") or "cash").strip().lower()
    txn = (request.POST.get("pay_transaction_id") or "").strip()
    if method == "bkash" and not txn:
        messages.error(request, "Enter the bKash transaction ID.")
        q = urlencode({"id": pk, "action": "pay"})
        return redirect(f"{reverse('finance:expenses')}?panel=pay&{q}")

    try:
        exp_svc.mark_paid(
            expense,
            user=request.user if request.user.is_authenticated else None,
            pay_method=method,
            pay_transaction_id=txn,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("finance:expenses")

    messages.success(request, f"{expense.number} marked as paid")
    return redirect("finance:expenses")


@require_POST
def expense_void(request, pk):
    property = get_active_property(request)
    if not _can_spend(request, property):
        return HttpResponseForbidden("Forbidden")

    expense = get_object_or_404(
        Expense, pk=pk, property=property, is_voided=False
    )
    reason = (request.POST.get("reason") or "").strip()
    if not reason:
        messages.error(request, "A reason is required.")
        return redirect(f"{reverse('finance:expenses')}?id={pk}")

    exp_svc.void_expense(
        expense,
        user=request.user if request.user.is_authenticated else None,
        reason=reason,
    )
    messages.success(request, f"{expense.number} voided")
    return redirect("finance:expenses")


@require_POST
def expense_update(request, pk):
    property = get_active_property(request)
    if not _can_spend(request, property):
        return HttpResponseForbidden("Forbidden")

    expense = get_object_or_404(
        Expense, pk=pk, property=property, is_voided=False
    )
    field = (request.POST.get("field") or "").strip()
    value = (request.POST.get("value") or "").strip()
    reason = (request.POST.get("reason") or "").strip()

    allowed_unpaid = {"amount", "due_date", "description", "payee", "category", "date"}
    allowed_paid = {"description", "payee", "category", "date"}

    if expense.is_paid:
        if field not in allowed_paid:
            messages.error(request, "This field can't be changed after payment.")
            return redirect("finance:expenses")
    elif field not in allowed_unpaid:
        messages.error(request, "Invalid field.")
        return redirect("finance:expenses")

    if field in ("amount", "date", "category") and not reason:
        messages.error(request, "A reason is required for this change.")
        return redirect("finance:expenses")

    label_map = {
        "description": "What for",
        "category": "Category",
        "date": "Date",
        "payee": "Paid to",
        "amount": "Amount",
        "due_date": "Pay by",
    }

    if field == "amount":
        try:
            new_amt = Decimal(value)
        except (InvalidOperation, TypeError):
            messages.error(request, "Enter an amount above zero.")
            return redirect("finance:expenses")
        if new_amt <= 0:
            messages.error(request, "Enter an amount above zero.")
            return redirect("finance:expenses")
        old = str(expense.amount)
        expense.amount = new_amt
        expense.save(update_fields=["amount"])
        ExpenseHistory.objects.create(
            expense=expense,
            at=timezone.now(),
            actor=exp_svc._user_label(request.user),
            text=f"Edited · amount · “{reason}”",
        )
        messages.success(request, f"{expense.number} updated")
    elif field == "category":
        if value not in dict(ExpenseCategory.choices):
            messages.error(request, "Invalid category.")
            return redirect("finance:expenses")
        expense.category = value
        expense.save(update_fields=["category"])
        ExpenseHistory.objects.create(
            expense=expense,
            at=timezone.now(),
            actor=exp_svc._user_label(request.user),
            text=f"Edited · category · “{reason}”",
        )
        messages.success(request, f"{expense.number} updated")
    elif field == "date" or field == "due_date":
        d = _parse_date(value)
        if not d:
            messages.error(request, "Choose a date.")
            return redirect("finance:expenses")
        if field == "date" and d > timezone.localdate():
            messages.error(request, "The bill date can't be in the future.")
            return redirect("finance:expenses")
        if field == "date":
            expense.date = d
            expense.save(update_fields=["date"])
        else:
            expense.due_date = d
            expense.save(update_fields=["due_date"])
        ExpenseHistory.objects.create(
            expense=expense,
            at=timezone.now(),
            actor=exp_svc._user_label(request.user),
            text=f"Edited · {label_map[field].lower()} · “{reason}”",
        )
        messages.success(request, f"{expense.number} updated")
    elif field == "description":
        if not value:
            messages.error(request, "Say what the expense was for.")
            return redirect("finance:expenses")
        expense.description = value
        expense.save(update_fields=["description"])
        ExpenseHistory.objects.create(
            expense=expense,
            at=timezone.now(),
            actor=exp_svc._user_label(request.user),
            text="Edited · what for",
        )
        messages.success(request, f"{expense.number} updated")
    elif field == "payee":
        expense.payee = value
        expense.save(update_fields=["payee"])
        ExpenseHistory.objects.create(
            expense=expense,
            at=timezone.now(),
            actor=exp_svc._user_label(request.user),
            text="Edited · paid to",
        )
        messages.success(request, f"{expense.number} updated")

    if _is_htmx(request):
        return render(
            request,
            "finance/expenses/_panel.html",
            {
                "expense": Expense.objects.prefetch_related("history").get(pk=pk),
                "can_spend": True,
                "sub_tab": "detail",
            },
        )
    return redirect("finance:expenses")