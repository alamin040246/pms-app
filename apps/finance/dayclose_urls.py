from django.urls import path

from apps.finance import dayclose_views

urlpatterns = [
    path("", dayclose_views.dayclose_index, name="dayclose"),
]
