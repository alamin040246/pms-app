from django.contrib import admin

from apps.properties.models import Property, PropertySettings


class PropertySettingsInline(admin.StackedInline):
    model = PropertySettings
    can_delete = False


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'city', 'is_active')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [PropertySettingsInline]