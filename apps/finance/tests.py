from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import BuiltinRole, PropertyMembership, User
from apps.accounts.views.nav import build_nav
from apps.finance.models import Expense, ExpenseCategory
from apps.finance.services.pnl import compute_pnl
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
from apps.stock.models import (
    Purchase,
    PurchaseLine,
    StockItem,
    StockItemType,
    StockMovement,
    StockMovementType,
    StockUnit,
    Supplier,
)


class PnlServiceTests(TestCase):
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
        self.res = Reservation.objects.create(
            property=self.prop,
            code="BK-001",
            guest=self.guest,
            room_type=self.rt,
            room=self.room,
            check_in=self.today,
            check_out=self.today + timedelta(days=2),
            status=ReservationStatus.CHECKED_IN,
            base_rate=Decimal("10000"),
            nightly_rate=Decimal("10000"),
        )
        self.folio = Folio.objects.create(reservation=self.res)

    def _line(self, amount, *, night=None, line_type=FolioLineType.ROOM_CHARGE):
        posted = timezone.make_aware(datetime.combine(night or self.today, time.min))
        FolioLine.objects.create(
            folio=self.folio,
            line_type=line_type,
            description="Room",
            amount=amount,
            posted_at=posted,
            night_date=night or self.today,
        )

    def test_room_income_and_vat(self):
        self._line(Decimal("11500"))
        start = self.today
        end = self.today
        snap = compute_pnl(self.prop, start, end)
        self.assertEqual(snap.inc["room"], Decimal("11500"))
        self.assertEqual(snap.gross, Decimal("11500"))
        expected_vat = Decimal("11500") - Decimal("11500") / Decimal("1.15")
        self.assertAlmostEqual(float(snap.vat), float(expected_vat), places=2)

    def test_expense_counts_purchase_does_not(self):
        Expense.objects.create(
            property=self.prop,
            number="EXP-001",
            category=ExpenseCategory.UTIL,
            date=self.today,
            description="Electric",
            amount=Decimal("500"),
        )
        supplier = Supplier.objects.create(property=self.prop, name="Sup")
        item = StockItem.objects.create(
            property=self.prop,
            item_type=StockItemType.AMENITY,
            name="Soap",
            unit=StockUnit.PCS,
        )
        purchase = Purchase.objects.create(
            property=self.prop,
            number="PO-001",
            supplier=supplier,
            order_date=self.today,
        )
        PurchaseLine.objects.create(
            purchase=purchase,
            stock_item=item,
            qty_ordered=Decimal("10"),
            unit_cost=Decimal("20"),
        )
        StockMovement.objects.create(
            stock_item=item,
            movement_type=StockMovementType.USAGE,
            quantity=Decimal("-2"),
            at=timezone.now(),
        )
        snap = compute_pnl(self.prop, self.today, self.today)
        self.assertEqual(snap.exp_cost, Decimal("500"))
        self.assertEqual(snap.stock_cost, Decimal("40"))
        self.assertEqual(snap.cost, Decimal("540"))


class PnlViewTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(name="Hotel Shapla", slug="hotel-shapla")
        PropertySettings.objects.create(property=self.prop)
        self.user = User.objects.create_user(email="mgr@shapla.test", password="pw")
        self.client = Client()

    def test_requires_report_permission(self):
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            builtin_role=BuiltinRole.HOUSEKEEPING,
            can_room_board=True,
            can_report=False,
        )
        self.client.force_login(self.user)
        resp = self.client.get(reverse("finance:pnl"))
        self.assertEqual(resp.status_code, 403)

        membership = self.user.property_memberships.get(property=self.prop)
        membership.can_report = True
        membership.save(update_fields=["can_report"])
        resp = self.client.get(reverse("finance:pnl"))
        self.assertEqual(resp.status_code, 200)

    def test_nav_links_to_pnl(self):
        from django.test import RequestFactory

        from apps.accounts.services.membership import admin_membership_defaults

        rf = RequestFactory()
        request = rf.get("/")
        request.user = self.user
        PropertyMembership.objects.create(
            property=self.prop,
            user=self.user,
            **admin_membership_defaults(),
        )
        nav = build_nav(request, self.prop, "pnl")
        pnl_item = next(i for i in nav if i.get("label") == "Profit & loss")
        self.assertEqual(pnl_item["url"], reverse("finance:pnl"))