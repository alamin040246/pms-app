"""Builtin role presets and membership flag application (prototype ROLES.can / MATRIX)."""

from apps.accounts.models import (
    BuiltinRole,
    CustomRole,
    ModuleAccessLevel,
    ModuleCode,
    ModulePermission,
    PropertyMembership,
)

FLAG_FIELDS = (
    "can_book",
    "can_edit_reservation",
    "can_manage_rooms",
    "can_rate_override",
    "can_discount",
    "can_refund",
    "can_purchase_approve",
    "can_inv_edit",
    "can_reveal_id",
    "can_merge_guests",
    "can_admin",
    "can_guest_edit",
    "can_report",
    "can_fix",
    "can_spend",
    "can_room_board",
)

BUILTIN_FLAG_PRESETS: dict[str, dict[str, bool]] = {
    BuiltinRole.ADMIN: {
        "can_book": True,
        "can_edit_reservation": True,
        "can_manage_rooms": True,
        "can_rate_override": True,
        "can_discount": True,
        "can_refund": True,
        "can_purchase_approve": True,
        "can_inv_edit": True,
        "can_reveal_id": True,
        "can_merge_guests": True,
        "can_admin": True,
        "can_guest_edit": True,
        "can_report": True,
        "can_fix": True,
        "can_spend": True,
        "can_room_board": True,
    },
    BuiltinRole.MANAGER: {
        "can_book": True,
        "can_edit_reservation": True,
        "can_manage_rooms": True,
        "can_rate_override": True,
        "can_discount": True,
        "can_refund": True,
        "can_purchase_approve": True,
        "can_inv_edit": True,
        "can_reveal_id": True,
        "can_merge_guests": True,
        "can_admin": False,
        "can_guest_edit": True,
        "can_report": True,
        "can_fix": True,
        "can_spend": True,
        "can_room_board": True,
    },
    BuiltinRole.FRONTDESK: {
        "can_book": True,
        "can_edit_reservation": True,
        "can_manage_rooms": False,
        "can_rate_override": False,
        "can_discount": False,
        "can_refund": False,
        "can_purchase_approve": False,
        "can_inv_edit": False,
        "can_reveal_id": False,
        "can_merge_guests": False,
        "can_admin": False,
        "can_guest_edit": True,
        "can_report": True,
        "can_fix": False,
        "can_spend": False,
        "can_room_board": True,
    },
    BuiltinRole.HOUSEKEEPING: {
        "can_book": False,
        "can_edit_reservation": False,
        "can_manage_rooms": False,
        "can_rate_override": False,
        "can_discount": False,
        "can_refund": False,
        "can_purchase_approve": False,
        "can_inv_edit": False,
        "can_reveal_id": False,
        "can_merge_guests": False,
        "can_admin": False,
        "can_guest_edit": False,
        "can_report": True,
        "can_fix": False,
        "can_spend": False,
        "can_room_board": True,
    },
}

# Display matrix (prototype MODS / MATRIX labels)
ADMIN_MODS = [
    ("M1", "Reservations"),
    ("M2", "Stay"),
    ("M3", "Rooms"),
    ("M4", "Dashboard"),
    ("M5", "Analytics"),
    ("M6", "Stock"),
    ("M7", "Purchases"),
    ("M8", "Reports"),
    ("M9", "Admin"),
    ("M10", "Guests"),
    ("M11", "Maintenance"),
    ("M12", "Expenses"),
    ("M13", "Profit & loss"),
    ("M14", "Room board"),
    ("M17", "Day close"),
    ("M18", "Cash"),
]

BUILTIN_MATRIX_DISPLAY = {
    BuiltinRole.ADMIN: ["Full"] * len(ADMIN_MODS),
    BuiltinRole.MANAGER: [
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "View users",
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "Full",
        "All shifts",
    ],
    BuiltinRole.FRONTDESK: [
        "Create / Edit",
        "Full",
        "View",
        "Operational tiles",
        "—",
        "—",
        "—",
        "Operational only",
        "—",
        "Create / Edit",
        "Create tickets",
        "—",
        "—",
        "Full",
        "Morning check",
        "Own shift",
    ],
    BuiltinRole.HOUSEKEEPING: ["—"] * len(ADMIN_MODS),
}
BUILTIN_MATRIX_DISPLAY[BuiltinRole.HOUSEKEEPING][10] = "Create tickets"
BUILTIN_MATRIX_DISPLAY[BuiltinRole.HOUSEKEEPING][13] = "Full"

