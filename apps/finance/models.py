from django.db import models


class ExpenseCategory(models.TextChoices):
    MAINT = 'maint', 'Maintenance'
    UTIL = 'util', 'Utilities'
    STAFF = 'staff', 'Staff'
    MKT = 'mkt', 'Marketing'
    OTHER = 'other', 'Other'


class Expense(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='expenses',
    )
    number = models.CharField(max_length=30)
    category = models.CharField(max_length=20, choices=ExpenseCategory.choices)
    date = models.DateField()
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payee = models.CharField(max_length=200, blank=True)
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    pay_method = models.CharField(max_length=20, blank=True)
    pay_transaction_id = models.CharField(max_length=100, blank=True)
    ticket = models.ForeignKey(
        'maintenance.MaintenanceTicket',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
    )
    purchase = models.ForeignKey(
        'stock.Purchase',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_expenses',
    )
    due_date = models.DateField(null=True, blank=True)
    attachment = models.FileField(upload_to='expenses/%Y/%m/', blank=True)
    is_voided = models.BooleanField(default=False)

    class Meta:
        unique_together = [('property', 'number')]


class ExpenseHistory(models.Model):
    expense = models.ForeignKey(
        Expense,
        on_delete=models.CASCADE,
        related_name='history',
    )
    at = models.DateTimeField()
    actor = models.CharField(max_length=200)
    text = models.TextField()

    class Meta:
        verbose_name_plural = 'expense histories'
        ordering = ['-at']


class BusinessDay(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='business_days',
    )
    business_date = models.DateField()
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    auto_closed = models.BooleanField(default=False)
    snapshot = models.JSONField(null=True, blank=True)

    class Meta:
        unique_together = [('property', 'business_date')]


class CashShiftStatus(models.TextChoices):
    OPEN = 'open', 'Open'
    CLOSED = 'closed', 'Closed'


class CashShift(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='cash_shifts',
    )
    number = models.CharField(max_length=30)
    drawer_name = models.CharField(max_length=100, default='Front desk')
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.PROTECT,
        related_name='cash_shifts',
    )
    opened_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=CashShiftStatus.choices,
        default=CashShiftStatus.OPEN,
    )
    opening_float = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    counted_cash = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    expected_cash = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    variance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    variance_reason = models.TextField(blank=True)
    handed_to = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = [('property', 'number')]


class CashDrop(models.Model):
    shift = models.ForeignKey(
        CashShift,
        on_delete=models.CASCADE,
        related_name='drops',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    handed_to = models.CharField(max_length=200)
    at = models.DateTimeField()
    by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    note = models.CharField(max_length=500, blank=True)