from django.core.exceptions import ObjectDoesNotExist

from apps.properties.models import Property


DEMO_PROPERTY_SLUG = "hotel-shapla"


def get_active_property(request):
    """Interim: single demo property until session / membership switcher exists."""
    try:
        return Property.objects.get(slug=DEMO_PROPERTY_SLUG, is_active=True)
    except ObjectDoesNotExist:
        return Property.objects.filter(is_active=True).order_by("id").first()