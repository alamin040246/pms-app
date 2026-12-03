from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from apps.inventory.services.floors import ensure_default_floors
from apps.inventory.services.property_context import DEMO_PROPERTY_SLUG
from apps.properties.models import Property, PropertySettings

DEFAULT_MAX_FLOOR = 4


@dataclass
class SetupResult:
    property: Property
    property_created: bool
    settings_created: bool
    floors_created: list


def ensure_property() -> tuple[Property, bool]:
    return Property.objects.get_or_create(
        slug=DEMO_PROPERTY_SLUG,
        defaults={
            "name": "Hotel Shapla",
            "address": "House 22, Road 11, Gulshan 1, Dhaka 1212",
            "city": "Dhaka",
            "owner_name": "Farhana Kabir",
            "owner_email": "farhana.kabir@hotelshapla.com.bd",
            "is_active": True,
        },
    )


def ensure_property_settings(property: Property) -> tuple[PropertySettings, bool]:
    return PropertySettings.objects.get_or_create(
        property=property,
        defaults={
            "vat_rate": Decimal("15"),
            "flash_recipients": (
                "farhana.kabir@hotelshapla.com.bd, "
                "imran.chowdhury@hotelshapla.com.bd"
            ),
            "flash_language": PropertySettings.FlashLanguage.BN,
        },
    )


def setup_workspace() -> SetupResult:
    """Idempotent first-time hotel setup: property, settings, floors."""
    prop, prop_created = ensure_property()
    settings, settings_created = ensure_property_settings(prop)
    floors_created = ensure_default_floors(prop, max_level=DEFAULT_MAX_FLOOR)
    return SetupResult(
        property=prop,
        property_created=prop_created,
        settings_created=settings_created,
        floors_created=floors_created,
    )