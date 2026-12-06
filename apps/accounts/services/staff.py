"""Staff invite, role change, and deactivation for a property."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import (
    CustomRole,
    ModuleAccessLevel,
    ModuleCode,
    ModulePermission,
    PropertyMembership,
)
from apps.accounts.services.roles import (
    apply_role_key,
    membership_is_admin_capable,
    parse_role_key,
    would_remove_last_admin,
)
from apps.audit.utils import record_event

User = get_user_model()


class StaffServiceError(Exception):
    pass


def _actor_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _role_label(membership: PropertyMembership) -> str:
    if membership.custom_role_id:
        return membership.custom_role.name
    return membership.get_builtin_role_display() or "—"


MIN_PASSWORD_LEN = 8


def invite_user(
    request,
    property,
    *,
    display_name: str,
    email: str,
    role_key: str,
    password: str = "",
    is_active: bool = False,
) -> PropertyMembership:
    email = User.objects.normalize_email(email.strip())
    name = display_name.strip()
    password = (password or "").strip()
    if not name or "@" not in email:
        raise StaffServiceError("Enter a name and a valid email.")

    if is_active:
        if len(password) < MIN_PASSWORD_LEN:
            raise StaffServiceError(
                f"Set a password of at least {MIN_PASSWORD_LEN} characters for an active user."
            )
    elif password and len(password) < MIN_PASSWORD_LEN:
        raise StaffServiceError(
            f"Password must be at least {MIN_PASSWORD_LEN} characters."
        )

    existing = PropertyMembership.objects.filter(
        property=property, user__email__iexact=email
    ).select_related("user").first()
    if existing and existing.is_active:
        raise StaffServiceError("This person already has an active account here.")
    if existing and not existing.is_active and existing.invite_sent_at:
        raise StaffServiceError(
            "They already have a pending invite. Resend instead."
        )

    with transaction.atomic():
        user, created = User.objects.get_or_create(
            email=email,
            defaults={"display_name": name},
        )
        user_updates: list[str] = []
        if not created and name and not user.display_name:
            user.display_name = name
            user_updates.append("display_name")
        if password:
            user.set_password(password)
            user_updates.append("password")
        if user_updates:
            user.save(update_fields=list(set(user_updates)))

        if existing:
            membership = existing
        else:
            membership = PropertyMembership(property=property, user=user)

        apply_role_key(membership, role_key)
        if is_active:
            membership.is_active = True
            membership.invite_accepted_at = timezone.now()
            membership.invite_sent_at = None
        else:
            membership.is_active = False
            membership.invite_sent_at = timezone.now()
            membership.invite_accepted_at = None
        membership.save()

    action = "User created" if is_active else "Invite"
    record_event(
        property,
        action,
        "User",
        user.display_name or email,
        user=request.user,
        after_value=email,
        reason="Created in Administration" if is_active else "Invited from Administration",
        ip_address=_actor_ip(request),
    )
    return membership


def resend_invite(request, property, membership_id: int) -> PropertyMembership:
    membership = PropertyMembership.objects.select_related("user").get(
        pk=membership_id, property=property
    )
    if membership.is_active:
        raise StaffServiceError("User is already active.")
    if not membership.invite_sent_at:
        raise StaffServiceError("No pending invite for this user.")
    membership.invite_sent_at = timezone.now()
    membership.save(update_fields=["invite_sent_at"])
    u = membership.user
    record_event(
        property,
        "Invite resent",
        "User",
        u.display_name or u.email,
        user=request.user,
        after_value=u.email,
        reason="Resent from Administration",
        ip_address=_actor_ip(request),
    )
    return membership


def change_user_role(
    request,
    property,
    membership_id: int,
    role_key: str,
    *,
    actor_membership: PropertyMembership,
) -> PropertyMembership:
    membership = PropertyMembership.objects.select_related(
        "user", "custom_role"
    ).get(pk=membership_id, property=property)

    if membership.user_id == request.user.id:
        raise StaffServiceError("You cannot change your own role.")

    if would_remove_last_admin(property, membership, new_role_key=role_key):
        raise StaffServiceError("Cannot remove the last administrator.")

    before = _role_label(membership)
    apply_role_key(membership, role_key)
    membership.save()

    u = membership.user
    record_event(
        property,
        "Role change",
        "User",
        u.display_name or u.email,
        user=request.user,
        before_value=before,
        after_value=_role_label(membership),
        reason="Changed in Administration",
        ip_address=_actor_ip(request),
    )
    return membership


def toggle_user_active(
    request,
    property,
    membership_id: int,
    *,
    actor_membership: PropertyMembership,
) -> PropertyMembership:
    membership = PropertyMembership.objects.select_related("user").get(
        pk=membership_id, property=property
    )

    if membership.user_id == request.user.id:
        raise StaffServiceError("You cannot deactivate yourself.")

    if membership.is_active:
        if membership_is_admin_capable(membership) and would_remove_last_admin(
            property, membership
        ):
            raise StaffServiceError("Cannot deactivate the last administrator.")
        membership.is_active = False
        action = "User deactivated"
        before, after = "Active", "Inactive"
    else:
        membership.is_active = True
        if membership.invite_accepted_at is None:
            membership.invite_accepted_at = timezone.now()
        action = "User reactivated"
        before, after = "Inactive", "Active"

    membership.save()
    u = membership.user
    record_event(
        property,
        action,
        "User",
        u.display_name or u.email,
        user=request.user,
        before_value=before,
        after_value=after,
        reason="Changed in Administration",
        ip_address=_actor_ip(request),
    )
    return membership


def create_custom_role(
    request,
    property,
    name: str,
    module_levels: dict[str, str],
) -> CustomRole:
    name = name.strip()
    if not name:
        raise StaffServiceError("Name the role.")

    if CustomRole.objects.filter(property=property, name__iexact=name).exists():
        raise StaffServiceError("A role with this name already exists.")

    valid_codes = {c.value for c in ModuleCode}
    valid_levels = {c.value for c in ModuleAccessLevel}

    with transaction.atomic():
        role = CustomRole.objects.create(property=property, name=name)
        for code, level in module_levels.items():
            if not level or level in ("—", "none"):
                continue
            if code not in valid_codes:
                continue
            if level not in valid_levels:
                continue
            ModulePermission.objects.create(
                custom_role=role,
                module_code=code,
                level=level,
            )

    record_event(
        property,
        "Role created",
        "Role",
        name,
        user=request.user,
        after_value="Created",
        reason="New custom bundle",
        ip_address=_actor_ip(request),
    )
    return role