from django.contrib import admin

from apps.reservations.models import (
    Folio,
    FolioLine,
    Reservation,
    ReservationEvent,
    ReservationKitUsage,
    ReservationNote,
    ReservationSegment,
    RoomMove,
)


class FolioLineInline(admin.TabularInline):
    model = FolioLine
    extra = 0


class FolioInline(admin.StackedInline):
    model = Folio
    can_delete = False
    show_change_link = True


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ('code', 'guest', 'room', 'check_in', 'check_out', 'status')
    list_filter = ('status', 'property')
    inlines = [FolioInline]


@admin.register(Folio)
class FolioAdmin(admin.ModelAdmin):
    inlines = [FolioLineInline]


admin.site.register(ReservationSegment)
admin.site.register(ReservationNote)
admin.site.register(ReservationEvent)
admin.site.register(RoomMove)
admin.site.register(ReservationKitUsage)