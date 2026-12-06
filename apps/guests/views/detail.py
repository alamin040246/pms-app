from django.http import HttpResponseRedirect
from django.shortcuts import reverse
from django.views.decorators.http import require_GET

from apps.accounts.decorators import property_permission
from apps.guests.services.permissions import can_manage_guests


@require_GET
@property_permission(can_manage_guests)
def guest_detail(request, pk: int):
    return HttpResponseRedirect(f"{reverse('guests:list')}?guest={pk}")