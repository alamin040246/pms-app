from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.inventory.models import Floor
from apps.properties.models import Property


class AccessControlTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        self.user = User.objects.create_user(
            email="desk@shapla.test", password="secret", display_name="Front Desk"
        )
        self.client = Client()

    def test_home_redirects_anonymous_to_login(self):
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp.url)

    def test_home_redirects_to_join_when_property_unstaffed(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:join_property"), resp.url)

    def test_bootstrap_membership_then_home(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("accounts:join_property"),
            {"action": "bootstrap"},
            follow=False,
        )
        self.assertEqual(resp.status_code, 302)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 200)

    def test_bootstrap_seeds_default_floors_through_level_4(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("accounts:join_property"),
            {"action": "bootstrap"},
        )
        codes = list(
            Floor.objects.filter(property=self.prop)
            .order_by("sort_order", "code")
            .values_list("code", flat=True)
        )
        self.assertEqual(codes, ["G", "1", "2", "3", "4"])

    def test_home_redirects_to_join_when_property_staffed_no_invite(self):
        other = User.objects.create_user(email="boss@shapla.test", password="pw")
        PropertyMembership.objects.create(
            property=self.prop,
            user=other,
            builtin_role=BuiltinRole.ADMIN,
            is_active=True,
            can_book=True,
        )
        self.client.force_login(self.user)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:join_property"), resp.url)
        join = self.client.get(reverse("accounts:join_property"))
        self.assertEqual(join.status_code, 200)
        self.assertContains(join, "Ask an administrator")

    def test_activate_inactive_membership_then_home(self):
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            builtin_role=BuiltinRole.FRONTDESK,
            is_active=False,
            can_book=True,
        )
        self.client.force_login(self.user)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("state=activate", resp.url)
        resp = self.client.post(
            reverse("accounts:join_property"),
            {"action": "activate"},
        )
        self.assertEqual(resp.status_code, 302)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(
            PropertyMembership.objects.filter(
                property=self.prop, user=self.user, is_active=True
            ).exists()
        )

    def test_home_ok_with_operational_membership(self):
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            builtin_role=BuiltinRole.FRONTDESK,
            can_book=True,
        )
        self.client.force_login(self.user)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 200)

    def test_analytics_requires_report_permission(self):
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            builtin_role=BuiltinRole.HOUSEKEEPING,
            can_room_board=True,
            can_report=False,
        )
        self.client.force_login(self.user)
        resp = self.client.get(reverse("analytics:index"))
        self.assertEqual(resp.status_code, 403)

        membership = self.user.property_memberships.get(property=self.prop)
        membership.can_report = True
        membership.save(update_fields=["can_report"])
        resp = self.client.get(reverse("analytics:index"))
        self.assertEqual(resp.status_code, 200)

    def test_reservations_grid_requires_login(self):
        resp = self.client.get(reverse("reservations:grid"))
        self.assertEqual(resp.status_code, 302)