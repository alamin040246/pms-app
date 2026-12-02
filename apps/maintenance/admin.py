from django.contrib import admin

from apps.maintenance.models import MaintenanceTicket, TicketHistory


class TicketHistoryInline(admin.TabularInline):
    model = TicketHistory
    extra = 0


@admin.register(MaintenanceTicket)
class MaintenanceTicketAdmin(admin.ModelAdmin):
    list_display = ('number', 'room', 'item', 'priority', 'is_open')
    inlines = [TicketHistoryInline]