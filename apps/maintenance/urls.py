from django.urls import path

from apps.maintenance.views import ticket_close, ticket_create, ticket_panel, tickets_list

app_name = "maintenance"

urlpatterns = [
    path("", tickets_list, name="tickets_list"),
    path("add/", ticket_create, name="ticket_create"),
    path("panel/", ticket_panel, name="ticket_panel"),
    path("<int:pk>/close/", ticket_close, name="ticket_close"),
]
