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

    def test_home_redirects_housekeeping_to_board(self):
        hk = User.objects.create_user(
            email="hk2@shapla.test", password="secret", display_name="HK"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=hk,
            builtin_role=BuiltinRole.HOUSEKEEPING,
            can_room_board=True,
        )
        self.client.force_login(hk)
        resp = self.client.get(reverse("accounts:home"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("board:index"))

    def test_login_redirects_housekeeping_to_board(self):
        hk = User.objects.create_user(
            email="hklogin@shapla.test", password="secret", display_name="HK"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=hk,
            builtin_role=BuiltinRole.HOUSEKEEPING,
            can_room_board=True,
        )
        resp = self.client.post(
            reverse("accounts:login"),
            {"username": "hklogin@shapla.test", "password": "secret"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("board:index"))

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


class AdministrationAccessTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        self.admin = User.objects.create_user(
            email="admin@shapla.test", password="secret", display_name="Admin User"
        )
        self.manager = User.objects.create_user(
            email="mgr@shapla.test", password="secret", display_name="Manager User"
        )
        self.desk = User.objects.create_user(
            email="desk@shapla.test", password="secret", display_name="Desk User"
        )
        from apps.accounts.services.membership import admin_membership_defaults
        from apps.accounts.services.roles import apply_builtin_role

        self.admin_membership = PropertyMembership.objects.create(
            property=self.prop,
            user=self.admin,
            **admin_membership_defaults(),
        )
        mgr = PropertyMembership.objects.create(
            property=self.prop,
            user=self.manager,
            is_active=True,
        )
        apply_builtin_role(mgr, BuiltinRole.MANAGER)
        mgr.save()

        self.desk_membership = PropertyMembership.objects.create(
            property=self.prop,
            user=self.desk,
            builtin_role=BuiltinRole.FRONTDESK,
            is_active=True,
            can_book=True,
        )
        self.client = Client()

    def test_frontdesk_forbidden_on_administration(self):
        self.client.force_login(self.desk)
        resp = self.client.get(reverse("accounts:administration"))
        self.assertEqual(resp.status_code, 403)

    def test_manager_sees_users_only(self):
        self.client.force_login(self.manager)
        resp = self.client.get(reverse("accounts:administration"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Property settings")
        resp = self.client.get(reverse("accounts:administration") + "?tab=settings")
        self.assertRedirects(resp, reverse("accounts:administration") + "?tab=users")

    def test_manager_cannot_invite(self):
        self.client.force_login(self.manager)
        resp = self.client.post(
            reverse("accounts:administration_invite"),
            {
                "display_name": "New Person",
                "email": "new@shapla.test",
                "role": BuiltinRole.FRONTDESK,
            },
        )
        self.assertEqual(resp.status_code, 403)

    def test_admin_invite_and_activate_flow(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("accounts:administration_invite"),
            {
                "display_name": "Invited User",
                "email": "invited@shapla.test",
                "role": BuiltinRole.FRONTDESK,
            },
        )
        self.assertEqual(resp.status_code, 302)
        invitee = User.objects.get(email="invited@shapla.test")
        membership = PropertyMembership.objects.get(
            property=self.prop, user=invitee
        )
        self.assertFalse(membership.is_active)
        self.assertTrue(membership.can_book)

        invitee_client = Client()
        invitee_client.force_login(invitee)
        resp = invitee_client.post(
            reverse("accounts:join_property"),
            {"action": "activate"},
        )
        self.assertEqual(resp.status_code, 302)
        membership.refresh_from_db()
        self.assertTrue(membership.is_active)

    def test_admin_invite_active_with_password(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("accounts:administration_invite"),
            {
                "display_name": "Active User",
                "email": "active@shapla.test",
                "role": BuiltinRole.FRONTDESK,
                "password": "longenough1",
                "is_active": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(email="active@shapla.test")
        self.assertTrue(user.check_password("longenough1"))
        membership = PropertyMembership.objects.get(
            property=self.prop, user=user
        )
        self.assertTrue(membership.is_active)
        self.assertIsNotNone(membership.invite_accepted_at)

        login_ok = self.client.login(email="active@shapla.test", password="longenough1")
        self.assertTrue(login_ok)

    def test_admin_invite_active_without_password_rejected(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("accounts:administration_invite"),
            {
                "display_name": "No Pass",
                "email": "nopass@shapla.test",
                "role": BuiltinRole.FRONTDESK,
                "is_active": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(User.objects.filter(email="nopass@shapla.test").exists())

    def test_admin_save_settings_creates_audit(self):
        from apps.audit.models import AuditEvent
        from apps.properties.services.setup import ensure_property_settings

        ensure_property_settings(self.prop)
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("accounts:administration_save_settings"),
            {
                "name": "Shapla Updated",
                "address": "Dhaka",
                "vat_rate": "15",
                "day_close_time": "02:00",
                "flash_time": "07:00",
                "flash_recipients": "owner@example.com",
                "flash_language": "en",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.name, "Shapla Updated")
        self.assertTrue(
            AuditEvent.objects.filter(
                property=self.prop, action="Settings saved"
            ).exists()
        )

    def test_cannot_deactivate_last_admin(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse(
                "accounts:administration_toggle_active",
                args=[self.admin_membership.pk],
            ),
        )
        self.assertEqual(resp.status_code, 302)
        self.admin_membership.refresh_from_db()
        self.assertTrue(self.admin_membership.is_active)

    def test_nav_hides_admin_for_frontdesk(self):
        from django.test import RequestFactory

        from apps.accounts.views.nav import build_nav

        rf = RequestFactory()
        request = rf.get("/")
        request.user = self.desk
        nav = build_nav(request, self.prop, "dashboard")
        labels = [i.get("label") for i in nav if "label" in i]
        self.assertNotIn("Administration", labels)

    def test_nav_hides_stores_for_frontdesk_without_inv_flag(self):
        from django.test import RequestFactory

        from apps.accounts.services.roles import apply_builtin_role
        from apps.accounts.views.nav import build_nav

        apply_builtin_role(self.desk_membership, BuiltinRole.FRONTDESK)
        self.desk_membership.save()

        rf = RequestFactory()
        request = rf.get("/")
        request.user = self.desk
        labels = [i["label"] for i in build_nav(request, self.prop, "dashboard") if "label" in i]
        self.assertNotIn("Items", labels)
        self.assertNotIn("Purchases", labels)
        self.assertFalse(self.desk_membership.can_inv_edit)

    def test_nav_shows_admin_for_manager(self):
        from django.test import RequestFactory

        from apps.accounts.views.nav import build_nav

        rf = RequestFactory()
        request = rf.get("/")
        request.user = self.manager
        nav = build_nav(request, self.prop, "dashboard")
        labels = [i.get("label") for i in nav if "label" in i]
        self.assertIn("Administration", labels)

    def test_nav_housekeeping_minimal_modules(self):
        from django.test import RequestFactory

        from apps.accounts.services.roles import apply_builtin_role
        from apps.accounts.views.nav import build_nav

        hk = User.objects.create_user(
            email="hk@shapla.test", password="secret", display_name="HK"
        )
        m = PropertyMembership.objects.create(
            property=self.prop, user=hk, is_active=True
        )
        apply_builtin_role(m, BuiltinRole.HOUSEKEEPING)
        m.save()

        rf = RequestFactory()
        request = rf.get("/")
        request.user = hk
        labels = [
            i["label"] for i in build_nav(request, self.prop, "board") if "label" in i
        ]
        self.assertEqual(labels, ["Room board", "Maintenance"])
        self.assertNotIn("Dashboard", labels)
        self.assertNotIn("Expenses", labels)