BUILTIN_ROLE_LABELS = {
    BuiltinRole.ADMIN: "Admin",
    BuiltinRole.MANAGER: "Manager",
    BuiltinRole.FRONTDESK: "Front Desk",
    BuiltinRole.HOUSEKEEPING: "Housekeeping",
}

HOTEL_BUILTIN_ROLES = (
    BuiltinRole.ADMIN,
    BuiltinRole.MANAGER,
    BuiltinRole.FRONTDESK,
    BuiltinRole.HOUSEKEEPING,
)


def _all_flags_false() -> dict[str, bool]:
    return {f: False for f in FLAG_FIELDS}


def membership_is_admin_capable(membership: PropertyMembership) -> bool:
    if not membership.is_active:
        return False
    if membership.can_admin:
        return True
    if membership.custom_role_id:
        return False
    return membership.builtin_role == BuiltinRole.ADMIN


def count_active_admin_capable(property) -> int:
    return sum(
        1
        for m in PropertyMembership.objects.filter(property=property, is_active=True)
        if membership_is_admin_capable(m)
    )


def would_remove_last_admin(property, target: PropertyMembership, *, new_role_key: str | None = None) -> bool:
    """True if demoting/deactivating target would leave zero admin-capable members."""
    if not membership_is_admin_capable(target):
        return False
    if count_active_admin_capable(property) > 1:
        return False
    if new_role_key:
        if new_role_key.startswith("c:"):
            return True
        preset = BUILTIN_FLAG_PRESETS.get(new_role_key, {})
        if not preset.get("can_admin") and new_role_key != BuiltinRole.ADMIN:
            return True
    return True


def apply_builtin_role(membership: PropertyMembership, role: str) -> None:
    if role not in BUILTIN_FLAG_PRESETS:
        raise ValueError(f"Unknown builtin role: {role}")
    membership.builtin_role = role
    membership.custom_role = None
    preset = BUILTIN_FLAG_PRESETS[role]
    for field in FLAG_FIELDS:
        setattr(membership, field, preset[field])


def _level_grants(level: str) -> bool:
    return level not in (
        ModuleAccessLevel.NONE,
        "",
    ) and level != ModuleAccessLevel.VIEW


def _flags_from_module_permissions(custom_role: CustomRole) -> dict[str, bool]:
    flags = _all_flags_false()
    perms = {
        p.module_code: p.level
        for p in ModulePermission.objects.filter(custom_role=custom_role)
    }

    def has(code: str, *grant_levels: str) -> bool:
        level = perms.get(code, ModuleAccessLevel.NONE)
        if level in grant_levels:
            return True
        if ModuleAccessLevel.FULL in grant_levels and level == ModuleAccessLevel.FULL:
            return True
        return _level_grants(level) and ModuleAccessLevel.FULL in grant_levels

    if _level_grants(perms.get(ModuleCode.RESERVATIONS, "")):
        flags["can_book"] = True
        if perms.get(ModuleCode.RESERVATIONS) in (
            ModuleAccessLevel.FULL,
            ModuleAccessLevel.CREATE_EDIT,
        ):
            flags["can_edit_reservation"] = True
    if _level_grants(perms.get(ModuleCode.STAY, "")):
        flags["can_book"] = True
    if perms.get(ModuleCode.ROOMS) == ModuleAccessLevel.FULL:
        flags["can_manage_rooms"] = True
    elif _level_grants(perms.get(ModuleCode.ROOMS, "")):
        flags["can_book"] = True
    if _level_grants(perms.get(ModuleCode.DASHBOARD, "")):
        flags["can_book"] = True
    if _level_grants(perms.get(ModuleCode.ANALYTICS, "")):
        flags["can_report"] = True
    if perms.get(ModuleCode.STOCK) == ModuleAccessLevel.FULL:
        flags["can_inv_edit"] = True
    if perms.get(ModuleCode.PURCHASES) == ModuleAccessLevel.FULL:
        flags["can_purchase_approve"] = True
    if _level_grants(perms.get(ModuleCode.REPORTS, "")):
        flags["can_report"] = True
    admin_level = perms.get(ModuleCode.ADMIN, "")
    if admin_level == ModuleAccessLevel.FULL:
        flags["can_admin"] = True
    elif admin_level == ModuleAccessLevel.VIEW_USERS:
        pass
    if perms.get(ModuleCode.GUESTS) in (
        ModuleAccessLevel.FULL,
        ModuleAccessLevel.CREATE_EDIT,
    ):
        flags["can_guest_edit"] = True
    if _level_grants(perms.get(ModuleCode.MAINTENANCE, "")):
        flags["can_fix"] = True
    if perms.get(ModuleCode.EXPENSES) == ModuleAccessLevel.FULL:
        flags["can_spend"] = True
    if perms.get(ModuleCode.PNL) == ModuleAccessLevel.FULL:
        flags["can_report"] = True
        flags["can_spend"] = True
    if perms.get(ModuleCode.ROOM_BOARD) == ModuleAccessLevel.FULL:
        flags["can_room_board"] = True
    if _level_grants(perms.get(ModuleCode.CASH, "")):
        flags["can_book"] = True

    return flags


