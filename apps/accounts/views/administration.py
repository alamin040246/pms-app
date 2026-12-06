from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import property_permission
from apps.accounts.models import (
    BuiltinRole,
    CustomRole,
    ModuleCode,
    PropertyMembership,
)
from apps.accounts.services.permissions import can_admin, can_view_admin, get_membership
from apps.accounts.services.roles import (
    ADMIN_MODS,
    BUILTIN_MATRIX_DISPLAY,
    BUILTIN_ROLE_LABELS,
    HOTEL_BUILTIN_ROLES,
    custom_role_matrix_row,
)
from apps.accounts.services.staff import (
    StaffServiceError,
    change_user_role,
    create_custom_role,
    invite_user,
    resend_invite,
    toggle_user_active,
)
from apps.accounts.views.nav import shell_context
from apps.audit.models import AuditEvent
from apps.audit.utils import record_event
from apps.inventory.services.property_context import get_active_property
from apps.properties.models import PropertySettings
from apps.properties.services.setup import ensure_property_settings

ADMIN_TABS = ("users", "roles", "settings", "audit")
ADMIN_ONLY_TABS = ("roles", "settings", "audit")


def _admin_shell(request, property, *, subtitle=""):
    return shell_context(
        request,
        property=property,
        active_id="admin",
        page_title="Administration",
        page_subtitle=subtitle or "Users, roles, and property settings",
    )


def _parse_tab(raw: str) -> str:
    if raw in ADMIN_TABS:
        return raw
    return "users"


def _role_choices(property) -> list[tuple[str, str]]:
    choices = [
        (role, BUILTIN_ROLE_LABELS[role]) for role in HOTEL_BUILTIN_ROLES
    ]
    for cr in CustomRole.objects.filter(property=property).order_by("name"):
        choices.append((f"c:{cr.pk}", cr.name))
    return choices


def _membership_role_key(membership: PropertyMembership) -> str:
    if membership.custom_role_id:
        return f"c:{membership.custom_role_id}"
    return membership.builtin_role or BuiltinRole.FRONTDESK


def _membership_status(membership: PropertyMembership) -> str:
    if membership.is_active:
        if (
            membership.invite_sent_at
            and membership.invite_accepted_at is None
        ):
            return "invited"
        return "active"
    if membership.invite_sent_at and membership.invite_accepted_at is None:
        return "invited"
    return "deactivated"


def _users_rows(property) -> list[dict]:
    qs = (
        PropertyMembership.objects.filter(property=property)
        .select_related("user", "custom_role")
        .order_by("-is_active", "user__display_name", "user__email")
    )
    rows = []
    for m in qs:
        rows.append(
            {
                "membership": m,
                "role_key": _membership_role_key(m),
                "status": _membership_status(m),
                "last_label": _last_active_label(m),
            }
        )
    return rows


def _last_active_label(membership: PropertyMembership) -> str:
    if membership.last_active_at:
        return membership.last_active_at.strftime("%d %b %Y · %H:%M")
    if (
        membership.invite_sent_at
        and membership.invite_accepted_at is None
    ):
        return f"Invited {membership.invite_sent_at.strftime('%d %b %Y')}"
    if membership.invite_accepted_at:
        return membership.invite_accepted_at.strftime("%d %b %Y")
    return "—"


def _client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


