from django.db import models


class ReservationStatus(models.TextChoices):
    CONFIRMED = 'confirmed', 'Confirmed'
    CHECKED_IN = 'checked_in', 'Checked in'
    CHECKED_OUT = 'checked_out', 'Checked out'
    CANCELLED = 'cancelled', 'Cancelled'
    NO_SHOW = 'no_show', 'No-show'


class BookingSource(models.TextChoices):
    DIRECT = 'direct', 'Direct'
    WALK_IN = 'walk_in', 'Walk-in'
    PHONE = 'phone', 'Phone'
    CORPORATE = 'corporate', 'Corporate'
    OTHER = 'other', 'Other'


class RateAction(models.TextChoices):
    SAME_TYPE = 'same_type', 'Same type'
    FOLLOW_NEW_TYPE = 'follow_new_type', 'Follow new type rate'
    KEEP_RATE = 'keep_rate', 'Keep current rate'


class Reservation(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    code = models.CharField(max_length=20)
    guest = models.ForeignKey(
        'guests.Guest',
        on_delete=models.PROTECT,
        related_name='reservations',
    )
    room_type = models.ForeignKey(
        'inventory.RoomType',
        on_delete=models.PROTECT,
        related_name='reservations',
    )
    room = models.ForeignKey(
        'inventory.Room',
        on_delete=models.PROTECT,
        related_name='reservations',
    )
    check_in = models.DateField()
    check_out = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=ReservationStatus.choices,
        default=ReservationStatus.CONFIRMED,
    )
    source = models.CharField(
        max_length=20,
        choices=BookingSource.choices,
        default=BookingSource.DIRECT,
    )
    adults = models.PositiveSmallIntegerField(default=1)
    children = models.PositiveSmallIntegerField(default=0)
    base_rate = models.DecimalField(max_digits=12, decimal_places=2)
    nightly_rate = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reservations_created',
    )
    check_in_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checkins_performed',
    )
    check_out_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checkouts_performed',
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cancellations',
    )

    class Meta:
        unique_together = [('property', 'code')]
        indexes = [
            models.Index(fields=['property', 'check_in', 'check_out', 'status']),
            models.Index(fields=['room', 'check_in', 'check_out']),
        ]

    def __str__(self):
        return self.code


class ReservationSegment(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='segments',
    )
    room = models.ForeignKey(
        'inventory.Room',
        on_delete=models.PROTECT,
        related_name='reservation_segments',
    )
    from_date = models.DateField()
    to_date = models.DateField()

    class Meta:
        ordering = ['from_date']


class ReservationNote(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='notes',
    )
    body = models.TextField()
    author = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    at = models.DateTimeField(auto_now_add=True)


class ReservationEvent(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='events',
    )
    text = models.TextField()
    actor = models.CharField(max_length=200)
    at = models.DateTimeField()

    class Meta:
        ordering = ['at']


class RoomMove(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='moves',
    )
    from_room = models.ForeignKey(
        'inventory.Room',
        on_delete=models.PROTECT,
        related_name='moves_from',
    )
    to_room = models.ForeignKey(
        'inventory.Room',
        on_delete=models.PROTECT,
        related_name='moves_to',
    )
    moved_at = models.DateTimeField()
    by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    reason = models.TextField()
    rate_action = models.CharField(
        max_length=32,
        choices=RateAction.choices,
        default=RateAction.SAME_TYPE,
    )
    rate_delta = models.DecimalField(max_digits=12, decimal_places=2, default=0)


class FolioStatus(models.TextChoices):
    OPEN = 'open', 'Open'
    SETTLED = 'settled', 'Settled'


class Folio(models.Model):
    reservation = models.OneToOneField(
        Reservation,
        on_delete=models.CASCADE,
        related_name='folio',
    )
    status = models.CharField(
        max_length=20,
        choices=FolioStatus.choices,
        default=FolioStatus.OPEN,
    )
    settled_at = models.DateTimeField(null=True, blank=True)


class FolioLineType(models.TextChoices):
    ROOM_CHARGE = 'room_charge', 'Room charge'
    PAYMENT = 'payment', 'Payment'
    ADJUSTMENT = 'adjustment', 'Adjustment'


class PaymentMethod(models.TextChoices):
    CASH = 'Cash', 'Cash'
    BKASH = 'bKash', 'bKash'


class FolioLine(models.Model):
    folio = models.ForeignKey(
        Folio,
        on_delete=models.CASCADE,
        related_name='lines',
    )
    line_type = models.CharField(max_length=20, choices=FolioLineType.choices)
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    posted_at = models.DateTimeField()
    posted_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='folio_lines',
    )
    reason = models.TextField(blank=True)
    night_date = models.DateField(null=True, blank=True)
    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    charge_catalog = models.ForeignKey(
        'inventory.ChargeCatalog',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    stock_item = models.ForeignKey(
        'stock.StockItem',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    movement_type = models.CharField(max_length=20, blank=True)
    returned_qty = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    is_fee = models.BooleanField(default=False)
    is_discount = models.BooleanField(default=False)
    reverses_line = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reversed_by',
    )
    undone = models.BooleanField(default=False)
    is_refund = models.BooleanField(default=False)
    is_reversal = models.BooleanField(default=False)
    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        blank=True,
    )
    transaction_id = models.CharField(max_length=100, blank=True)
    cash_shift = models.ForeignKey(
        'finance.CashShift',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='folio_payments',
    )

    class Meta:
        indexes = [
            models.Index(fields=['folio', 'line_type', 'posted_at']),
        ]
        ordering = ['posted_at', 'pk']


class ReservationKitUsage(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name='kit_usages',
    )
    stock_item = models.ForeignKey(
        'stock.StockItem',
        on_delete=models.PROTECT,
    )
    quantity_taken = models.DecimalField(max_digits=10, decimal_places=2)
    per_night_qty = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    taken_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)