from django.urls import path

from apps.inventory import views

app_name = "inventory"

urlpatterns = [
    path("", views.rooms_list, name="rooms_list"),
    path("room/add/", views.room_create, name="room_create"),
    path("types/", views.room_types, name="room_types"),
    path("charges/", views.room_charges, name="room_charges"),
]