@require_GET
@property_permission(can_view_admin)
def administration_index(request):
    property = get_active_property(request)
    tab = _parse_tab(request.GET.get("tab", "users"))
    full_admin = can_admin(request, property)

    if tab in ADMIN_ONLY_TABS and not full_admin:
        return redirect(reverse("accounts:administration") + "?tab=users")

    ctx = _admin_shell(request, property)
    ctx["tab"] = tab
    ctx["full_admin"] = full_admin
    ctx["page_url"] = reverse("accounts:administration")
    ctx["admin_mods"] = ADMIN_MODS

    if full_admin:
        ctx["role_choices"] = _role_choices(property)

    if tab == "users":
        ctx["users_rows"] = _users_rows(property)
    elif tab == "roles":
        ctx["builtin_matrix"] = [
            (
                BUILTIN_ROLE_LABELS[role],
                role,
                BUILTIN_MATRIX_DISPLAY[role],
            )
            for role in HOTEL_BUILTIN_ROLES
        ]
        ctx["custom_roles"] = [
            {
                "role": cr,
                "row": custom_role_matrix_row(cr),
            }
            for cr in CustomRole.objects.filter(property=property).order_by(
                "name"
            )
        ]
    elif tab == "settings":
        settings, _ = ensure_property_settings(property)
        ctx["settings"] = settings
        ctx["property_obj"] = property
    elif tab == "audit":
        ctx.update(_audit_context(request, property))

    return render(request, "accounts/administration/index.html", ctx)


def _audit_context(request, property) -> dict:
    actor = (request.GET.get("actor") or "").strip()
    action = (request.GET.get("action") or "").strip()
    q = (request.GET.get("q") or "").strip()
    date_from = (request.GET.get("from") or "").strip()
    date_to = (request.GET.get("to") or "").strip()

    qs = AuditEvent.objects.filter(property=property)
    if actor:
        qs = qs.filter(
            Q(actor_name__icontains=actor)
            | Q(actor__display_name__icontains=actor)
            | Q(actor__email__icontains=actor)
        )
    if action:
        qs = qs.filter(action=action)
    if q:
        qs = qs.filter(
            Q(entity_id__icontains=q) | Q(entity_type__icontains=q)
        )
    if date_from:
        try:
            d = datetime.strptime(date_from, "%Y-%m-%d").date()
            qs = qs.filter(at__date__gte=d)
        except ValueError:
            pass
    if date_to:
        try:
            d = datetime.strptime(date_to, "%Y-%m-%d").date()
            qs = qs.filter(at__date__lte=d)
        except ValueError:
            pass

    events = list(qs.select_related("actor")[:200])
    actions = (
        AuditEvent.objects.filter(property=property)
        .values_list("action", flat=True)
        .distinct()
        .order_by("action")
    )
    actors = (
        AuditEvent.objects.filter(property=property)
        .exclude(actor_name="")
        .values_list("actor_name", flat=True)
        .distinct()
        .order_by("actor_name")
    )
    return {
        "audit_events": events,
        "audit_actions": actions,
        "audit_actors": actors,
        "audit_f": {
            "actor": actor,
            "action": action,
            "q": q,
            "from": date_from,
            "to": date_to,
        },
    }


@require_POST
@property_permission(can_admin)
def administration_invite(request):
    property = get_active_property(request)
    is_active = request.POST.get("is_active") == "1"
    try:
        invite_user(
            request,
            property,
            display_name=request.POST.get("display_name", ""),
            email=request.POST.get("email", ""),
            role_key=request.POST.get("role", BuiltinRole.FRONTDESK),
            password=request.POST.get("password", ""),
            is_active=is_active,
        )
        if is_active:
            messages.success(request, "User added and can sign in.")
        else:
            messages.success(
                request,
                "User added. They can activate from the join page when they sign in.",
            )
    except StaffServiceError as e:
        messages.error(request, str(e))
    return redirect(reverse("accounts:administration") + "?tab=users")


@require_POST
@property_permission(can_admin)
def administration_resend_invite(request, membership_id):
    property = get_active_property(request)
    try:
        resend_invite(request, property, membership_id)
        messages.success(request, "Invite sent again.")
    except StaffServiceError as e:
        messages.error(request, str(e))
    return redirect(reverse("accounts:administration") + "?tab=users")


@require_POST
@property_permission(can_admin)
def administration_change_role(request, membership_id):
    property = get_active_property(request)
    actor_membership = get_membership(request, property)
    try:
        change_user_role(
            request,
            property,
            membership_id,
            request.POST.get("role", ""),
            actor_membership=actor_membership,
        )
        messages.success(request, "Role updated.")
    except StaffServiceError as e:
        messages.error(request, str(e))
    return redirect(reverse("accounts:administration") + "?tab=users")


