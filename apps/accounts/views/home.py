from django.shortcuts import render

from apps.accounts.decorators import property_permission
from apps.accounts.services.permissions import can_view_dashboard
from apps.accounts.views.nav import shell_context
from apps.inventory.services.property_context import get_active_property


@property_permission(can_view_dashboard)
def home(request):
    prop = get_active_property(request)
    context = shell_context(
        request,
        property=prop,
        active_id="dashboard",
        page_title="Operations Dashboard",
        page_subtitle="Arrivals, occupancy, and tasks for today",
    )
    return render(request, "home.html", context)