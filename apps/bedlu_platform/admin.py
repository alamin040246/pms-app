from django.contrib import admin

from apps.bedlu_platform.models import (
    Client,
    ClientInvoice,
    ClientNote,
    PlatformSupportVisit,
    PlatformTeamMember,
)


@admin.register(PlatformTeamMember)
class PlatformTeamMemberAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'role', 'is_active')


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'monthly_price', 'property')


admin.site.register(ClientInvoice)
admin.site.register(ClientNote)
admin.site.register(PlatformSupportVisit)