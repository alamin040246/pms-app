from django.urls import path

from apps.guests.views.detail import guest_detail
from apps.guests.views.form import guest_form
from apps.guests.views.list import guest_list
from apps.guests.views.sheet import guest_form_sheet, guest_sheet

app_name = "guests"

urlpatterns = [
    path("", guest_list, name="list"),
    path("create/", guest_form, name="create"),
    path("sheet/form/", guest_form_sheet, name="sheet_form"),
    path("sheet/<int:pk>/", guest_sheet, name="sheet"),
    path("sheet/<int:pk>/edit/", guest_form_sheet, name="sheet_edit"),
    path("<int:pk>/", guest_detail, name="detail"),
    path("<int:pk>/edit/", guest_form, name="edit"),
]