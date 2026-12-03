from collections.abc import Callable
from functools import wraps

from urllib.parse import quote

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse

from apps.accounts.services.membership import get_inactive_membership
from apps.accounts.services.permissions import require_membership
from apps.inventory.services.property_context import get_active_property


def property_permission(
    check: Callable[[HttpRequest, object], bool],
    *,
    message: str = "",
):
    """Login, active property membership, and module permission check."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(request, *args, **kwargs):
            property = get_active_property(request)
            if property is None:
                return HttpResponseForbidden(message or "Forbidden")
            if not require_membership(request, property):
                join_url = reverse("accounts:join_property")
                nxt = quote(request.get_full_path(), safe="")
                query = f"next={nxt}"
                if get_inactive_membership(request.user, property):
                    query += "&state=activate"
                return redirect(f"{join_url}?{query}")
            if not check(request, property):
                return HttpResponseForbidden(message or "Forbidden")
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def property_permission_any(*checks: Callable[[HttpRequest, object], bool], **kwargs):
    """Pass if any of the permission checks succeed."""

    def combined(request, property):
        return any(fn(request, property) for fn in checks)

    return property_permission(combined, **kwargs)