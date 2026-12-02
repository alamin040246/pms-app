"""Audit signal hooks — call audit.utils.record_event from services/views."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.audit.utils import record_event


def connect_audit_signals():
    from apps.guests.models import Guest
    from apps.reservations.models import Reservation

    @receiver(post_save, sender=Reservation)
    def _audit_reservation_save(sender, instance, created, **kwargs):
        record_event(
            property=instance.property,
            action='Booking created' if created else 'Booking updated',
            entity_type='Reservation',
            entity_id=instance.code,
            after_value=instance.status,
        )

    @receiver(post_save, sender=Guest)
    def _audit_guest_save(sender, instance, created, **kwargs):
        if not created:
            return
        record_event(
            property=instance.property,
            action='Guest created',
            entity_type='Guest',
            entity_id=str(instance.pk),
            after_value=instance.name,
        )