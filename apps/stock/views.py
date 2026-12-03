from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.db import models, transaction
from django.db.models import Count, F, Max, Q, Sum
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.accounts.views.nav import shell_context
from apps.audit.utils import record_event
from apps.inventory.services.property_context import get_active_property
from apps.stock.forms import apply_item_data, item_form_sheet_context, validate_item_form
from apps.stock.models import (
    Purchase,
    PurchaseLine,
    StockItem,
    StockItemType,
    StockMovement,
    StockMovementType,
    Supplier,
)


STOCK_PAGES = {
    "items": {
        "url_name": "stock:items",
        "nav_id": "stock-items",
        "title": "Items",
        "subtitle": "On-hand stock, minimums, and counts",
    },
    "purchases": {
        "url_name": "stock:purchases",
        "nav_id": "stock-purchases",
        "title": "Purchases",
        "subtitle": "Orders, receipts, and unpaid bills",
    },
    "suppliers": {
        "url_name": "stock:suppliers",
        "nav_id": "stock-suppliers",
        "title": "Suppliers",
        "subtitle": "Who you buy from",
    },
    "kit": {
        "url_name": "stock:amenities",
        "nav_id": "stock-amenities",
        "title": "Room amenities",
        "subtitle": "What check-in takes from stock",
    },
    "history": {
        "url_name": "stock:history",
        "nav_id": "stock-history",
        "title": "Stock history",
        "subtitle": "Movements in and out",
    },
}


def _stock_location(section, params=None):
    url = reverse(STOCK_PAGES[section]["url_name"])
    if not params:
        return url
    if hasattr(params, "lists"):
        pairs = params.lists()
    else:
        pairs = params.items()
    clean = []
    for key, value in pairs:
        if isinstance(value, (list, tuple)):
            values = value
        else:
            values = [value]
        for item in values:
            if item not in (None, ""):
                clean.append((key, item))
    if not clean:
        return url
    return f"{url}?{urlencode(clean)}"


def _shell(request, page_title, page_subtitle="", active_id="stock-items"):
    property = get_active_property(request)
    return shell_context(
        request,
        property=property,
        active_id=active_id,
        page_title=page_title,
        page_subtitle=page_subtitle,
    )


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _can_buy(request, property):
    from django.conf import settings

    from apps.accounts.models import BuiltinRole, PropertyMembership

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
    return membership.custom_role is not None or membership.builtin_role in [
        BuiltinRole.ADMIN,
        BuiltinRole.MANAGER,
        BuiltinRole.FRONTDESK,
    ]


def _user_label(user):
    if not user:
        return "System"
    name = user.get_full_name()
    if name:
        return name
    return user.email or "System"


def _get_stock_items(property, item_type=None, search=None):
    qs = StockItem.objects.filter(property=property)
    if item_type:
        qs = qs.filter(item_type=item_type)
    if search:
        qs = qs.filter(name__icontains=search)
    return qs.order_by("name")


def _get_purchases(property, status_filter=None, search=None):
    qs = (
        Purchase.objects.filter(property=property)
        .select_related("supplier", "ordered_by")
        .prefetch_related("lines__stock_item")
    )
    if search:
        qs = qs.filter(
            Q(number__icontains=search) | Q(supplier__name__icontains=search)
        )
    if status_filter == "receive":
        qs = qs.filter(is_voided=False, lines__qty_ordered__gt=F("lines__qty_received")).distinct()
    elif status_filter == "unpaid":
        qs = qs.filter(is_voided=False, is_paid=False)
    elif status_filter == "all":
        qs = qs.filter(is_voided=False)
    return qs.order_by("-order_date", "-number")


def _get_suppliers(property, search=None):
    qs = Supplier.objects.filter(property=property)
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(phone__icontains=search)
            | Q(email__icontains=search)
        )
    return qs.annotate(
        purchase_count=Count(
            "purchases", filter=Q(purchases__is_voided=False), distinct=True
        ),
        last_order=Max(
            "purchases__order_date", filter=Q(purchases__is_voided=False)
        ),
    ).order_by("name")


def _supplier_owed(property, supplier):
    total = Decimal("0")
    for purchase in supplier.purchases.filter(property=property, is_voided=False, is_paid=False):
        for line in purchase.lines.all():
            total += Decimal(str(line.qty_ordered)) * Decimal(str(line.unit_cost))
    return total


