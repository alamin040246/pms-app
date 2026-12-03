from django.urls import path

from apps.stock import views

app_name = "stock"

urlpatterns = [
    path("", views.stock_index, name="index"),
    path("items/", views.stock_items, name="items"),
    path("purchases/", views.stock_purchases, name="purchases"),
    path("suppliers/", views.stock_suppliers, name="suppliers"),
    path("amenities/", views.stock_amenities, name="amenities"),
    path("history/", views.stock_history, name="history"),
    path("panel/", views.stock_panel, name="panel"),
    path("items/create/", views.item_create, name="item_create"),
    path("items/<int:pk>/update/", views.item_update, name="item_update"),
    path("items/count/", views.item_count, name="item_count"),
    path("suppliers/create/", views.supplier_create, name="supplier_create"),
    path("suppliers/<int:pk>/update/", views.supplier_update, name="supplier_update"),
    path("purchases/create/", views.purchase_create, name="purchase_create"),
    path("purchases/<int:pk>/receive/", views.purchase_receive, name="purchase_receive"),
    path("purchases/<int:pk>/pay/", views.purchase_pay, name="purchase_pay"),
    path("kit/update/", views.kit_update, name="kit_update"),
]