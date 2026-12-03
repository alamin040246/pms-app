from django.db import models


class StockItemType(models.TextChoices):
    AMENITY = 'amenity', 'Guest amenities'
    SALE = 'sale', 'Minibar & shop'
    LINEN = 'linen', 'Linen'
    SUPPLY = 'supply', 'Supplies'


class StockUnit(models.TextChoices):
    PCS = 'pcs', 'pcs'
    BOTTLE = 'bottle', 'bottle'
    PACK = 'pack', 'pack'
    SET = 'set', 'set'
    ROLL = 'roll', 'roll'
    KG = 'kg', 'kg'
    GRAM = 'gram', 'gram'
    LITRE = 'litre', 'litre'
    ML = 'ml', 'ml'
    BOX = 'box', 'box'
    PAIR = 'pair', 'pair'
    DOZEN = 'dozen', 'dozen'
    BUNDLE = 'bundle', 'bundle'


class UsagePer(models.TextChoices):
    ROOM = 'room', 'Per room'
    GUEST = 'guest', 'Per guest'


class UsageFrequency(models.TextChoices):
    STAY = 'stay', 'Per stay'
    NIGHT = 'night', 'Each night'


STOCK_UNIT_VALUES = {c.value for c in StockUnit}


class Supplier(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='suppliers',
    )
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return self.name


class StockItem(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='stock_items',
    )
    item_type = models.CharField(max_length=20, choices=StockItemType.choices)
    name = models.CharField(max_length=200)
    unit = models.CharField(
        max_length=20,
        choices=StockUnit.choices,
        default=StockUnit.PCS,
    )
    qty_on_hand = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_level = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='stock_items',
    )
    sell_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    extra_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    replace_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    checkin_qty = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    usage_per = models.CharField(
        max_length=10,
        choices=UsagePer.choices,
        blank=True,
    )
    usage_frequency = models.CharField(
        max_length=10,
        choices=UsageFrequency.choices,
        blank=True,
    )
    usage_rule = models.JSONField(
        null=True,
        blank=True,
        help_text='e.g. {"qty": 1, "per": "room", "when": "stay"}',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def sync_usage_rule_from_checkin(self):
        if (
            self.checkin_qty is not None
            and self.checkin_qty > 0
            and self.usage_per
            and self.usage_frequency
        ):
            self.usage_rule = {
                "qty": float(self.checkin_qty),
                "per": self.usage_per,
                "when": self.usage_frequency,
            }
        else:
            self.usage_rule = None

    def sync_checkin_from_usage_rule(self):
        rule = self.usage_rule
        if rule and rule.get("qty", 0) > 0:
            self.checkin_qty = rule["qty"]
            per = rule.get("per", UsagePer.ROOM)
            when = rule.get("when", UsageFrequency.STAY)
            if per in dict(UsagePer.choices):
                self.usage_per = per
            if when in dict(UsageFrequency.choices):
                self.usage_frequency = when
        else:
            self.checkin_qty = None
            self.usage_per = ""
            self.usage_frequency = ""

    def save(self, *args, **kwargs):
        if self.item_type == StockItemType.AMENITY:
            self.sync_usage_rule_from_checkin()
        elif self.usage_rule or self.checkin_qty:
            self.usage_rule = None
            self.checkin_qty = None
            self.usage_per = ""
            self.usage_frequency = ""
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Purchase(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='purchases',
    )
    number = models.CharField(max_length=30)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='purchases',
    )
    order_date = models.DateField()
    expected_date = models.DateField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    ordered_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    pay_method = models.CharField(max_length=20, blank=True)
    pay_transaction_id = models.CharField(max_length=100, blank=True)
    paid_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    is_voided = models.BooleanField(default=False)
    bill_no = models.CharField(max_length=100, blank=True)
    bill_attachment = models.FileField(
        upload_to='purchases/%Y/%m/',
        blank=True,
    )

    class Meta:
        unique_together = [('property', 'number')]


class PurchaseLine(models.Model):
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name='lines',
    )
    stock_item = models.ForeignKey(
        StockItem,
        on_delete=models.PROTECT,
    )
    qty_ordered = models.DecimalField(max_digits=12, decimal_places=2)
    qty_received = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)


class PurchaseRefund(models.Model):
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name='refunds',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20)
    transaction_id = models.CharField(max_length=100, blank=True)
    at = models.DateTimeField()


class StockMovementType(models.TextChoices):
    RECEIPT = 'receipt', 'Receipt'
    USAGE = 'usage', 'Usage'
    SALE = 'sale', 'Sale'
    WRITEOFF = 'writeoff', 'Write-off'
    ADJUSTMENT = 'adjustment', 'Adjustment'


class StockMovement(models.Model):
    stock_item = models.ForeignKey(
        StockItem,
        on_delete=models.CASCADE,
        related_name='movements',
    )
    movement_type = models.CharField(
        max_length=20,
        choices=StockMovementType.choices,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text='Signed quantity change',
    )
    reference_type = models.CharField(max_length=50, blank=True)
    reference_id = models.CharField(max_length=50, blank=True)
    at = models.DateTimeField()
    by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    reason = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['stock_item', 'at']),
        ]
        ordering = ['-at']