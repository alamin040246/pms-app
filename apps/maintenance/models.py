from django.db import models


class TicketPriority(models.TextChoices):
    NORMAL = 'normal', 'Normal'
    URGENT = 'urgent', 'Urgent'


class MaintenanceTicket(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='maintenance_tickets',
    )
    number = models.CharField(max_length=20)
    room = models.ForeignKey(
        'inventory.Room',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='maintenance_tickets',
    )
    area = models.CharField(max_length=200, blank=True)
    item = models.CharField(max_length=200)
    problem = models.TextField()
    priority = models.CharField(
        max_length=20,
        choices=TicketPriority.choices,
        default=TicketPriority.NORMAL,
    )
    reported_at = models.DateTimeField()
    reported_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets_reported',
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets_closed',
    )
    note = models.TextField(blank=True)
    is_open = models.BooleanField(default=True)

    class Meta:
        unique_together = [('property', 'number')]

    def __str__(self):
        return self.number


class TicketHistory(models.Model):
    ticket = models.ForeignKey(
        MaintenanceTicket,
        on_delete=models.CASCADE,
        related_name='history',
    )
    at = models.DateTimeField()
    actor = models.CharField(max_length=200)
    text = models.TextField()

    class Meta:
        ordering = ['at']
        verbose_name_plural = 'ticket histories'