def _get_movements(property, days=30, item_id=None, movement_type=None, search=None):
    from_date = None
    if days != "all":
        try:
            days_int = int(days)
            from_date = date.today() - timedelta(days=days_int)
        except (TypeError, ValueError):
            from_date = date.today() - timedelta(days=30)

    qs = StockMovement.objects.filter(stock_item__property=property).select_related(
        "stock_item", "by"
    )
    if from_date:
        qs = qs.filter(at__date__gte=from_date)
    if item_id:
        qs = qs.filter(stock_item_id=item_id)
    if movement_type:
        qs = qs.filter(movement_type=movement_type)
    if search:
        qs = qs.filter(
            Q(stock_item__name__icontains=search)
            | Q(reference_id__icontains=search)
            | Q(reason__icontains=search)
        )
    return qs.order_by("-at")


def _tab_counts(property):
    items = StockItem.objects.filter(property=property)
    low = items.filter(
        Q(reorder_level__isnull=False) & Q(qty_on_hand__lte=F("reorder_level"))
    ).count()
    purchases = Purchase.objects.filter(property=property, is_voided=False)
    to_receive = (
        purchases.filter(lines__qty_ordered__gt=F("lines__qty_received"))
        .distinct()
        .count()
    )
    unpaid = purchases.filter(is_paid=False).count()
    suppliers = Supplier.objects.filter(property=property).count()
    amenities = items.filter(item_type=StockItemType.AMENITY).count()
    since = date.today() - timedelta(days=30)
    movements = StockMovement.objects.filter(
        stock_item__property=property, at__date__gte=since
    ).count()
    return {
        "items": items.count(),
        "low": low,
        "to_receive": to_receive,
        "unpaid": unpaid,
        "suppliers": suppliers,
        "amenities": amenities,
        "movements": movements,
    }


def _on_way_count(property, low_item_ids):
    if not low_item_ids:
        return 0
    lines = PurchaseLine.objects.filter(
        purchase__property=property,
        purchase__is_voided=False,
        stock_item_id__in=low_item_ids,
        qty_ordered__gt=F("qty_received"),
    )
    return lines.values("stock_item_id").distinct().count()


def _next_purchase_number(property):
    last = (
        Purchase.objects.filter(property=property)
        .order_by("-id")
        .values_list("number", flat=True)
        .first()
    )
    if not last:
        return "PO-0001"
    prefix, _, tail = last.partition("-")
    try:
        n = int(tail) + 1
    except ValueError:
        n = Purchase.objects.filter(property=property).count() + 1
    return f"{prefix or 'PO'}-{n:04d}"


def _build_list_context(request, property, tab):
    item_type_filter = request.GET.get("item_type", "")
    search_filter = (request.GET.get("q") or "").strip()
    purchase_filter = request.GET.get("purchase_status", "all")
    history_days = request.GET.get("days", "30")
    history_type = request.GET.get("movement_type", "")
    history_item = request.GET.get("history_item", "")
    kit_guests = request.GET.get("guests", "2")
    kit_nights = request.GET.get("nights", "1")
    kit_edit = request.GET.get("kit_edit") == "1"

    can_buy = _can_buy(request, property)
    ctx = {
        "active_tab": tab,
        "can_buy": can_buy,
        "item_types": StockItemType.choices,
        "item_type_filter": item_type_filter,
        "search_filter": search_filter,
        "purchase_filter": purchase_filter,
        "history_days": history_days,
        "history_type": history_type,
        "history_item": history_item,
        "movement_types": StockMovementType.choices,
        "tab_counts": _tab_counts(property),
        "today": date.today(),
        "kit_guests": kit_guests,
        "kit_nights": kit_nights,
        "kit_edit": kit_edit,
    }

    if tab == "items":
        items = _get_stock_items(property, item_type_filter or None, search_filter or None)
        low_items = items.filter(
            Q(reorder_level__isnull=False) & Q(qty_on_hand__lte=F("reorder_level"))
        )
        low_ids = list(low_items.values_list("id", flat=True))
        ctx.update(
            {
                "items": items,
                "low_count": low_items.count(),
                "on_way_count": _on_way_count(property, low_ids),
            }
        )
    elif tab == "purchases":
        ctx["purchases"] = _get_purchases(
            property, purchase_filter, search_filter or None
        )
    elif tab == "suppliers":
        ctx["suppliers"] = _get_suppliers(property, search_filter or None)
        ctx["supplier_owed"] = {
            s.id: _supplier_owed(property, s) for s in ctx["suppliers"]
        }
    elif tab == "kit":
        ctx["amenities"] = StockItem.objects.filter(
            property=property, item_type=StockItemType.AMENITY
        ).order_by("name")
        try:
            ctx["kit_guests"] = int(kit_guests)
            ctx["kit_nights"] = int(kit_nights)
        except ValueError:
            ctx["kit_guests"] = 2
            ctx["kit_nights"] = 1
    elif tab == "history":
        item_pk = None
        if history_item:
            try:
                item_pk = int(history_item)
            except ValueError:
                item_pk = None
        ctx["stock_items"] = StockItem.objects.filter(property=property).order_by(
            "name"
        )
        ctx["movements"] = list(
            _get_movements(
                property,
                days=history_days,
                item_id=item_pk,
                movement_type=history_type or None,
                search=search_filter or None,
            )[:100]
        )

    return ctx


