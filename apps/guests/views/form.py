from django import forms
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render, reverse

from apps.guests.models import Guest, GuestIdDocument, IdType
from apps.guests.services.permissions import can_manage_guests
from apps.reservations.views.mixins import PropertyShellMixin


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


class GuestIdDocumentForm(forms.ModelForm):
    class Meta:
        model = GuestIdDocument
        fields = ["file", "side", "id_type"]


def guest_form(request, pk=None):
    mixin = PropertyShellMixin()
    mixin.request = request
    mixin.active_nav_id = "guests"
    property = mixin.get_property()
    if not can_manage_guests(request, property):
        return HttpResponseForbidden()

    if pk:
        guest = get_object_or_404(Guest, pk=pk, property=property)
        title = "Edit guest"
    else:
        guest = None
        title = "New guest profile"

    if request.method == "POST":
        form = GuestForm(request.POST, instance=guest)
        if form.is_valid():
            guest = form.save(commit=False)
            if not guest.pk:
                guest.property = property
            guest.save()

            # Handle ID document uploads (front/back)
            for side in ("front", "back"):
                uploaded = request.FILES.get(f"id_doc_{side}")
                if uploaded:
                    GuestIdDocument.objects.update_or_create(
                        guest=guest,
                        side=side,
                        defaults={
                            "file": uploaded,
                            "id_type": form.cleaned_data.get("id_type") or IdType.NID,
                            "uploaded_by": request.user if request.user.is_authenticated else None,
                        },
                    )
            return HttpResponseRedirect(reverse("guests:detail", kwargs={"pk": guest.pk}))
    else:
        form = GuestForm(instance=guest)

    existing_docs = (
        guest.id_documents.all() if guest else GuestIdDocument.objects.none()
    )

    ctx = mixin.get_shell_context(title)
    ctx["page_subtitle"] = "Create a guest profile" if not guest else f"Edit {guest.name}"
    ctx["form"] = form
    ctx["guest"] = guest
    ctx["is_create"] = guest is None
    ctx["existing_docs"] = existing_docs
    return render(request, "guests/guest_form.html", ctx)
