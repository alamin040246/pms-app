from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from apps.analytics.services.periods import resolve_period
from apps.analytics.services.stats import PropertyAnalytics
from apps.guests.models import Guest
from apps.inventory.models import Floor, Room, RoomType
from apps.properties.models import Property
from apps.reservations.models import Reservation, ReservationStatus


class RangeStatTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Test Hotel", slug="test-hotel")
        self.floor = Floor.objects.create(property=self.prop, code="1", level=1)
        self.rt = RoomType.objects.create(
            property=self.prop,
            code="STD",
            name="Standard",
            base_rate=Decimal("5000"),
        )
        self.room = Room.objects.create(
            property=self.prop,
            floor=self.floor,
            room_type=self.rt,
            number="101",
        )
        self.guest = Guest.objects.create(property=self.prop, name="Test Guest")

    def test_range_stat_counts_reserved_night(self):
        ci = date(2026, 6, 10)
        co = ci + timedelta(days=1)
        Reservation.objects.create(
            property=self.prop,
            code="BK1",
            guest=self.guest,
            room_type=self.rt,
            room=self.room,
            check_in=ci,
            check_out=co,
            status=ReservationStatus.CONFIRMED,
            base_rate=Decimal("5000"),
            nightly_rate=Decimal("5000"),
        )
        analytics = PropertyAnalytics(
            self.prop, window_start=ci, window_end=co - timedelta(days=1)
        )
        stats = analytics.range_stat(ci, co - timedelta(days=1))
        self.assertEqual(stats.sold, 1)
        self.assertEqual(stats.rev, Decimal("5000"))
        self.assertEqual(stats.sellable, 1)
        self.assertAlmostEqual(stats.occ, 1.0)


class PeriodTests(TestCase):
    def test_month_period_starts_at_first_of_month(self):
        today = date(2026, 9, 15)
        period = resolve_period("month", today=today)
        self.assertEqual(period.start, date(2026, 9, 1))
        self.assertEqual(period.end, today)