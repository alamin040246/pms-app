from django.contrib import admin

from apps.stock.models import (
    Purchase,
    PurchaseLine,
    PurchaseRefund,
    StockItem,
    StockMovement,
    Supplier,
)


class PurchaseLineInline(admin.TabularInline):
    model = PurchaseLine
    extra = 0


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    inlines = [PurchaseLineInline]


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'property')


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'item_type', 'qty_on_hand', 'property')


admin.site.register(PurchaseRefund)
admin.site.register(StockMovement)