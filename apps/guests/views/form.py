from django import forms
from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, reverse
from django.urls import reverse as url_reverse
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import property_permission
from apps.guests.models import Guest, GuestIdDocument, IdType
from apps.guests.services.permissions import can_manage_guests
from apps.reservations.views.mixins import PropertyShellMixin

_INP_ATTRS = {"class": "inp"}


class GuestForm(forms.ModelForm):
    class Meta:
        model = Guest
        fields = [
            "name",
            "phone",
            "email",
            "nationality",
            "address",
            "id_type",
            "id_number",
            "company",
            "company_pays",
        ]
        widgets = {
            "name": forms.TextInput(attrs={**_INP_ATTRS, "autocomplete": "name"}),
            "phone": forms.TextInput(attrs={**_INP_ATTRS, "autocomplete": "tel"}),
            "email": forms.EmailInput(attrs={**_INP_ATTRS, "autocomplete": "email"}),
            "nationality": forms.TextInput(attrs=_INP_ATTRS),
            "address": forms.Textarea(attrs={**_INP_ATTRS, "rows": 2}),
            "id_type": forms.Select(attrs=_INP_ATTRS),
            "id_number": forms.TextInput(attrs=_INP_ATTRS),
            "company": forms.TextInput(attrs=_INP_ATTRS),
            "company_pays": forms.Select(attrs=_INP_ATTRS),
        }


class GuestIdDocumentForm(forms.ModelForm):
    class Meta:
        model = GuestIdDocument
        fields = ["file", "side", "id_type"]


def form_sheet_context(property, pk=None):
    if pk:
        guest = get_object_or_404(
            Guest, pk=pk, property=property, merged_into__isnull=True
        )
    else:
        guest = None
    form = GuestForm(instance=guest)
    existing_docs = guest.id_documents.all() if guest else GuestIdDocument.objects.none()
    return {
        "form": form,
        "guest": guest,
        "is_create": guest is None,
        "existing_docs": existing_docs,
        "post_url": (
            url_reverse("guests:create")
            if guest is None
            else url_reverse("guests:edit", kwargs={"pk": guest.pk})
        ),
    }


def _save_guest_form(request, property, guest, form):
    instance = form.save(commit=False)
    if not instance.pk:
        instance.property = property
    instance.save()

    for side in ("front", "back"):
        uploaded = request.FILES.get(f"id_doc_{side}")
        if uploaded:
            GuestIdDocument.objects.update_or_create(
                guest=instance,
                side=side,
                defaults={
                    "file": uploaded,
                    "id_type": form.cleaned_data.get("id_type") or IdType.NID,
                    "uploaded_by": request.user if request.user.is_authenticated else None,
                },
            )
    return instance


@property_permission(can_manage_guests)
@require_http_methods(["GET", "POST"])
def guest_form(request, pk=None):
    mixin = PropertyShellMixin()
    mixin.request = request
    property = mixin.get_property()

    if request.method == "GET":
        if pk:
            return HttpResponseRedirect(f"{reverse('guests:list')}?guest={pk}&mode=edit")
        return HttpResponseRedirect(f"{reverse('guests:list')}?mode=create")

    if pk:
        guest = get_object_or_404(Guest, pk=pk, property=property)
        created = False
    else:
        guest = None
        created = True

    form = GuestForm(request.POST, request.FILES, instance=guest)
    if form.is_valid():
        guest = _save_guest_form(request, property, guest, form)
        if created:
            messages.success(request, f"{guest.name} — guest profile created.")
        else:
            messages.success(request, f"{guest.name} — profile updated.")
        return HttpResponseRedirect(
            f"{reverse('guests:list')}?guest={guest.pk}&saved=1"
        )

    # Invalid POST — reopen form sheet (full page fallback via list + mode)
    if pk:
        return HttpResponseRedirect(f"{reverse('guests:list')}?guest={pk}&mode=edit")
    return HttpResponseRedirect(f"{reverse('guests:list')}?mode=create")