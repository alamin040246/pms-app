from django.utils import timezone

from apps.audit.models import AuditEvent


def record_event(
    property,
    action,
    entity_type,
    entity_id,
    *,
    user=None,
    actor_name='',
    before_value='',
    after_value='',
    reason='',
    ip_address='',
    support_session=None,
):
    AuditEvent.objects.create(
        property=property,
        at=timezone.now(),
        actor=user,
        actor_name=actor_name or (user.display_name if user else ''),
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_value=before_value,
        after_value=after_value,
        reason=reason,
        ip_address=ip_address,
        support_session=support_session,
    )