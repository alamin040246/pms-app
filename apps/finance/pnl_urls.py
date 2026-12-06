from django.urls import path

from apps.finance import pnl_views

urlpatterns = [
    path("", pnl_views.pnl_index, name="pnl"),
]