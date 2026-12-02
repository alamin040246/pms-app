from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.guests.models import Guest
from apps.properties.models import Property


class GuestProfileTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        self.user = User.objects.create_user(
            email="desk@shapla.test", password="pw", display_name="Front Desk"
        )
        self.client = Client()
        self.client.force_login(self.user)

    def _member(self, **flags):
        defaults = {"can_guest_edit": False}
        defaults.update(flags)
        return PropertyMembership.objects.create(
            property=self.prop, user=self.user, builtin_role=BuiltinRole.ADMIN, **defaults
        )

    def test_list_requires_guest_edit_permission(self):
        self._member(can_guest_edit=False)
        resp = self.client.get(reverse("guests:list"))
        self.assertEqual(resp.status_code, 403)

    def test_list_shows_guests_for_active_property(self):
        self._member(can_guest_edit=True)
        Guest.objects.create(
            property=self.prop,
            name="Ayesha Khan",
            phone="+8801711000001",
            email="a@test.com",
            id_type="NID",
            id_number="123",
        )
        Guest.objects.create(
            property=self.prop, name="Rahim Ali", phone="+8801711000002", company="Acme"
        )
        resp = self.client.get(reverse("guests:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ayesha Khan")
        self.assertContains(resp, "Rahim Ali")
        self.assertContains(resp, "Acme")
        self.assertContains(resp, "+8801711000001")

    def test_list_search_filters_by_name(self):
        self._member(can_guest_edit=True)
        Guest.objects.create(property=self.prop, name="Unique Guest", phone="111")
        Guest.objects.create(property=self.prop, name="Other Guest", phone="222")
        resp = self.client.get(reverse("guests:list") + "?q=Unique")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Unique Guest")
        self.assertNotContains(resp, "Other Guest")

    def test_detail_shows_guest_info(self):
        self._member(can_guest_edit=True)
        guest = Guest.objects.create(
            property=self.prop,
            name="Ayesha Khan",
            phone="+8801711000001",
            id_type="Passport",
            id_number="PP123",
        )
        resp = self.client.get(reverse("guests:detail", kwargs={"pk": guest.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ayesha Khan")
        self.assertContains(resp, "Passport")
        self.assertContains(resp, "PP123")

    def test_create_guest(self):
        self._member(can_guest_edit=True)
        resp = self.client.get(reverse("guests:create"))
        self.assertEqual(resp.status_code, 200)
        resp = self.client.post(
            reverse("guests:create"),
            {
                "name": "New Guest",
                "phone": "2",
                "email": "n@test.com",
                "nationality": "BD",
                "address": "Dhaka",
                "id_type": "NID",
                "id_number": "9",
                "company": "",
                "company_pays": "none",
            },
        )
        self.assertEqual(resp.status_code, 302)
        new = Guest.objects.get(name="New Guest")
        self.assertEqual(new.property, self.prop)
        self.assertEqual(new.email, "n@test.com")

    def test_edit_guest(self):
        self._member(can_guest_edit=True)
        guest = Guest.objects.create(property=self.prop, name="Ayesha Khan", phone="1")
        resp = self.client.post(
            reverse("guests:edit", kwargs={"pk": guest.pk}),
            {
                "name": "Ayesha Updated",
                "phone": "1",
                "email": "",
                "nationality": "",
                "address": "",
                "id_type": "NID",
                "id_number": "",
                "company": "",
                "company_pays": "none",
            },
        )
        self.assertEqual(resp.status_code, 302)
        guest.refresh_from_db()
        self.assertEqual(guest.name, "Ayesha Updated")
