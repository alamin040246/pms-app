from django.contrib import admin

from apps.inventory.models import (
    ChargeCatalog,
    Floor,
    HousekeepingLog,
    HousekeepingState,
    OutOfOrderPeriod,
    Room,
    RoomType,
)


@admin.register(Floor)
class FloorAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'property', 'level', 'sort_order')
    list_filter = ('property',)


@admin.register(RoomType)
class RoomAdminType(admin.ModelAdmin):
    list_display = ('code', 'name', 'base_rate', 'property', 'is_hall')


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('number', 'room_type', 'floor', 'property')
    list_filter = ('property', 'floor', 'room_type')


admin.site.register(OutOfOrderPeriod)
admin.site.register(HousekeepingState)
admin.site.register(HousekeepingLog)
admin.site.register(ChargeCatalog)