def apply_custom_role(membership: PropertyMembership, custom_role: CustomRole) -> None:
    if custom_role.property_id != membership.property_id:
        raise ValueError("Custom role belongs to another property.")
    membership.builtin_role = ""
    membership.custom_role = custom_role
    flags = _flags_from_module_permissions(custom_role)
    for field in FLAG_FIELDS:
        setattr(membership, field, flags[field])


def custom_role_matrix_row(custom_role: CustomRole) -> list[str]:
    perms = {
        p.module_code: p.level
        for p in ModulePermission.objects.filter(custom_role=custom_role)
    }
    module_codes = [
        ModuleCode.RESERVATIONS,
        ModuleCode.STAY,
        ModuleCode.ROOMS,
        ModuleCode.DASHBOARD,
        ModuleCode.ANALYTICS,
        ModuleCode.STOCK,
        ModuleCode.PURCHASES,
        ModuleCode.REPORTS,
        ModuleCode.ADMIN,
        ModuleCode.GUESTS,
        ModuleCode.MAINTENANCE,
        ModuleCode.EXPENSES,
        ModuleCode.PNL,
        ModuleCode.ROOM_BOARD,
        ModuleCode.DAY_CLOSE,
        ModuleCode.CASH,
    ]
    label_for_level = {
        ModuleAccessLevel.FULL: "Full",
        ModuleAccessLevel.VIEW: "View",
        ModuleAccessLevel.CREATE_EDIT: "Create / Edit",
        ModuleAccessLevel.VIEW_USERS: "View users",
        ModuleAccessLevel.OPERATIONAL: "Operational tiles",
        ModuleAccessLevel.OPERATIONAL_ONLY: "Operational only",
        ModuleAccessLevel.ALL_SHIFTS: "All shifts",
        ModuleAccessLevel.OWN_SHIFT: "Own shift",
        ModuleAccessLevel.MORNING_CHECK: "Morning check",
        ModuleAccessLevel.NONE: "—",
    }
    row = []
    for mc in module_codes:
        level = perms.get(mc, ModuleAccessLevel.NONE)
        if level in label_for_level:
            row.append(label_for_level[level])
        elif level:
            row.append(level.replace("_", " ").title())
        else:
            row.append("—")
    return row


def parse_role_key(role_key: str) -> tuple[str, int | None]:
    """Returns ('builtin', None) or ('custom', custom_role_id)."""
    if role_key.startswith("c:"):
        try:
            pk = int(role_key[2:])
        except ValueError as e:
            raise ValueError("Invalid custom role key.") from e
        return "custom", pk
    if role_key in BUILTIN_FLAG_PRESETS:
        return "builtin", role_key
    raise ValueError("Invalid role.")


def apply_role_key(membership: PropertyMembership, role_key: str) -> None:
    kind, value = parse_role_key(role_key)
    if kind == "builtin":
        apply_builtin_role(membership, value)
    else:
        custom_role = CustomRole.objects.get(pk=value, property=membership.property)
        apply_custom_role(membership, custom_role)