from django.shortcuts import render

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_book
from apps.accounts.views.nav import shell_context
from apps.inventory.services.property_context import get_active_property


@property_permission(can_book)
def dayclose_index(request):
    prop = get_active_property(request)
    context = shell_context(
        request,
        property=prop,
        active_id="dayclose",
        page_title="Day close",
        page_subtitle="End of business day",
    )
    return render(request, "finance/dayclose/index.html", context)
