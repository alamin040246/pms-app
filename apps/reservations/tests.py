from datetime import timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.inventory.models import Floor, HousekeepingState, HousekeepingStatus, Room, RoomType
from apps.inventory.services.room_board import back_in_service, set_out_of_service
from apps.properties.models import Property, PropertySettings


class ReservationGridOosTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        PropertySettings.objects.create(property=self.prop)
        self.floor = Floor.objects.create(
            property=self.prop, code="4", name="4th floor", level=4, sort_order=10
        )
        self.rt = RoomType.objects.create(
            property=self.prop, code="STD", name="Standard Twin", base_rate=Decimal("5500")
        )
        self.r401 = Room.objects.create(
            property=self.prop, room_type=self.rt, floor=self.floor, number="401"
        )
        self.r402 = Room.objects.create(
            property=self.prop, room_type=self.rt, floor=self.floor, number="402"
        )
        HousekeepingState.objects.create(room=self.r401, status=HousekeepingStatus.READY)
        HousekeepingState.objects.create(room=self.r402, status=HousekeepingStatus.TO_CLEAN)

        self.user = User.objects.create_user(
            email="desk@shapla.test", password="pw", display_name="Front Desk"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            builtin_role=BuiltinRole.ADMIN,
            can_manage_rooms=True,
            can_room_board=True,
            can_edit_reservation=True,
        )
        self.client = Client()
        self.client.force_login(self.user)

    def test_oos_date_range_shows_on_reservation_grid_and_clears(self):
        today = timezone.localdate()
        start = today + timedelta(days=1)
        end = today + timedelta(days=4)

        set_out_of_service(
            self.r401,
            reason="AC compressor check",
            start_date=start,
            end_date=end,
            user=self.user,
        )

        resp = self.client.get(reverse("reservations:grid"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Out of service")
        self.assertContains(resp, 'class="oos"')
        self.assertContains(resp, "Out of service: AC compressor check")

        # Bar spans 3 nights at 118px/day on default 7-day grid
        row_401 = next(
            row for row in resp.context["groups"][0].rows if row.room.pk == self.r401.pk
        )
        self.assertEqual(len(row_401.oos_bars), 1)
        bar = row_401.oos_bars[0]
        self.assertEqual(bar.start_date, start)
        self.assertEqual(bar.end_date, end)
        self.assertEqual(bar.left_px, int(1.5 * 118) + 1)
        self.assertEqual(bar.width_px, int(4.5 * 118) - bar.left_px - 1)

        # Outside window does not appear
        future_resp = self.client.get(
            reverse("reservations:grid_timeline"),
            {"start": (today + timedelta(days=10)).isoformat(), "span": 7},
        )
        self.assertEqual(future_resp.status_code, 200)
        self.assertNotContains(future_resp, 'class="oos"')

        # Clipping when OOS starts before grid_start
        clipped_resp = self.client.get(
            reverse("reservations:grid_timeline"),
            {"start": (start + timedelta(days=1)).isoformat(), "span": 7},
        )
        row_401_clipped = next(
            row
            for row in clipped_resp.context["groups"][0].rows
            if row.room.pk == self.r401.pk
        )
        self.assertEqual(len(row_401_clipped.oos_bars), 1)
        self.assertEqual(row_401_clipped.oos_bars[0].left_px, 1)

        # Back in service removes it from the grid
        back_in_service(self.r401, user=self.user)
        cleared_resp = self.client.get(reverse("reservations:grid_timeline"))
        self.assertNotContains(cleared_resp, 'class="oos"')
