from django.urls import path

from apps.guests.views.detail import guest_detail
from apps.guests.views.form import guest_form
from apps.guests.views.list import guest_list

app_name = "guests"

urlpatterns = [
    path("", guest_list, name="list"),
    path("create/", guest_form, name="create"),
    path("<int:pk>/", guest_detail, name="detail"),
    path("<int:pk>/edit/", guest_form, name="edit"),
]