def _stock_page(request, section):
    property = get_active_property(request)
    page = STOCK_PAGES[section]
    list_ctx = _build_list_context(request, property, section)
    if _is_htmx(request):
        return render(request, "stock/_tab_content.html", list_ctx)

    context = _shell(
        request,
        page["title"],
        page["subtitle"],
        active_id=page["nav_id"],
    )
    context.update(list_ctx)
    context["page_url"] = reverse(page["url_name"])
    context["stock_panel_url"] = reverse("stock:panel")
    context["item_sheet_url"] = reverse("stock:items")
    return render(request, "stock/index.html", context)


@require_GET
def stock_index(request):
    section = request.GET.get("tab", "items")
    if section not in STOCK_PAGES:
        section = "items"
    params = request.GET.copy()
    params.pop("tab", None)
    return redirect(_stock_location(section, params))


@require_GET
def stock_items(request):
    property = get_active_property(request)
    if _is_htmx(request):
        target = (request.headers.get("HX-Target") or "").strip()
        if target in ("stock-sheet-inner", "stock-sheet-tab-body"):
            return _stock_item_panel(request)
        list_ctx = _build_list_context(request, property, "items")
        return render(request, "stock/_tab_content.html", list_ctx)
    return _stock_page(request, "items")


@require_GET
def stock_purchases(request):
    return _stock_page(request, "purchases")


@require_GET
def stock_suppliers(request):
    return _stock_page(request, "suppliers")


@require_GET
def stock_amenities(request):
    return _stock_page(request, "kit")


@require_GET
def stock_history(request):
    return _stock_page(request, "history")


def _stock_item_panel(request):
    property = get_active_property(request)
    object_id = request.GET.get("id")
    is_new = request.GET.get("new") == "1"
    sub_tab = request.GET.get("tab", "")
    action = request.GET.get("action", "")
    partial = request.GET.get("partial") == "1"
    can_buy = _can_buy(request, property)

    if is_new:
        default_type = request.GET.get("item_type", StockItemType.SUPPLY)
        if default_type not in dict(StockItemType.choices):
            default_type = StockItemType.SUPPLY
        ctx = item_form_sheet_context(property, default_item_type=default_type)
        ctx["can_buy"] = can_buy
        return render(request, "stock/_item_panel_new.html", ctx)
    if action == "count" or (not object_id and request.GET.get("mode") == "count"):
        items = StockItem.objects.filter(property=property).order_by("name")
        prefill = request.GET.get("item")
        return render(
            request,
            "stock/_count_panel.html",
            {
                "can_buy": can_buy,
                "items": items,
                "prefill_item_id": prefill,
            },
        )
    if object_id:
        item = get_object_or_404(StockItem, id=object_id, property=property)
        if partial and sub_tab:
            if sub_tab == "pur":
                purchases = (
                    Purchase.objects.filter(property=property, lines__stock_item=item)
                    .select_related("supplier")
                    .distinct()
                    .order_by("-order_date")[:30]
                )
                return render(
                    request,
                    "stock/_item_panel_purchases_list.html",
                    {"purchases": purchases, "item": item},
                )
            movements = item.movements.select_related("by").order_by("-at")[:50]
            return render(
                request,
                "stock/_item_panel_moves.html",
                {"movements": movements, "item": item},
            )

        last_line = (
            PurchaseLine.objects.filter(stock_item=item)
            .select_related("purchase__supplier")
            .order_by("-purchase__order_date")
            .first()
        )
        on_way = PurchaseLine.objects.filter(
            stock_item=item,
            purchase__property=property,
            purchase__is_voided=False,
            qty_ordered__gt=F("qty_received"),
        ).exists()

        deficit = None
        if item.reorder_level is not None and item.qty_on_hand <= item.reorder_level:
            deficit = item.reorder_level - item.qty_on_hand
            if deficit < 0:
                deficit = Decimal("0")

        movements = item.movements.select_related("by").order_by("-at")[:50]
        panel_ctx = item_form_sheet_context(property, default_item_type=item.item_type)
        panel_ctx.update(
            {
                "item": item,
                "movements": movements,
                "can_buy": can_buy,
                "on_way": on_way,
                "last_line": last_line,
                "deficit": deficit,
                "panel_sub_tab": sub_tab or "moves",
            }
        )
        return render(request, "stock/_item_panel.html", panel_ctx)

    return JsonResponse({"error": "Invalid item panel"}, status=400)


