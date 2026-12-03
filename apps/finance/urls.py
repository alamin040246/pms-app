from django.urls import path

from apps.finance import views

urlpatterns = [
    path("", views.cash_index, name="cash"),
    path("shift/open/", views.shift_open, name="shift_open"),
    path("shift/close/", views.shift_close, name="shift_close"),
    path("drop/", views.cash_drop, name="cash_drop"),
    path("panel/", views.cash_panel, name="cash_panel"),
]