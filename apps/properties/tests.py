from django.core.management import call_command
from django.test import TestCase

from apps.inventory.models import Floor
from apps.inventory.services.property_context import DEMO_PROPERTY_SLUG
from apps.properties.models import Property, PropertySettings


class SetupCommandTests(TestCase):
    def test_setup_creates_property_settings_and_floors(self):
        call_command("setup", verbosity=0)

        prop = Property.objects.get(slug=DEMO_PROPERTY_SLUG)
        self.assertEqual(prop.name, "Hotel Shapla")
        self.assertTrue(prop.is_active)
        self.assertTrue(PropertySettings.objects.filter(property=prop).exists())
        codes = list(
            Floor.objects.filter(property=prop)
            .order_by("sort_order", "code")
            .values_list("code", flat=True)
        )
        self.assertEqual(codes, ["G", "1", "2", "3", "4"])

    def test_setup_is_idempotent(self):
        call_command("setup", verbosity=0)
        call_command("setup", verbosity=0)
        self.assertEqual(Property.objects.filter(slug=DEMO_PROPERTY_SLUG).count(), 1)
        self.assertEqual(
            Floor.objects.filter(property__slug=DEMO_PROPERTY_SLUG).count(), 5
        )