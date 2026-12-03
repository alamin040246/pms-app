from django import forms
from django.core.exceptions import ValidationError

from apps.inventory.models import ChargeCatalog, Floor, Room, RoomType
from apps.inventory.services.room_status import room_busy


class RoomCreateForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ("number", "room_type", "floor")
        widgets = {
            "number": forms.TextInput(
                attrs={"class": "inp", "placeholder": "e.g. 601"}
            ),
            "room_type": forms.Select(attrs={"class": "inp"}),
            "floor": forms.Select(attrs={"class": "inp"}),
        }

    def __init__(self, *args, property=None, **kwargs):
        self.property = property
        super().__init__(*args, **kwargs)
        if property:
            self.fields["room_type"].queryset = RoomType.objects.filter(
                property=property, is_hall=False
            ).order_by("sort_order", "name")
            self.fields["floor"].queryset = Floor.objects.filter(
                property=property
            ).order_by("sort_order", "code")

    def clean_number(self):
        number = self.cleaned_data["number"].strip()
        if not number:
            raise ValidationError("Enter a room number.")
        if self.property and Room.objects.filter(
            property=self.property, number=number
        ).exists():
            raise ValidationError(f"Room {number} already exists.")
        return number

    def save(self, commit=True):
        room = super().save(commit=False)
        room.property = self.property
        if commit:
            room.save()
        return room


class RoomUpdateForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ("room_type", "floor")

    def __init__(self, *args, property=None, **kwargs):
        self.property = property
        super().__init__(*args, **kwargs)
        if property:
            self.fields["room_type"].queryset = RoomType.objects.filter(
                property=property
            ).order_by("sort_order", "name")
            self.fields["floor"].queryset = Floor.objects.filter(
                property=property
            ).order_by("sort_order", "code")

    def clean_room_type(self):
        new_type = self.cleaned_data["room_type"]
        if self.instance.pk and self.instance.room_type_id != new_type.id:
            if room_busy(self.instance):
                raise ValidationError(
                    "This room has a current or future booking, so its type can't change now."
                )
        return new_type


class RoomTypeCreateForm(forms.ModelForm):
    class Meta:
        model = RoomType
        fields = ("name", "max_occupancy", "base_rate", "description")
        widgets = {
            "name": forms.TextInput(attrs={"class": "inp"}),
            "max_occupancy": forms.NumberInput(attrs={"class": "inp num-inp", "min": 1}),
            "base_rate": forms.NumberInput(
                attrs={"class": "inp num-inp", "step": "any", "inputmode": "decimal"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "inp",
                    "rows": 2,
                    "placeholder": "e.g. Two single beds, garden view, 24 m²",
                }
            ),
        }

    def __init__(self, *args, property=None, **kwargs):
        self.property = property
        super().__init__(*args, **kwargs)
        self.fields["name"].widget.attrs["placeholder"] = "e.g. Premier Twin"
        self.fields["base_rate"].widget.attrs.update(
            {"step": "any", "inputmode": "decimal", "class": "inp num-inp"}
        )

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise ValidationError("Name the room type.")
        qs = RoomType.objects.filter(property=self.property, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Another room type already has that name.")
        return name

    def clean_base_rate(self):
        rate = self.cleaned_data["base_rate"]
        if rate is None or rate <= 0:
            raise ValidationError("Enter the base rate.")
        return rate

    def save(self, commit=True):
        rt = super().save(commit=False)
        rt.property = self.property
        if not rt.pk and not (rt.code or "").strip():
            n = RoomType.objects.filter(property=self.property).count() + 1
            code = f"T{n}"
            while RoomType.objects.filter(property=self.property, code=code).exists():
                n += 1
                code = f"T{n}"
            rt.code = code
        if commit:
            rt.save()
        return rt


class RoomTypeEditForm(forms.ModelForm):
    rate_reason = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Winter rate card", "class": "inp"}
        ),
        label="Reason for rate change",
    )

    class Meta:
        model = RoomType
        fields = ("name", "max_occupancy", "description")
        widgets = {
            "name": forms.TextInput(attrs={"class": "inp"}),
            "max_occupancy": forms.NumberInput(
                attrs={"class": "inp num-inp", "min": 1}
            ),
            "description": forms.Textarea(attrs={"rows": 2, "class": "inp"}),
        }

    def __init__(self, *args, property=None, **kwargs):
        self.property = property
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise ValidationError("Name the room type.")
        qs = RoomType.objects.filter(property=self.property, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Another room type already has that name.")
        return name


class RoomTypeRateForm(forms.Form):
    base_rate = forms.DecimalField(
        min_value=1,
        decimal_places=2,
        max_digits=12,
        widget=forms.NumberInput(
            attrs={"class": "inp num-inp", "step": "any", "inputmode": "decimal"}
        ),
    )
    reason = forms.CharField(
        max_length=500,
        widget=forms.TextInput(attrs={"class": "inp", "placeholder": "e.g. Winter rate card"}),
        label="Reason",
    )


class ChargeCatalogPriceForm(forms.ModelForm):
    reason = forms.CharField(
        max_length=500,
        required=False,
        widget=forms.TextInput(attrs={"class": "inp", "placeholder": "e.g. New laundry rates"}),
    )

    class Meta:
        model = ChargeCatalog
        fields = ("default_price",)

    def clean_default_price(self):
        price = self.cleaned_data["default_price"]
        if price is not None and price <= 0:
            raise ValidationError("Enter a price above zero, or leave it blank.")
        return price