@require_GET
def stock_panel(request):
    if not _is_htmx(request):
        panel_type = request.GET.get("type") or "items"
        tab_by_type = {
            "purchase": "purchases",
            "supplier": "suppliers",
            "item": "items",
        }
        section = tab_by_type.get(panel_type, "items")
        params = {"panel": "1"}
        for key in ("type", "new", "id", "sup", "item", "action", "tab", "partial"):
            val = request.GET.get(key)
            if val not in (None, ""):
                params[key] = val
        return redirect(_stock_location(section, params))

    property = get_active_property(request)
    panel_type = request.GET.get("type")
    object_id = request.GET.get("id")
    is_new = request.GET.get("new") == "1"
    sub_tab = request.GET.get("tab", "")
    action = request.GET.get("action", "")
    partial = request.GET.get("partial") == "1"
    can_buy = _can_buy(request, property)

    if panel_type == "item":
        return _stock_item_panel(request)

    elif panel_type == "purchase":
        if is_new:
            suppliers = Supplier.objects.filter(property=property).order_by("name")
            items = StockItem.objects.filter(property=property).order_by("name")
            prefill_item = request.GET.get("item")
            prefill_sup = request.GET.get("sup")
            opened_later = bool(prefill_item or prefill_sup)
            return render(
                request,
                "stock/_purchase_panel_new.html",
                {
                    "can_buy": can_buy,
                    "suppliers": suppliers,
                    "stock_items": items,
                    "prefill_item_id": prefill_item,
                    "prefill_supplier_id": prefill_sup,
                    "today": date.today(),
                    "receive_now": not opened_later,
                    "pay_now": not opened_later,
                    "pay_method": "cash",
                },
            )
        if object_id:
            purchase = get_object_or_404(Purchase, id=object_id, property=property)
            if action == "receive":
                return render(
                    request,
                    "stock/_receive_panel.html",
                    {
                        "purchase": purchase,
                        "can_buy": can_buy,
                        "today": date.today(),
                    },
                )
            if sub_tab == "lines" and partial:
                return render(
                    request,
                    "stock/_purchase_panel_lines.html",
                    {"purchase": purchase, "today": date.today()},
                )
            return render(
                request,
                "stock/_purchase_panel.html",
                {
                    "purchase": purchase,
                    "can_buy": can_buy,
                    "today": date.today(),
                    "panel_sub_tab": sub_tab or "lines",
                },
            )

    elif panel_type == "supplier":
        if is_new:
            return render(
                request,
                "stock/_supplier_panel_new.html",
                {"can_buy": can_buy},
            )
        if object_id:
            supplier = get_object_or_404(Supplier, id=object_id, property=property)
            owed = _supplier_owed(property, supplier)
            if sub_tab == "purchases" and partial:
                purchases = supplier.purchases.filter(property=property).order_by(
                    "-order_date"
                )[:30]
                return render(
                    request,
                    "stock/_supplier_panel_purchases.html",
                    {"purchases": purchases, "supplier": supplier, "today": date.today()},
                )
            purchases = supplier.purchases.filter(property=property).order_by(
                "-order_date"
            )[:20]
            return render(
                request,
                "stock/_supplier_panel.html",
                {
                    "supplier": supplier,
                    "purchases": purchases,
                    "owed": owed,
                    "can_buy": can_buy,
                    "today": date.today(),
                    "panel_sub_tab": sub_tab or "purchases",
                },
            )

    return JsonResponse({"error": "Invalid panel"}, status=400)


