from django import forms
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.inventory.models import Room
from apps.maintenance.models import MaintenanceTicket


def next_ticket_number(property) -> str:
    prefix = "MNT-"
    numbers = (
        MaintenanceTicket.objects.filter(property=property, number__startswith=prefix)
        .values_list("number", flat=True)
    )
    max_seq = 0
    for number in numbers:
        tail = number[len(prefix) :]
        try:
            max_seq = max(max_seq, int(tail))
        except ValueError:
            continue
    return f"{prefix}{max_seq + 1:03d}"


class MaintenanceTicketCreateForm(forms.ModelForm):
    class Meta:
        model = MaintenanceTicket
        fields = ("room", "area", "item", "problem", "priority")
        widgets = {
            "room": forms.Select(attrs={"class": "inp"}),
            "area": forms.TextInput(
                attrs={"class": "inp", "placeholder": "e.g. Lobby, Corridor"}
            ),
            "item": forms.TextInput(
                attrs={"class": "inp", "placeholder": "e.g. AC unit, door lock"}
            ),
            "problem": forms.Textarea(
                attrs={"class": "inp", "rows": 3, "placeholder": "Describe the issue…"}
            ),
            "priority": forms.Select(attrs={"class": "inp"}),
        }

    def __init__(self, *args, property=None, **kwargs):
        self.property = property
        super().__init__(*args, **kwargs)
        if property:
            self.fields["room"].queryset = Room.objects.filter(
                property=property
            ).order_by("number")
            self.fields["room"].empty_label = "Room (optional)"

    def save(self, commit=True, property=None, reported_by=None):
        prop = property or self.property
        ticket = super().save(commit=False)
        if prop:
            ticket.property = prop
        if reported_by is not None:
            ticket.reported_by = reported_by
        if not ticket.reported_at:
            ticket.reported_at = timezone.now()
        if not ticket.number:
            ticket.number = next_ticket_number(prop)
        if not commit:
            return ticket
        for attempt in range(5):
            try:
                with transaction.atomic():
                    ticket.save()
                return ticket
            except IntegrityError:
                if attempt == 4:
                    raise
                ticket.id = None
                ticket.number = next_ticket_number(prop)
        return ticket