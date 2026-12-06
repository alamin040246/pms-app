from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.accounts.services.membership import admin_membership_defaults
from apps.guests.models import Guest
from apps.inventory.models import Floor, Room, RoomType
from apps.properties.models import Property, PropertySettings
from apps.reservations.models import (
    Folio,
    FolioLine,
    FolioLineType,
    Reservation,
    ReservationStatus,
)


class ReportsAccessTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        PropertySettings.objects.create(property=self.prop, vat_rate=Decimal("15"))
        self.floor = Floor.objects.create(
            property=self.prop, code="1", name="1st", level=1, sort_order=1
        )
        self.rt = RoomType.objects.create(
            property=self.prop, code="STD", name="Standard", base_rate=Decimal("10000")
        )
        self.room = Room.objects.create(
            property=self.prop, room_type=self.rt, floor=self.floor, number="101"
        )
        self.guest = Guest.objects.create(property=self.prop, name="Test Guest")
        self.desk_user = User.objects.create_user(
            email="desk@shapla.test", password="pw", display_name="Desk"
        )
        self.mgr_user = User.objects.create_user(
            email="mgr@shapla.test", password="pw", display_name="Manager"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.desk_user,
            builtin_role=BuiltinRole.FRONTDESK,
            can_book=True,
            can_report=True,
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.mgr_user,
            **admin_membership_defaults(),
        )
        self.res = Reservation.objects.create(
            property=self.prop,
            code="BK-001",
            guest=self.guest,
            room_type=self.rt,
            room=self.room,
            check_in=self.today,
            check_out=self.today + timedelta(days=2),
            status=ReservationStatus.CONFIRMED,
            base_rate=Decimal("10000"),
            nightly_rate=Decimal("10000"),
        )
        Folio.objects.create(reservation=self.res)
        self.client = Client()

    def test_desk_sees_index_and_arrivals_not_management(self):
        self.client.force_login(self.desk_user)
        resp = self.client.get(reverse("reports:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Weekly and monthly")
        self.assertContains(resp, "Arrivals list")

        resp = self.client.get(reverse("reports:detail", kwargs={"report_id": "arrivals"}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Test Guest")

        resp = self.client.get(reverse("reports:detail", kwargs={"report_id": "occdate"}))
        self.assertEqual(resp.status_code, 403)

    def test_manager_sees_flash_and_management_report(self):
        self.client.force_login(self.mgr_user)
        resp = self.client.get(reverse("reports:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Daily flash report")
        self.assertContains(resp, "Weekly and monthly")

        resp = self.client.get(reverse("reports:detail", kwargs={"report_id": "occdate"}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Occupancy")

    def test_arrivals_csv_has_header(self):
        self.client.force_login(self.desk_user)
        resp = self.client.get(
            reverse("reports:detail", kwargs={"report_id": "arrivals"})
            + "?format=csv"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "text/csv; charset=utf-8")
        body = resp.content.decode("utf-8")
        self.assertIn("Guest", body.splitlines()[0])

    def test_payin_report_with_payment(self):
        folio = self.res.folio
        posted = timezone.make_aware(datetime.combine(self.today, time(12, 0)))
        FolioLine.objects.create(
            folio=folio,
            line_type=FolioLineType.PAYMENT,
            description="Cash",
            amount=Decimal("5000"),
            posted_at=posted,
            payment_method="Cash",
        )
        self.client.force_login(self.mgr_user)
        resp = self.client.get(reverse("reports:detail", kwargs={"report_id": "payin"}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "BK-001")
        self.assertContains(resp, "Test Guest")