@require_POST
@property_permission(can_admin)
def administration_toggle_active(request, membership_id):
    property = get_active_property(request)
    actor_membership = get_membership(request, property)
    try:
        toggle_user_active(
            request,
            property,
            membership_id,
            actor_membership=actor_membership,
        )
        messages.success(request, "User status updated.")
    except StaffServiceError as e:
        messages.error(request, str(e))
    return redirect(reverse("accounts:administration") + "?tab=users")


@require_POST
@property_permission(can_admin)
def administration_create_role(request):
    property = get_active_property(request)
    code_to_module = {
        "M1": ModuleCode.RESERVATIONS,
        "M2": ModuleCode.STAY,
        "M3": ModuleCode.ROOMS,
        "M4": ModuleCode.DASHBOARD,
        "M5": ModuleCode.ANALYTICS,
        "M6": ModuleCode.STOCK,
        "M7": ModuleCode.PURCHASES,
        "M8": ModuleCode.REPORTS,
        "M9": ModuleCode.ADMIN,
        "M10": ModuleCode.GUESTS,
        "M11": ModuleCode.MAINTENANCE,
        "M12": ModuleCode.EXPENSES,
        "M13": ModuleCode.PNL,
        "M14": ModuleCode.ROOM_BOARD,
        "M17": ModuleCode.DAY_CLOSE,
        "M18": ModuleCode.CASH,
    }
    levels = {}
    for code, _label in ADMIN_MODS:
        mc = code_to_module[code]
        levels[mc] = (request.POST.get(f"mod_{code}") or "").strip()

    try:
        create_custom_role(
            request,
            property,
            request.POST.get("name", ""),
            levels,
        )
        messages.success(request, "Role created.")
    except StaffServiceError as e:
        messages.error(request, str(e))
    return redirect(reverse("accounts:administration") + "?tab=roles")


@require_POST
@property_permission(can_admin)
def administration_save_settings(request):
    property = get_active_property(request)
    settings, _ = ensure_property_settings(property)

    name = (request.POST.get("name") or "").strip()
    address = request.POST.get("address", "")
    vat_raw = (request.POST.get("vat_rate") or "").strip()
    day_close = request.POST.get("day_close_time") or ""
    flash_recipients = request.POST.get("flash_recipients", "")
    flash_time = request.POST.get("flash_time") or ""
    flash_language = request.POST.get("flash_language") or settings.flash_language
    flash_exceptions = request.POST.get("flash_include_exceptions") == "on"
    hk_inspection = request.POST.get("housekeeping_inspection_enabled") == "on"

    if name:
        property.name = name
    property.address = address
    property.save(update_fields=["name", "address"])

    try:
        settings.vat_rate = Decimal(vat_raw) if vat_raw else settings.vat_rate
    except (InvalidOperation, ValueError):
        messages.error(request, "VAT rate must be a number.")
        return redirect(reverse("accounts:administration") + "?tab=settings")

    if day_close:
        try:
            settings.day_close_time = datetime.strptime(
                day_close, "%H:%M"
            ).time()
        except ValueError:
            pass
    if flash_time:
        try:
            settings.flash_time = datetime.strptime(flash_time, "%H:%M").time()
        except ValueError:
            pass

    settings.flash_recipients = flash_recipients
    if flash_language in dict(PropertySettings.FlashLanguage.choices):
        settings.flash_language = flash_language
    settings.flash_include_exceptions = flash_exceptions
    settings.housekeeping_inspection_enabled = hk_inspection
    settings.save()

    record_event(
        property,
        "Settings saved",
        "Property",
        property.slug,
        user=request.user,
        reason="Property settings in Administration",
        ip_address=_client_ip(request),
    )
    messages.success(request, "Settings saved.")
    return redirect(reverse("accounts:administration") + "?tab=settings")