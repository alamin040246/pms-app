from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_index, name="index"),
    path("<slug:report_id>/", views.report_detail, name="detail"),
]