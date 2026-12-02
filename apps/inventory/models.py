from django.core.exceptions import ValidationError
from django.db import models


class Floor(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='floors',
    )
    code = models.CharField(max_length=10, help_text='e.g. 4, 5, G')
    name = models.CharField(max_length=100, blank=True)
    level = models.SmallIntegerField(
        null=True,
        blank=True,
        help_text='Numeric sort; G often 0',
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'level', 'code']
        unique_together = [('property', 'code')]
        indexes = [
            models.Index(fields=['property', 'sort_order']),
        ]

    def __str__(self):
        return f'Floor {self.code} · {self.property.name}'


class RoomType(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='room_types',
    )
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    base_rate = models.DecimalField(max_digits=12, decimal_places=2)
    max_occupancy = models.PositiveSmallIntegerField(default=2)
    description = models.TextField(blank=True)
    is_hall = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'code']
        unique_together = [('property', 'code')]

    def __str__(self):
        return self.name


class Room(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='rooms',
    )
    room_type = models.ForeignKey(
        RoomType,
        on_delete=models.PROTECT,
        related_name='rooms',
    )
    floor = models.ForeignKey(
        Floor,
        on_delete=models.PROTECT,
        related_name='rooms',
    )
    number = models.CharField(max_length=20)

    class Meta:
        ordering = ['number']
        unique_together = [('property', 'number')]
        indexes = [
            models.Index(fields=['floor', 'room_type']),
        ]

    def clean(self):
        if self.floor_id and self.property_id and self.floor.property_id != self.property_id:
            raise ValidationError('Floor must belong to the same property as the room.')
        if self.room_type_id and self.property_id and self.room_type.property_id != self.property_id:
            raise ValidationError('Room type must belong to the same property as the room.')

    def __str__(self):
        return f'Room {self.number}'


class OutOfOrderPeriod(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name='out_of_order_periods',
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    reason = models.TextField()
    created_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ooo_periods_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['room', 'start_date', 'end_date']),
        ]

    def __str__(self):
        return f'OOO {self.room.number} from {self.start_date}'


class HousekeepingStatus(models.TextChoices):
    TO_CLEAN = 'to_clean', 'To clean'
    CLEANED = 'cleaned', 'Cleaned'
    READY = 'ready', 'Ready'


class HousekeepingState(models.Model):
    room = models.OneToOneField(
        Room,
        on_delete=models.CASCADE,
        related_name='housekeeping',
    )
    status = models.CharField(
        max_length=20,
        choices=HousekeepingStatus.choices,
        default=HousekeepingStatus.TO_CLEAN,
    )
    out_of_service_reason = models.TextField(blank=True)
    out_of_service_start = models.DateField(null=True, blank=True)
    out_of_service_end = models.DateField(null=True, blank=True)
    out_of_service_at = models.DateTimeField(null=True, blank=True)
    out_of_service_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hk_oos_set',
    )
    priority_reservation = models.ForeignKey(
        'reservations.Reservation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hk_priority_rooms',
    )
    priority_at = models.DateTimeField(null=True, blank=True)
    priority_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hk_priority_set',
    )
    notify_when_ready = models.BooleanField(default=False)
    dnd = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hk_updates',
    )
    updated_at = models.DateTimeField(auto_now=True)


class HousekeepingLog(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name='housekeeping_logs',
    )
    message = models.TextField()
    actor = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    at = models.DateTimeField()

    class Meta:
        ordering = ['-at']


class ChargeGroup(models.TextChoices):
    SERVICE = 'service', 'Services'
    EXTRA = 'extra', 'Extra toiletries'
    SHOP = 'shop', 'Minibar & shop'
    DAMAGE = 'damage', 'Damage & loss'


class ChargeCatalog(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='charge_catalog',
    )
    code = models.CharField(max_length=20)
    group = models.CharField(max_length=20, choices=ChargeGroup.choices)
    name = models.CharField(max_length=200)
    default_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    stock_item = models.ForeignKey(
        'stock.StockItem',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='charge_entries',
    )

    class Meta:
        unique_together = [('property', 'code')]

    def __str__(self):
        return self.name