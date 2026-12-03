from django.urls import path

from apps.finance import expense_views

urlpatterns = [
    path("", expense_views.expenses_index, name="expenses"),
    path("panel/", expense_views.expense_panel, name="expense_panel"),
    path("create/", expense_views.expense_create, name="expense_create"),
    path("<int:pk>/pay/", expense_views.expense_pay, name="expense_pay"),
    path("<int:pk>/void/", expense_views.expense_void, name="expense_void"),
    path("<int:pk>/update/", expense_views.expense_update, name="expense_update"),
]