from django.db import models


class SupportSession(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='support_sessions',
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    platform_agent_name = models.CharField(max_length=200)
    reason = models.TextField()
    audit_entries_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-started_at']


class AuditEvent(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='audit_events',
    )
    at = models.DateTimeField()
    actor = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_actions',
    )
    actor_name = models.CharField(
        max_length=200,
        blank=True,
        help_text='Denormalized when actor is system/day-close',
    )
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100)
    entity_id = models.CharField(max_length=100)
    before_value = models.TextField(blank=True)
    after_value = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    ip_address = models.CharField(max_length=64, blank=True)
    support_session = models.ForeignKey(
        SupportSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_events',
    )

    class Meta:
        ordering = ['-at']
        indexes = [
            models.Index(fields=['property', 'at']),
            models.Index(fields=['property', 'action']),
        ]

    def __str__(self):
        return f'{self.action} · {self.entity_type} {self.entity_id}'