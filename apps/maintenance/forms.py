from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.inventory.models import Room
from apps.maintenance.models import MaintenanceTicket


class MaintenanceTicketCreateForm(forms.ModelForm):
    class Meta:
        model = MaintenanceTicket
        fields = ("number", "room", "area", "item", "problem", "priority")
        widgets = {
            "number": forms.TextInput(
                attrs={"class": "inp", "placeholder": "e.g. TK-101", "autocomplete": "off"}
            ),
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

    def clean_number(self):
        number = self.cleaned_data["number"].strip()
        if not number:
            raise ValidationError("Enter a ticket number.")
        if self.property and MaintenanceTicket.objects.filter(
            property=self.property, number=number
        ).exists():
            raise ValidationError(f"Ticket {number} already exists.")
        return number

    def save(self, commit=True, property=None, reported_by=None):
        ticket = super().save(commit=False)
        if property:
            ticket.property = property
        if reported_by is not None:
            ticket.reported_by = reported_by
        if not ticket.reported_at:
            ticket.reported_at = timezone.now()
        if commit:
            ticket.save()
        return ticket
