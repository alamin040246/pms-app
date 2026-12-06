"""Onboarding checklist for Administration setup tab."""

from django.urls import reverse

from apps.accounts.models import BuiltinRole, PropertyMembership
from apps.inventory.models import ChargeCatalog, Room, RoomType
from apps.properties.services.setup import ensure_property_settings
from apps.stock.models import StockItem, StockItemType, Supplier


def build_setup_steps(property) -> dict:
    settings, _ = ensure_property_settings(property)
    types = RoomType.objects.filter(property=property, is_hall=False)
    rooms = Room.objects.filter(property=property, room_type__is_hall=False)
    charges = ChargeCatalog.objects.filter(property=property)
    suppliers = Supplier.objects.filter(property=property)
    items = StockItem.objects.filter(property=property)
    amenities = StockItem.objects.filter(
        property=property, item_type=StockItemType.AMENITY
    )
    kit_count = amenities.exclude(checkin_qty__isnull=True).count()
    staff_extra = PropertyMembership.objects.filter(
        property=property, is_active=True
    ).exclude(builtin_role=BuiltinRole.ADMIN).count()
    pending_invites = PropertyMembership.objects.filter(
        property=property,
        is_active=False,
        invite_sent_at__isnull=False,
        invite_accepted_at__isnull=True,
    ).count()

    steps = []

    prop_ok = bool(property.name and property.address and settings.vat_rate is not None)
    steps.append(
        {
            "ok": prop_ok,
            "title": "Property details and VAT",
            "detail": f"{property.name} · VAT {settings.vat_rate}% · day closes at {settings.day_close_time.strftime('%H:%M')}",
            "url": reverse("accounts:administration") + "?tab=settings",
            "button": "Review" if prop_ok else "Set up",
        }
    )

    types_ok = types.exists()
    type_detail = (
        " · ".join(f"{t.name}" for t in types[:3])
        if types_ok
        else "None yet"
    )
    if types.count() > 3:
        type_detail += f" · +{types.count() - 3} more"
    steps.append(
        {
            "ok": types_ok,
            "title": "Room types and rates",
            "detail": type_detail,
            "url": reverse("inventory:rooms_list") + "?tab=types",
            "button": "Review" if types_ok else "Set up",
        }
    )

    rooms_ok = rooms.exists()
    steps.append(
        {
            "ok": rooms_ok,
            "title": "Rooms",
            "detail": f"{rooms.count()} room{'s' if rooms.count() != 1 else ''}" if rooms_ok else "None yet",
            "url": reverse("inventory:rooms_list"),
            "button": "Review" if rooms_ok else "Set up",
        }
    )

    charges_ok = charges.exists()
    steps.append(
        {
            "ok": charges_ok,
            "title": "Charges and prices",
            "detail": f"{charges.count()} on the folio list" if charges_ok else "None yet",
            "url": reverse("inventory:room_charges"),
            "button": "Review" if charges_ok else "Set up",
        }
    )

    stock_ok = suppliers.count() > 0 and items.exists()
    steps.append(
        {
            "ok": stock_ok,
            "title": "Suppliers and stock items",
            "detail": f"{suppliers.count()} supplier{'s' if suppliers.count() != 1 else ''} · {items.count()} item{'s' if items.count() != 1 else ''}",
            "url": reverse("stock:suppliers"),
            "button": "Review" if stock_ok else "Set up",
        }
    )

    kit_ok = kit_count > 0
    steps.append(
        {
            "ok": kit_ok,
            "title": "Room amenities taken at check-in",
            "detail": f"{kit_count} rule{'s' if kit_count != 1 else ''}" if kit_ok else "No rules yet",
            "url": reverse("stock:amenities"),
            "button": "Review" if kit_ok else "Set up",
        }
    )

    staff_ok = staff_extra > 0 and pending_invites == 0
    staff_detail = f"{staff_extra} besides the Admin"
    if pending_invites:
        staff_detail += f" · {pending_invites} invite{'s' if pending_invites != 1 else ''} pending"
    steps.append(
        {
            "ok": staff_ok,
            "title": "Staff accounts",
            "detail": staff_detail if staff_extra else "Only the administrator so far",
            "url": reverse("accounts:administration") + "?tab=users",
            "button": "Review" if staff_ok else "Set up",
        }
    )

    flash_ok = bool((settings.flash_recipients or "").strip())
    recip_count = len(
        [x for x in settings.flash_recipients.split(",") if x.strip()]
    ) if flash_ok else 0
    steps.append(
        {
            "ok": flash_ok,
            "title": "Daily flash recipients",
            "detail": (
                f"{recip_count} recipient{'s' if recip_count != 1 else ''} at {settings.flash_time.strftime('%H:%M')}"
                if flash_ok
                else "Nobody yet"
            ),
            "url": reverse("accounts:administration") + "?tab=settings",
            "button": "Review" if flash_ok else "Set up",
        }
    )

    done = sum(1 for s in steps if s["ok"])
    return {"steps": steps, "done": done, "total": len(steps)}