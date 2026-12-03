from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q

from apps.inventory.models import OutOfOrderPeriod, Room, RoomType
from apps.inventory.services.room_status import business_today
from apps.reservations.models import Reservation, ReservationStatus

ACTIVE_STATUSES = (
    ReservationStatus.CONFIRMED,
    ReservationStatus.CHECKED_IN,
    ReservationStatus.CHECKED_OUT,
)


@dataclass
class RangeStat:
    sold: int = 0
    rev: Decimal = Decimal("0")
    sellable: int = 0

    @property
    def occ(self) -> float:
        return self.sold / self.sellable if self.sellable else 0.0

    @property
    def adr(self) -> Decimal:
        if not self.sold:
            return Decimal("0")
        return self.rev / self.sold

    @property
    def revpar(self) -> Decimal:
        if not self.sellable:
            return Decimal("0")
        return self.rev / self.sellable


@dataclass
class NightStat:
    day: date
    sold: int
    rev: Decimal
    sellable: int

    @property
    def occ(self) -> float:
        return self.sold / self.sellable if self.sellable else 0.0

    @property
    def adr(self) -> Decimal:
        if not self.sold:
            return Decimal("0")
        return self.rev / self.sold

    @property
    def revpar(self) -> Decimal:
        if not self.sellable:
            return Decimal("0")
        return self.rev / self.sellable


def _iter_nights(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def _reservation_nights(res: Reservation, clip_start: date, clip_end: date):
    night = res.check_in
    last_night = res.check_out - timedelta(days=1)
    if last_night < res.check_in:
        return
    if night < clip_start:
        night = clip_start
    if last_night > clip_end:
        last_night = clip_end
    while night <= last_night:
        yield night
        night += timedelta(days=1)


class PropertyAnalytics:
    """Aggregates room revenue and occupancy for one property over a date window."""

    def __init__(self, property, *, window_start: date, window_end: date):
        self.property = property
        self.window_start = window_start
        self.window_end = window_end

        self._rooms = list(
            Room.objects.filter(property=property).select_related("room_type")
        )
        self._sellable_rooms = [r for r in self._rooms if not r.room_type.is_hall]
        self._hall_type_ids = {
            r.room_type_id for r in self._rooms if r.room_type.is_hall
        }
        self._room_types = list(
            RoomType.objects.filter(property=property, is_hall=False).order_by(
                "sort_order", "code"
            )
        )

        self._ooo_on_date: dict[date, set[int]] = {}
        self._prime_ooo()

        # nightly[date] -> {"sold": int, "rev": Decimal, "by_type": {id: {...}}}
        self._nightly: dict[date, dict] = {}
        self._load_reservations()

    def _prime_ooo(self):
        room_ids = [r.id for r in self._sellable_rooms]
        if not room_ids:
            return
        ooo_qs = OutOfOrderPeriod.objects.filter(room_id__in=room_ids).filter(
            start_date__lte=self.window_end
        ).filter(Q(end_date__isnull=True) | Q(end_date__gt=self.window_start))
        for ooo in ooo_qs:
            d_start = max(ooo.start_date, self.window_start)
            d_end = self.window_end
            if ooo.end_date:
                d_end = min(ooo.end_date - timedelta(days=1), self.window_end)
            if d_end < d_start:
                continue
            for d in _iter_nights(d_start, d_end):
                self._ooo_on_date.setdefault(d, set()).add(ooo.room_id)

    def _is_ooo(self, room_id: int, on_date: date) -> bool:
        return room_id in self._ooo_on_date.get(on_date, set())

    def sellable_count(self, on_date: date, room_type_id: int | None = None) -> int:
        count = 0
        for room in self._sellable_rooms:
            if room_type_id is not None and room.room_type_id != room_type_id:
                continue
            if self._is_ooo(room.id, on_date):
                continue
            count += 1
        return count

    def _night_bucket(self, on_date: date) -> dict:
        if on_date not in self._nightly:
            self._nightly[on_date] = {"sold": 0, "rev": Decimal("0"), "by_type": {}}
        return self._nightly[on_date]

    def _load_reservations(self):
        qs = (
            Reservation.objects.filter(
                property=self.property,
                status__in=ACTIVE_STATUSES,
                check_in__lte=self.window_end,
                check_out__gt=self.window_start,
            )
            .select_related("room_type")
        )
        for res in qs:
            is_hall = res.room_type.is_hall or res.room_type_id in self._hall_type_ids
            for d in _reservation_nights(res, self.window_start, self.window_end):
                if is_hall:
                    continue
                bucket = self._night_bucket(d)
                bucket["sold"] += 1
                bucket["rev"] += res.nightly_rate
                by_type = bucket["by_type"]
                rt = res.room_type_id
                if rt not in by_type:
                    by_type[rt] = {"sold": 0, "rev": Decimal("0")}
                by_type[rt]["sold"] += 1
                by_type[rt]["rev"] += res.nightly_rate

    def night_stat(self, on_date: date, room_type_id: int | None = None) -> NightStat:
        bucket = self._nightly.get(on_date)
        if room_type_id is None:
            sold = bucket["sold"] if bucket else 0
            rev = bucket["rev"] if bucket else Decimal("0")
        else:
            sub = (bucket or {}).get("by_type", {}).get(room_type_id)
            sold = sub["sold"] if sub else 0
            rev = sub["rev"] if sub else Decimal("0")
        sellable = self.sellable_count(on_date, room_type_id)
        return NightStat(day=on_date, sold=sold, rev=rev, sellable=sellable)

    def range_stat(self, start: date, end: date, room_type_id: int | None = None) -> RangeStat:
        sold = 0
        rev = Decimal("0")
        sellable = 0
        for d in _iter_nights(start, end):
            st = self.night_stat(d, room_type_id)
            sold += st.sold
            rev += st.rev
            sellable += st.sellable
        return RangeStat(sold=sold, rev=rev, sellable=sellable)

    def daily_series(self, start: date, end: date) -> list[NightStat]:
        return [self.night_stat(d) for d in _iter_nights(start, end)]

    def room_type_rows(self, start: date, end: date):
        rows = []
        for rt in self._room_types:
            st = self.range_stat(start, end, rt.id)
            rows.append({"room_type": rt, "stats": st})
        rows.sort(key=lambda r: r["stats"].rev, reverse=True)
        return rows

    def hall_metrics(self, start: date, end: date) -> tuple[int, Decimal]:
        """Room-nights sold and revenue for event halls in the range."""
        days = 0
        revenue = Decimal("0")
        qs = Reservation.objects.filter(
            property=self.property,
            status__in=ACTIVE_STATUSES,
            room_type__is_hall=True,
            check_in__lte=end,
            check_out__gt=start,
        )
        for res in qs:
            for _ in _reservation_nights(res, start, end):
                days += 1
                revenue += res.nightly_rate
        return days, revenue

    def pickup_series(self, from_date: date | None = None, days: int = 14) -> list[NightStat]:
        start = from_date or business_today()
        end = start + timedelta(days=days - 1)
        # widen cache window if needed
        return [self.night_stat(d) for d in _iter_nights(start, end)]