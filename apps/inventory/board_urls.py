from django.urls import path

from apps.inventory.views.room_board import (
    room_board,
    room_board_action,
    room_board_panel,
    room_board_sheet,
    room_board_toggle_inspection,
)

app_name = "board"

urlpatterns = [
    path("", room_board, name="index"),
    path("panel/", room_board_panel, name="panel"),
    path("inspection/", room_board_toggle_inspection, name="toggle_inspection"),
    path("room/<int:pk>/sheet/", room_board_sheet, name="room_sheet"),
    path("room/<int:pk>/action/", room_board_action, name="room_action"),
]