def _htmx_redirect_or_refresh(request, tab="items"):
    location = _stock_location(tab)
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Trigger"] = "stockRefresh"
        response["HX-Redirect"] = location
        return response
    return redirect(location)


def _render_panel_error(request, template, ctx, message):
    ctx["form_error"] = message
    if _is_htmx(request):
        return render(request, template, ctx)
    messages.error(request, message)
    return redirect("stock:items")


def _render_item_panel_detail(request, property, item, *, form_error=None, form_values=None):
    last_line = (
        PurchaseLine.objects.filter(stock_item=item)
        .select_related("purchase__supplier")
        .order_by("-purchase__order_date")
        .first()
    )
    on_way = PurchaseLine.objects.filter(
        stock_item=item,
        purchase__property=property,
        purchase__is_voided=False,
        qty_ordered__gt=F("qty_received"),
    ).exists()
    deficit = None
    if item.qty_on_hand <= item.reorder_level:
        deficit = item.reorder_level - item.qty_on_hand
        if deficit < 0:
            deficit = Decimal("0")
    movements = item.movements.select_related("by").order_by("-at")[:50]
    panel_ctx = item_form_sheet_context(
        property,
        form_values=form_values,
        form_error=form_error,
        default_item_type=item.item_type,
    )
    panel_ctx.update(
        {
            "item": item,
            "movements": movements,
            "can_buy": True,
            "on_way": on_way,
            "last_line": last_line,
            "deficit": deficit,
            "panel_sub_tab": "moves",
        }
    )
    return render(request, "stock/_item_panel.html", panel_ctx)


