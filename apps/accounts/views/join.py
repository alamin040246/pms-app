from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.accounts.services.landing import default_landing_url
from apps.accounts.services.membership import (
    activate_membership,
    bootstrap_membership,
    membership_setup_state,
)
from apps.accounts.services.permissions import require_membership
from apps.inventory.services.property_context import get_active_property


def _safe_next(request) -> str:
    nxt = (request.GET.get("next") or request.POST.get("next") or "").strip()
    if nxt and nxt.startswith("/") and not nxt.startswith("//"):
        return nxt
    prop = get_active_property(request)
    if prop is not None:
        return default_landing_url(request, prop)
    return reverse("accounts:home")


def _join_context(request, property, *, setup_state, error=None):
    message = ""
    if setup_state == "none":
        message = (
            f"{property.name} already has staff. Ask an administrator "
            "to add you before you can use Bedlu."
        )
    return {
        "property": property,
        "setup_state": setup_state,
        "next": request.GET.get("next") or request.POST.get("next", ""),
        "error": error,
        "message": message,
    }


@require_http_methods(["GET", "POST"])
@login_required
def join_property(request):
    property = get_active_property(request)
    if property is None:
        return render(
            request,
            "accounts/join.html",
            {"setup_state": "error", "error": "No hotel property is configured yet."},
            status=503,
        )

    if require_membership(request, property):
        return redirect(_safe_next(request))

    setup_state = membership_setup_state(request.user, property)

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        ctx = _join_context(request, property, setup_state=setup_state)
        try:
            if action == "activate":
                if setup_state != "activate":
                    raise ValueError("No pending invitation to accept.")
                activate_membership(request.user, property)
            elif action == "bootstrap":
                if setup_state != "bootstrap":
                    raise ValueError("This property is already set up.")
                bootstrap_membership(request.user, property)
            else:
                raise ValueError("Unknown action.")
        except ValueError as exc:
            ctx["error"] = str(exc)
            return render(request, "accounts/join.html", ctx, status=400)
        return redirect(_safe_next(request))

    return render(
        request,
        "accounts/join.html",
        _join_context(request, property, setup_state=setup_state),
    )