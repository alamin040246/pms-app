from django.contrib import admin

from apps.audit.models import AuditEvent, SupportSession


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ('at', 'action', 'entity_type', 'entity_id', 'property')
    list_filter = ('action', 'property')
    readonly_fields = (
        'property',
        'at',
        'actor',
        'actor_name',
        'action',
        'entity_type',
        'entity_id',
        'before_value',
        'after_value',
        'reason',
        'ip_address',
        'support_session',
    )


admin.site.register(SupportSession)