@require_POST
def item_create(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        if _is_htmx(request):
            return HttpResponseForbidden("Forbidden")
        messages.error(request, "You do not have permission to add items.")
        return redirect("stock:items")

    data, err = validate_item_form(request.POST, property)
    ctx = item_form_sheet_context(
        property,
        form_values=request.POST,
        form_error=err,
        default_item_type=request.POST.get("item_type") or StockItemType.SUPPLY,
    )
    ctx["can_buy"] = True

    if err:
        return render(request, "stock/_item_panel_new.html", ctx)

    item = StockItem(property=property)
    apply_item_data(item, data)
    item.save()
    record_event(
        property,
        "Stock item added",
        "StockItem",
        item.id,
        user=request.user if request.user.is_authenticated else None,
        before_value="",
        after_value=data["name"],
        reason="Added in Stock",
    )
    messages.success(request, f"Added item: {data['name']}")
    tab = "kit" if data["item_type"] == StockItemType.AMENITY else "items"
    return _htmx_redirect_or_refresh(request, tab=tab)


@require_POST
def item_update(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    item = get_object_or_404(StockItem, pk=request.POST.get("item_id"), property=property)
    data, err = validate_item_form(request.POST, property)
    if err:
        if _is_htmx(request):
            return _render_item_panel_detail(
                request, property, item, form_error=err, form_values=request.POST
            )
        messages.error(request, err)
        return redirect("stock:items")

    before = item.name
    apply_item_data(item, data)
    item.save()
    record_event(
        property,
        "Stock item changed",
        "StockItem",
        item.id,
        user=request.user if request.user.is_authenticated else None,
        before_value=before,
        after_value=data["name"],
        reason="Edited in Stock",
    )
    messages.success(request, "Item updated.")
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Trigger"] = "stockRefresh"
        return response
    return redirect("stock:items")


@require_http_methods(["GET", "POST"])
def item_count(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    items = StockItem.objects.filter(property=property).order_by("name")

    if request.method == "GET":
        return render(
            request,
            "stock/_count_panel.html",
            {
                "can_buy": True,
                "items": items,
                "prefill_item_id": request.GET.get("item"),
            },
        )

    try:
        item_id = int(request.POST.get("item_id"))
    except (TypeError, ValueError):
        messages.error(request, "Select an item.")
        return redirect("stock:items")

    item = get_object_or_404(StockItem, id=item_id, property=property)
    qty_raw = (request.POST.get("new_qty") or "").strip()
    reason = (request.POST.get("reason") or "Stock count").strip() or "Stock count"

    try:
        new_qty = Decimal(qty_raw)
    except InvalidOperation:
        messages.error(request, "Enter a valid quantity.")
        return redirect("stock:items")

    old_qty = item.qty_on_hand
    delta = new_qty - old_qty

    with transaction.atomic():
        item.qty_on_hand = new_qty
        item.save(update_fields=["qty_on_hand"])
        StockMovement.objects.create(
            stock_item=item,
            movement_type=StockMovementType.ADJUSTMENT,
            quantity=delta,
            reference_type="count",
            reference_id=str(item.id),
            at=timezone.now(),
            by=request.user if request.user.is_authenticated else None,
            reason=reason,
        )

    record_event(
        property,
        "Stock count",
        "StockItem",
        item.id,
        user=request.user if request.user.is_authenticated else None,
        before_value=str(old_qty),
        after_value=str(new_qty),
        reason=reason,
    )
    messages.success(request, f"Counted {item.name}: {new_qty} {item.unit}")
    return _htmx_redirect_or_refresh(request, tab="items")


@require_POST
def supplier_create(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    name = (request.POST.get("name") or "").strip()
    ctx = {"can_buy": True, "form_values": request.POST}
    if not name:
        return _render_panel_error(request, "stock/_supplier_panel_new.html", ctx, "Supplier name is required.")

    supplier = Supplier.objects.create(
        property=property,
        name=name,
        phone=(request.POST.get("phone") or "").strip(),
        email=(request.POST.get("email") or "").strip(),
        address=(request.POST.get("address") or "").strip(),
    )
    record_event(
        property,
        "Supplier added",
        "Supplier",
        supplier.id,
        user=request.user if request.user.is_authenticated else None,
        before_value="",
        after_value=name,
        reason="Added in Stock",
    )
    messages.success(request, f"Added supplier: {name}")
    return _htmx_redirect_or_refresh(request, tab="suppliers")


@require_POST
def supplier_update(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    supplier = get_object_or_404(Supplier, pk=request.POST.get("supplier_id"), property=property)
    name = (request.POST.get("name") or "").strip()
    if not name:
        messages.error(request, "Supplier name is required.")
        return redirect("stock:suppliers")

    supplier.name = name
    supplier.phone = (request.POST.get("phone") or "").strip()
    supplier.email = (request.POST.get("email") or "").strip()
    supplier.address = (request.POST.get("address") or "").strip()
    supplier.save()
    messages.success(request, "Supplier updated.")
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Trigger"] = "stockRefresh"
        return response
    return redirect("stock:suppliers")


@require_POST
def purchase_create(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    supplier_id = request.POST.get("supplier_id")
    order_raw = str(date.today())
    expected_raw = (request.POST.get("expected_date") or "").strip()
    receive_now = request.POST.get("receive_now") == "1"
    pay_now = request.POST.get("pay_now") == "1"
    pay_method = (request.POST.get("pay_method") or "cash").strip().lower()
    if pay_method not in ("cash", "bkash"):
        pay_method = "cash"
    pay_txn = (request.POST.get("pay_txn") or "").strip()
    bill_no = (request.POST.get("bill_no") or "").strip()
    bill_file = request.FILES.get("bill_attachment")

    suppliers = Supplier.objects.filter(property=property).order_by("name")
    stock_items = StockItem.objects.filter(property=property).order_by("name")
    ctx = {
        "can_buy": True,
        "suppliers": suppliers,
        "stock_items": stock_items,
        "form_values": request.POST,
        "today": date.today(),
        "receive_now": receive_now,
        "pay_now": pay_now,
        "pay_method": pay_method,
        "prefill_supplier_id": supplier_id,
    }

    try:
        order_date = datetime.strptime(order_raw, "%Y-%m-%d").date()
    except ValueError:
        return _render_panel_error(
            request, "stock/_purchase_panel_new.html", ctx, "Order date is invalid."
        )

    expected_date = None
    if not receive_now and expected_raw:
        try:
            expected_date = datetime.strptime(expected_raw, "%Y-%m-%d").date()
        except ValueError:
            return _render_panel_error(
                request, "stock/_purchase_panel_new.html", ctx, "Expected date is invalid."
            )

    supplier = get_object_or_404(Supplier, id=supplier_id, property=property)

    lines = []
    idx = 0
    while True:
        item_key = f"line_item_{idx}"
        if item_key not in request.POST:
            break
        item_id = request.POST.get(item_key)
        qty_raw = (request.POST.get(f"line_qty_{idx}") or "").strip()
        cost_raw = (request.POST.get(f"line_cost_{idx}") or "").strip()
        if not item_id:
            idx += 1
            continue
        try:
            qty = Decimal(qty_raw)
            cost = Decimal(cost_raw)
        except InvalidOperation:
            return _render_panel_error(
                request, "stock/_purchase_panel_new.html", ctx, "Line quantities and costs must be numbers."
            )
        if qty <= 0:
            idx += 1
            continue
        stock_item = get_object_or_404(StockItem, id=item_id, property=property)
        lines.append((stock_item, qty, cost))
        idx += 1

    if not lines:
        return _render_panel_error(
            request, "stock/_purchase_panel_new.html", ctx, "Add at least one line item."
        )

    now = timezone.now()
    with transaction.atomic():
        create_kwargs = {
            "property": property,
            "number": _next_purchase_number(property),
            "supplier": supplier,
            "order_date": order_date,
            "expected_date": None if receive_now else expected_date,
            "received_at": now if receive_now else None,
            "ordered_by": request.user if request.user.is_authenticated else None,
            "bill_no": bill_no,
        }
        if bill_file:
            create_kwargs["bill_attachment"] = bill_file
        purchase = Purchase.objects.create(**create_kwargs)
        total = Decimal("0")
        for stock_item, qty, cost in lines:
            PurchaseLine.objects.create(
                purchase=purchase,
                stock_item=stock_item,
                qty_ordered=qty,
                qty_received=qty if receive_now else Decimal("0"),
                unit_cost=cost,
            )
            total += qty * cost
            if receive_now:
                stock_item.qty_on_hand += qty
                stock_item.save(update_fields=["qty_on_hand"])
                StockMovement.objects.create(
                    stock_item=stock_item,
                    movement_type=StockMovementType.RECEIPT,
                    quantity=qty,
                    reference_type="purchase",
                    reference_id=str(purchase.id),
                    at=now,
                    by=request.user if request.user.is_authenticated else None,
                    reason=f"Received on {purchase.number}",
                )
        if pay_now:
            purchase.is_paid = True
            purchase.paid_at = now
            purchase.pay_method = pay_method
            purchase.pay_transaction_id = pay_txn if pay_method == "bkash" else ""
            purchase.paid_total = total
            purchase.save(
                update_fields=[
                    "is_paid",
                    "paid_at",
                    "pay_method",
                    "pay_transaction_id",
                    "paid_total",
                ]
            )

    record_event(
        property,
        "Purchase recorded",
        "Purchase",
        purchase.id,
        user=request.user if request.user.is_authenticated else None,
        before_value="",
        after_value=purchase.number,
        reason="Recorded in Stock",
    )
    status = "stock updated" if receive_now else "waiting to receive"
    paid = "paid" if pay_now else "unpaid"
    messages.success(request, f"{purchase.number} saved · {status} · {paid}")
    return _htmx_redirect_or_refresh(request, tab="purchases")


@require_http_methods(["GET", "POST"])
def purchase_receive(request, pk):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    purchase = get_object_or_404(Purchase, id=pk, property=property)
    if purchase.is_voided:
        messages.error(request, "Purchase is cancelled.")
        return redirect("stock:purchases")

    if request.method == "GET":
        return render(
            request,
            "stock/_receive_panel.html",
            {"purchase": purchase, "can_buy": True, "today": date.today()},
        )

    now = timezone.now()
    any_received = False
    receive_all = request.POST.get("receive_all") == "1"

    with transaction.atomic():
        for line in purchase.lines.select_related("stock_item"):
            if receive_all:
                qty = line.qty_ordered - line.qty_received
                if qty <= 0:
                    continue
            else:
                key = f"recv_{line.id}"
                raw = (request.POST.get(key) or "").strip()
                if not raw:
                    continue
                try:
                    qty = Decimal(raw)
                except InvalidOperation:
                    continue
                if qty <= 0:
                    continue
                remaining = line.qty_ordered - line.qty_received
                if qty > remaining:
                    qty = remaining
            line.qty_received += qty
            line.save(update_fields=["qty_received"])
            item = line.stock_item
            item.qty_on_hand += qty
            item.save(update_fields=["qty_on_hand"])
            StockMovement.objects.create(
                stock_item=item,
                movement_type=StockMovementType.RECEIPT,
                quantity=qty,
                reference_type="purchase",
                reference_id=str(purchase.id),
                at=now,
                by=request.user if request.user.is_authenticated else None,
                reason=f"Received on {purchase.number}",
            )
            any_received = True

        if any_received:
            purchase.refresh_from_db()
            all_in = not purchase.lines.filter(qty_ordered__gt=F("qty_received")).exists()
            if all_in:
                purchase.received_at = now
            elif not purchase.received_at:
                purchase.received_at = now
            purchase.save(update_fields=["received_at"])

    if not any_received:
        messages.error(request, "Enter quantities to receive.")
        return render(
            request,
            "stock/_receive_panel.html",
            {"purchase": purchase, "can_buy": True, "today": date.today()},
        )

    messages.success(request, f"Received items for {purchase.number}")
    return _htmx_redirect_or_refresh(request, tab="purchases")


@require_POST
def purchase_pay(request, pk):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    purchase = get_object_or_404(Purchase, id=pk, property=property)
    if purchase.is_paid or purchase.is_voided:
        messages.error(request, "This purchase cannot be marked paid.")
        return redirect("stock:purchases")

    method = (request.POST.get("pay_method") or "cash").strip()
    total = Decimal("0")
    for line in purchase.lines.all():
        total += Decimal(str(line.qty_ordered)) * Decimal(str(line.unit_cost))

    purchase.is_paid = True
    purchase.paid_at = timezone.now()
    purchase.pay_method = method
    purchase.paid_total = total
    purchase.save(
        update_fields=["is_paid", "paid_at", "pay_method", "paid_total"]
    )
    record_event(
        property,
        "Purchase paid",
        "Purchase",
        purchase.id,
        user=request.user if request.user.is_authenticated else None,
        before_value="unpaid",
        after_value=str(total),
        reason=f"Marked paid ({method})",
    )
    messages.success(request, f"Marked {purchase.number} as paid")
    return _htmx_redirect_or_refresh(request, tab="purchases")


@require_POST
def kit_update(request):
    property = get_active_property(request)
    if not _can_buy(request, property):
        return HttpResponseForbidden("Forbidden")

    amenities = StockItem.objects.filter(
        property=property, item_type=StockItemType.AMENITY
    )
    updated = 0
    for item in amenities:
        qty_key = f"rule_qty_{item.id}"
        if qty_key not in request.POST:
            continue
        qty_raw = (request.POST.get(qty_key) or "").strip()
        per = request.POST.get(f"rule_per_{item.id}") or "room"
        when = request.POST.get(f"rule_when_{item.id}") or "stay"
        if per not in ("room", "guest"):
            per = "room"
        if when not in ("stay", "night"):
            when = "stay"
        if not qty_raw:
            item.checkin_qty = None
            item.usage_per = ""
            item.usage_frequency = ""
            item.save()
            updated += 1
            continue
        try:
            qty = Decimal(qty_raw)
        except (InvalidOperation, ValueError):
            continue
        if qty <= 0:
            item.checkin_qty = None
            item.usage_per = ""
            item.usage_frequency = ""
        else:
            item.checkin_qty = qty
            item.usage_per = per
            item.usage_frequency = when
        item.save()
        updated += 1

    if updated:
        messages.success(request, "Room amenity rules saved.")
    else:
        messages.info(request, "No rules changed.")

    guests = request.POST.get("guests", "2")
    nights = request.POST.get("nights", "1")
    if _is_htmx(request):
        return redirect(_stock_location("kit", {"guests": guests, "nights": nights}))
    return redirect(_stock_location("kit", {"guests": guests, "nights": nights}))