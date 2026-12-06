from django.urls import reverse

from apps.inventory.models import Room, RoomType


NAV_ENTRIES = [
    {"id": "dashboard", "label": "Dashboard", "icon": "dash", "url_name": "accounts:home"},
    {"section": "Front desk"},
    {
        "id": "reservations",
        "label": "Reservations",
        "icon": "grid",
        "url_name": "reservations:grid",
    },
    {
        "id": "stay",
        "label": "Stay",
        "icon": "bed",
        "url_name": "reservations:stay",
    },
    {"id": "guests", "label": "Guest Profiles", "icon": "user", "url_name": "guests:list"},
    {"id": "board", "label": "Room board", "icon": "board", "url_name": "board:index"},
    {"id": "rooms", "label": "Rooms", "icon": "door", "url_name": "inventory:rooms_list"},
    {"id": "maintenance", "label": "Maintenance", "icon": "wrench", "url_name": "maintenance:tickets_list"},
    {"section": "Numbers"},
    {
        "id": "analytics",
        "label": "Analytics",
        "icon": "chart",
        "url_name": "analytics:index",
    },
    {"id": "reports", "label": "Reports", "icon": "doc"},
    {"section": "Money"},
    {"id": "dayclose", "label": "Day close", "icon": "daycheck"},
    {"id": "cash", "label": "Cash", "icon": "drawer", "url_name": "finance:cash"},
    {
        "id": "expenses",
        "label": "Expenses",
        "icon": "cash",
        "url_name": "finance:expenses",
    },
    {"id": "pnl", "label": "Profit & loss", "icon": "pnl", "url_name": "finance:pnl"},
    {"section": "Stores"},
    {"id": "stock-items", "label": "Items", "icon": "box", "url_name": "stock:items"},
    {"id": "stock-purchases", "label": "Purchases", "icon": "cash", "url_name": "stock:purchases"},
    {"id": "stock-suppliers", "label": "Suppliers", "icon": "user", "url_name": "stock:suppliers"},
    {"id": "stock-amenities", "label": "Room amenities", "icon": "bed", "url_name": "stock:amenities"},
    {"id": "stock-history", "label": "Stock history", "icon": "doc", "url_name": "stock:history"},
    {"section": "System"},
    {"id": "admin", "label": "Administration", "icon": "gear"},
]


def build_nav(active_id):
    items = []
    for entry in NAV_ENTRIES:
        if "section" in entry:
            items.append({"section": entry["section"]})
            continue
        item = {
            "label": entry["label"],
            "icon": entry["icon"],
            "active": entry.get("id") == active_id,
        }
        url_name = entry.get("url_name")
        if url_name:
            item["url"] = reverse(url_name)
        items.append(item)
    return items


def footer_stats(property):
    rooms = Room.objects.filter(property=property)
    halls = RoomType.objects.filter(property=property, is_hall=True).count()
    sellable = rooms.filter(room_type__is_hall=False).count()
    hall_rooms = rooms.filter(room_type__is_hall=True).count()
    if hall_rooms:
        return f"{sellable} rooms · {hall_rooms} event hall"
    return f"{sellable} rooms"


def demo_user_block():
    return {
        "user_initials": "AK",
        "user_name": "Ayesha Khan",
        "user_role": "General Manager",
    }


def user_block(request, property):
    if request.user.is_authenticated:
        name = request.user.display_name or request.user.email
        initials = "".join(p[0] for p in name.split()[:2]).upper()[:2] or "?"
        membership = (
            request.user.property_memberships.filter(
                property=property, is_active=True
            )
            .select_related("custom_role")
            .first()
        )
        role = ""
        if membership:
            role = (
                membership.custom_role.name
                if membership.custom_role
                else membership.get_builtin_role_display()
            )
        return {
            "user_initials": initials,
            "user_name": name,
            "user_role": role or "Staff",
        }
    return demo_user_block()


def shell_context(
    request,
    *,
    property,
    active_id,
    page_title,
    page_subtitle="",
):
    ctx = {
        "page_title": page_title,
        "page_subtitle": page_subtitle,
        "nav_items": build_nav(active_id),
        "property_name": property.name,
        "property_tagline": "Bedlu · Property management",
        "nav_foot": footer_stats(property),
    }
    ctx.update(user_block(request, property))
    return ctx