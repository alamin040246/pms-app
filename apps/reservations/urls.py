from django.urls import path

from apps.reservations.views import (
    booking_availability,
    booking_create,
    booking_guest_search,
    check_in,
    check_out,
    payment_modal,
    record_payment,
    reservation_grid,
    reservation_grid_timeline,
    reservation_sheet,
    stay_management,
    stay_panel,
)

app_name = "reservations"

urlpatterns = [
    path("", reservation_grid, name="grid"),
    path("stay/", stay_management, name="stay"),
    path("stay/panel/", stay_panel, name="stay_panel"),
    path("grid/timeline/", reservation_grid_timeline, name="grid_timeline"),
    path("booking/availability/", booking_availability, name="booking_availability"),
    path("booking/guests/", booking_guest_search, name="booking_guest_search"),
    path("booking/create/", booking_create, name="booking_create"),
    path("sheet/<int:pk>/", reservation_sheet, name="sheet"),
    path("sheet/<int:pk>/payment/", record_payment, name="record_payment"),
    path("sheet/<int:pk>/payment/modal/", payment_modal, name="payment_modal"),
    path("sheet/<int:pk>/check-in/", check_in, name="check_in"),
    path("sheet/<int:pk>/check-out/", check_out, name="check_out"),
]