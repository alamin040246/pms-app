from apps.inventory.views.room_board import (
    room_board,
    room_board_action,
    room_board_panel,
    room_board_sheet,
    room_board_toggle_inspection,
)
from apps.inventory.views.room_charges import room_charges
from apps.inventory.views.room_types import room_types
from apps.inventory.views.rooms_list import room_create, rooms_list

__all__ = [
    "rooms_list",
    "room_create",
    "room_types",
    "room_charges",
    "room_board",
    "room_board_panel",
    "room_board_sheet",
    "room_board_action",
    "room_board_toggle_inspection",
]