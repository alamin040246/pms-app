from datetime import timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.guests.models import Guest
from apps.inventory.models import (
    Floor,
    HousekeepingLog,
    HousekeepingState,
    HousekeepingStatus,
    OutOfOrderPeriod,
    Room,
    RoomType,
)
from apps.properties.models import Property, PropertySettings
from apps.reservations.models import Reservation, ReservationStatus


class RoomBoardTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        self.settings = PropertySettings.objects.create(property=self.prop)
        self.floor4 = Floor.objects.create(
            property=self.prop, code="4", name="4th floor", level=4, sort_order=10
        )
        self.floor5 = Floor.objects.create(
            property=self.prop, code="5", name="5th floor", level=5, sort_order=20
        )
        self.rt_std = RoomType.objects.create(
            property=self.prop, code="STD", name="Standard Twin", base_rate=Decimal("5500")
        )
        self.rt_hall = RoomType.objects.create(
            property=self.prop,
            code="HALL",
            name="Event Hall",
            base_rate=Decimal("45000"),
            is_hall=True,
        )

        self.r401 = Room.objects.create(
            property=self.prop, room_type=self.rt_std, floor=self.floor4, number="401"
        )
        self.r402 = Room.objects.create(
            property=self.prop, room_type=self.rt_std, floor=self.floor4, number="402"
        )
        self.r403 = Room.objects.create(
            property=self.prop, room_type=self.rt_std, floor=self.floor4, number="403"
        )
        self.r404 = Room.objects.create(
            property=self.prop, room_type=self.rt_std, floor=self.floor4, number="404"
        )
        self.r501 = Room.objects.create(
            property=self.prop, room_type=self.rt_std, floor=self.floor5, number="501"
        )
        self.hall = Room.objects.create(
            property=self.prop, room_type=self.rt_hall, floor=self.floor4, number="HALL"
        )

        HousekeepingState.objects.create(room=self.r401, status=HousekeepingStatus.READY)
        HousekeepingState.objects.create(
            room=self.r402,
            status=HousekeepingStatus.TO_CLEAN,
            out_of_service_reason="Door lock battery low",
        )
        HousekeepingState.objects.create(
            room=self.r403, status=HousekeepingStatus.TO_CLEAN
        )
        HousekeepingState.objects.create(
            room=self.r404, status=HousekeepingStatus.TO_CLEAN, dnd=True
        )
        HousekeepingState.objects.create(
            room=self.r501, status=HousekeepingStatus.TO_CLEAN
        )

        today = timezone.localdate()
        OutOfOrderPeriod.objects.create(
            room=self.r403,
            start_date=today,
            reason="AC compressor replacement",
        )

        self.guest1 = Guest.objects.create(property=self.prop, name="Karim Hasan")
        self.guest2 = Guest.objects.create(property=self.prop, name="Nadia Rahman")

        Reservation.objects.create(
            property=self.prop,
            code="SH26001",
            guest=self.guest1,
            room_type=self.rt_std,
            room=self.r401,
            check_in=today - timedelta(days=1),
            check_out=today + timedelta(days=2),
            status=ReservationStatus.CHECKED_IN,
            base_rate=Decimal("5500"),
            nightly_rate=Decimal("5500"),
        )
        self.arr_res = Reservation.objects.create(
            property=self.prop,
            code="SH26002",
            guest=self.guest2,
            room_type=self.rt_std,
            room=self.r501,
            check_in=today,
            check_out=today + timedelta(days=2),
            status=ReservationStatus.CONFIRMED,
            base_rate=Decimal("5500"),
            nightly_rate=Decimal("5500"),
        )

        self.admin = User.objects.create_user(
            email="admin@shapla.test", password="pw", display_name="Ayesha Khan"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.admin,
            builtin_role=BuiltinRole.ADMIN,
            can_manage_rooms=True,
            can_room_board=True,
            can_edit_reservation=True,
        )

        self.hk_user = User.objects.create_user(
            email="hk@shapla.test", password="pw", display_name="Shefali Begum"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.hk_user,
            builtin_role=BuiltinRole.HOUSEKEEPING,
            can_manage_rooms=False,
            can_room_board=True,
            can_edit_reservation=False,
        )

        self.viewer = User.objects.create_user(
            email="viewer@shapla.test", password="pw", display_name="Viewer"
        )
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.viewer,
            builtin_role=BuiltinRole.FRONTDESK,
            can_manage_rooms=False,
            can_room_board=False,
            can_edit_reservation=False,
        )

        self.client = Client()
        self.client.force_login(self.admin)

    def test_sidebar_and_board_route_render(self):
        resp = self.client.get(reverse("board:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'href="/board/" class="on"')
        self.assertContains(resp, "All rooms")
        self.assertContains(resp, "To clean")
        self.assertContains(resp, "4th floor")
        self.assertContains(resp, "5th floor")
        self.assertContains(resp, "Out of service")
        self.assertContains(resp, "Out of order")
        self.assertContains(resp, "DND")
        self.assertContains(resp, "Mark ready")
        self.assertNotContains(resp, ">HALL<")
        # 5 non-hall rooms total; 3 non-OOO rooms not ready (402, 404, 501)
        self.assertEqual(resp.context["total_count"], 5)
        self.assertEqual(resp.context["to_clean_count"], 3)

    def test_clean_filter_sorts_by_cleaning_order(self):
        resp = self.client.get(reverse("board:index") + "?filter=clean")
        self.assertEqual(resp.status_code, 200)
        clean_numbers = [t["room"].number for t in resp.context["clean_tiles"]]
        # 501 has arrival today (rank 1), 402 is free (rank 2), 404 is DND (rank 9)
        self.assertEqual(clean_numbers, ["501", "402", "404"])

    def test_mark_ready_and_undo(self):
        url = reverse("board:room_action", kwargs={"pk": self.r501.pk})
        resp = self.client.post(
            url,
            {"action": "next", "source": "tile", "filter": "all"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp.status_code, 200)
        self.r501.housekeeping.refresh_from_db()
        self.assertEqual(self.r501.housekeeping.status, HousekeepingStatus.READY)
        self.assertTrue(
            HousekeepingLog.objects.filter(room=self.r501, message="Ready").exists()
        )

        # Undo restores to_clean
        resp_undo = self.client.post(
            url,
            {
                "action": "undo",
                "undo_status": HousekeepingStatus.TO_CLEAN,
                "source": "tile",
                "filter": "all",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp_undo.status_code, 200)
        self.r501.housekeeping.refresh_from_db()
        self.assertEqual(self.r501.housekeeping.status, HousekeepingStatus.TO_CLEAN)

    def test_inspection_step_flow_for_housekeeping_and_admin(self):
        # Enable inspection step as admin
        resp_ins = self.client.post(
            reverse("board:toggle_inspection"),
            {"filter": "all"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp_ins.status_code, 200)
        self.settings.refresh_from_db()
        self.assertTrue(self.settings.housekeeping_inspection_enabled)

        # Housekeeping user marks 501 -> Cleaned
        self.client.force_login(self.hk_user)
        url = reverse("board:room_action", kwargs={"pk": self.r501.pk})
        resp_clean = self.client.post(
            url,
            {"action": "next", "source": "tile", "filter": "all"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp_clean.status_code, 200)
        self.r501.housekeeping.refresh_from_db()
        self.assertEqual(self.r501.housekeeping.status, HousekeepingStatus.CLEANED)

        # Housekeeping user cannot mark Cleaned -> Ready while inspection is on
        resp_blocked = self.client.post(
            url,
            {"action": "next", "source": "tile", "filter": "all"},
            HTTP_HX_REQUEST="true",
        )
        self.assertIn("No status update available", resp_blocked["HX-Trigger"])

        # Admin marks Cleaned -> Ready
        self.client.force_login(self.admin)
        resp_ready = self.client.post(
            url,
            {"action": "next", "source": "tile", "filter": "all"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp_ready.status_code, 200)
        self.r501.housekeeping.refresh_from_db()
        self.assertEqual(self.r501.housekeeping.status, HousekeepingStatus.READY)

    def test_oos_dnd_priority_and_permissions(self):
        # Viewer without can_room_board gets 403
        self.client.force_login(self.viewer)
        resp_403 = self.client.post(
            reverse("board:room_action", kwargs={"pk": self.r501.pk}),
            {"action": "next"},
        )
        self.assertEqual(resp_403.status_code, 403)

        # Admin toggles priority + notify on 501, then marks ready -> clears both
        self.client.force_login(self.admin)
        url_501 = reverse("board:room_action", kwargs={"pk": self.r501.pk})
        self.client.post(url_501, {"action": "priority", "source": "sheet"})
        self.client.post(url_501, {"action": "notify", "source": "sheet"})
        self.r501.housekeeping.refresh_from_db()
        self.assertEqual(self.r501.housekeeping.priority_reservation_id, self.arr_res.pk)
        self.assertTrue(self.r501.housekeeping.notify_when_ready)

        resp_ready = self.client.post(
            url_501, {"action": "next", "source": "sheet"}, HTTP_HX_REQUEST="true"
        )
        self.assertIn("The desk has been told.", resp_ready["HX-Trigger"])
        self.r501.housekeeping.refresh_from_db()
        self.assertIsNone(self.r501.housekeeping.priority_reservation_id)
        self.assertFalse(self.r501.housekeeping.notify_when_ready)

        # OOS set & clear on 401 with explicit date range
        today = timezone.localdate()
        end_date = today + timedelta(days=3)
        url_401 = reverse("board:room_action", kwargs={"pk": self.r401.pk})
        self.client.post(
            url_401,
            {
                "action": "oos",
                "oos_reason": "Broken latch",
                "oos_start_date": today.isoformat(),
                "oos_end_date": end_date.isoformat(),
                "source": "sheet",
            },
            HTTP_HX_REQUEST="true",
        )
        self.r401.housekeeping.refresh_from_db()
        self.assertEqual(self.r401.housekeeping.out_of_service_reason, "Broken latch")
        self.assertEqual(self.r401.housekeeping.out_of_service_start, today)
        self.assertEqual(self.r401.housekeeping.out_of_service_end, end_date)

        self.client.post(
            url_401, {"action": "oos_end", "source": "sheet"}, HTTP_HX_REQUEST="true"
        )
        self.r401.housekeeping.refresh_from_db()
        self.assertEqual(self.r401.housekeeping.out_of_service_reason, "")
        self.assertIsNone(self.r401.housekeeping.out_of_service_start)
        self.assertIsNone(self.r401.housekeeping.out_of_service_end)
        self.assertEqual(self.r401.housekeeping.status, HousekeepingStatus.TO_CLEAN)

        # Invalid OOS date range (end <= start) keeps form open with error
        resp_bad = self.client.post(
            url_401,
            {
                "action": "oos",
                "oos_reason": "Paint touchup",
                "oos_start_date": today.isoformat(),
                "oos_end_date": today.isoformat(),
                "source": "sheet",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(resp_bad, "End date must be after start date.")
        self.r401.housekeeping.refresh_from_db()
        self.assertEqual(self.r401.housekeeping.out_of_service_reason, "")

        # Future scheduled OOS leaves room in service today and preserves READY on cancel
        self.r401.housekeeping.status = HousekeepingStatus.READY
        self.r401.housekeeping.save(update_fields=["status"])
        future_start = today + timedelta(days=4)
        future_end = today + timedelta(days=6)
        resp_sched = self.client.post(
            url_401,
            {
                "action": "oos",
                "oos_reason": "Deep clean",
                "oos_start_date": future_start.isoformat(),
                "oos_end_date": future_end.isoformat(),
                "source": "sheet",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(resp_sched, "Scheduled out of service")
        self.assertContains(resp_sched, "Cancel scheduled out of service")

        self.client.post(
            url_401, {"action": "oos_end", "source": "sheet"}, HTTP_HX_REQUEST="true"
        )
        self.r401.housekeeping.refresh_from_db()
        self.assertEqual(self.r401.housekeeping.out_of_service_reason, "")
        self.assertEqual(self.r401.housekeeping.status, HousekeepingStatus.READY)

        # DND toggle on 401
        self.client.post(
            url_401, {"action": "dnd", "source": "sheet"}, HTTP_HX_REQUEST="true"
        )
        self.r401.housekeeping.refresh_from_db()
        self.assertTrue(self.r401.housekeeping.dnd)
