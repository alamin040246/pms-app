from django.contrib import admin

from apps.guests.models import Guest, GuestIdDocument, GuestNote, GuestPreference


class GuestPreferenceInline(admin.TabularInline):
    model = GuestPreference
    extra = 0


class GuestNoteInline(admin.TabularInline):
    model = GuestNote
    extra = 0


@admin.register(Guest)
class GuestAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'property', 'company')
    search_fields = ('name', 'phone', 'email')
    inlines = [GuestPreferenceInline, GuestNoteInline]


admin.site.register(GuestIdDocument)