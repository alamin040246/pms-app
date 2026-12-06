from django.shortcuts import redirect, render

from apps.accounts.decorators import property_permission_any
from apps.accounts.services.dashboard import build_dashboard_context
from apps.accounts.services.landing import is_housekeeping_landing
from apps.accounts.services.permissions import can_spend, can_view_dashboard
from apps.accounts.views.nav import shell_context
from apps.inventory.services.property_context import get_active_property


def _can_open_home(request, property):
    return is_housekeeping_landing(request, property) or can_view_dashboard(
        request, property
    )


@property_permission_any(_can_open_home)
def home(request):
    prop = get_active_property(request)
    if is_housekeeping_landing(request, prop):
        return redirect("board:index")
    context = shell_context(
        request,
        property=prop,
        active_id="dashboard",
        page_title="Operations Dashboard",
        page_subtitle="Arrivals, occupancy, and tasks for today",
    )
    context.update(
        build_dashboard_context(
            request,
            prop,
            show_financial=can_spend(request, prop),
        )
    )
    return render(request, "home.html", context)