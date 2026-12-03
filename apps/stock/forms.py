from decimal import Decimal, InvalidOperation

from apps.stock.models import (
    STOCK_UNIT_VALUES,
    StockItem,
    StockItemType,
    StockUnit,
    Supplier,
    UsageFrequency,
    UsagePer,
)


def item_form_sheet_context(property, *, form_values=None, form_error=None, default_item_type=None):
    ctx = {
        "item_types": StockItemType.choices,
        "stock_units": StockUnit.choices,
        "usage_per_choices": UsagePer.choices,
        "usage_frequency_choices": UsageFrequency.choices,
        "suppliers": Supplier.objects.filter(property=property).order_by("name"),
        "form_error": form_error,
        "form_values": form_values or {},
        "default_item_type": default_item_type or StockItemType.SUPPLY,
    }
    return ctx


def _decimal_optional(raw, field_label):
    raw = (raw or "").strip()
    if not raw:
        return None, None
    try:
        return Decimal(raw), None
    except InvalidOperation:
        return None, f"{field_label} must be a number."


def validate_item_form(post, property):
    """Return (data dict, error message). data is None on error."""
    name = (post.get("name") or "").strip()
    item_type = (post.get("item_type") or "").strip()
    unit = (post.get("unit") or "").strip()

    if not name:
        return None, "Item name is required."
    if item_type not in dict(StockItemType.choices):
        return None, "Select a valid item type."
    if unit not in STOCK_UNIT_VALUES:
        return None, "Select a valid unit of measurement."

    reorder_raw = (post.get("reorder_level") or "").strip()
    if not reorder_raw:
        return None, "Minimum stock is required."
    try:
        reorder_level = Decimal(reorder_raw)
    except InvalidOperation:
        return None, "Minimum stock must be a number."
    if reorder_level < 0:
        return None, "Minimum stock cannot be negative."
    if reorder_level != reorder_level.quantize(Decimal("1")):
        return None, "Minimum stock must be a whole number."

    sell_price, err = _decimal_optional(post.get("sell_price"), "Selling price")
    if err:
        return None, err
    if item_type == StockItemType.SALE and sell_price is None:
        return None, "Selling price is required for minibar and shop items."

    extra_price, err = _decimal_optional(post.get("extra_price"), "Extra item price")
    if err:
        return None, err
    checkin_qty, err = _decimal_optional(post.get("checkin_qty"), "Check-in quantity")
    if err:
        return None, err
    usage_per = (post.get("usage_per") or "").strip()
    usage_frequency = (post.get("usage_frequency") or "").strip()

    if item_type == StockItemType.AMENITY:
        if checkin_qty is not None and checkin_qty > 0:
            if usage_per not in dict(UsagePer.choices):
                return None, "Usage per is required when check-in quantity is set."
            if usage_frequency not in dict(UsageFrequency.choices):
                return None, "Usage frequency is required when check-in quantity is set."
        else:
            checkin_qty = None
            usage_per = ""
            usage_frequency = ""
    else:
        checkin_qty = None
        usage_per = ""
        usage_frequency = ""
        extra_price = None

    supplier_id = None
    supplier_raw = (post.get("supplier_id") or "").strip()
    if supplier_raw:
        try:
            supplier_id = int(supplier_raw)
        except (TypeError, ValueError):
            return None, "Invalid supplier."
        if not Supplier.objects.filter(id=supplier_id, property=property).exists():
            return None, "Invalid supplier."

    return (
        {
            "name": name,
            "item_type": item_type,
            "unit": unit,
            "reorder_level": reorder_level,
            "supplier_id": supplier_id,
            "sell_price": sell_price,
            "extra_price": extra_price,
            "checkin_qty": checkin_qty,
            "usage_per": usage_per,
            "usage_frequency": usage_frequency,
        },
        None,
    )


def apply_item_data(item: StockItem, data):
    item.name = data["name"]
    item.item_type = data["item_type"]
    item.unit = data["unit"]
    item.reorder_level = data["reorder_level"]
    item.supplier_id = data["supplier_id"]
    item.sell_price = data["sell_price"]
    item.extra_price = data["extra_price"]
    item.checkin_qty = data["checkin_qty"]
    item.usage_per = data["usage_per"]
    item.usage_frequency = data["usage_frequency"]