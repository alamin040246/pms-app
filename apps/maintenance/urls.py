from django.urls import path

from apps.maintenance.views import ticket_create, tickets_list

app_name = "maintenance"

urlpatterns = [
    path("", tickets_list, name="tickets_list"),
    path("add/", ticket_create, name="ticket_create"),
]
