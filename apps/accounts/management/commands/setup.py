from django.core.management.base import BaseCommand

from apps.properties.services.setup import setup_workspace


class Command(BaseCommand):
    help = "Create Hotel Shapla (property, settings, floors G + 1–4) when missing."

    def handle(self, *args, **options):
        result = setup_workspace()
        prop = result.property
        total_floors = prop.floors.count()

        parts = [prop.name]
        if result.property_created:
            parts.append("property created")
        if result.settings_created:
            parts.append("settings created")
        if result.floors_created:
            codes = ", ".join(f.code for f in result.floors_created)
            parts.append(f"floors added: {codes}")
        elif total_floors:
            parts.append(f"floors already present ({total_floors} total)")

        msg = " · ".join(parts)
        if (
            result.property_created
            or result.settings_created
            or result.floors_created
        ):
            self.stdout.write(self.style.SUCCESS(msg))
        else:
            self.stdout.write(msg)