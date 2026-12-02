from django.db import models


class PlatformTeamRole(models.TextChoices):
    FOUNDER = 'founder', 'Founder'
    SUPPORT = 'support', 'Support'


class PlatformTeamMember(models.Model):
    name = models.CharField(max_length=200)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=PlatformTeamRole.choices)
    twofa_enabled = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    last_active_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class Client(models.Model):
    property = models.OneToOneField(
        'properties.Property',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='saas_client',
    )
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    owner_name = models.CharField(max_length=200, blank=True)
    owner_phone = models.CharField(max_length=50, blank=True)
    owner_email = models.EmailField(blank=True)
    monthly_price = models.DecimalField(max_digits=12, decimal_places=2)
    subscribed_since = models.DateField(null=True, blank=True)
    trial_end = models.DateField(null=True, blank=True)
    cancelled_at = models.DateField(null=True, blank=True)
    suspended_at = models.DateField(null=True, blank=True)
    suspended_reason = models.TextField(blank=True)

    def __str__(self):
        return self.name


class ClientInvoice(models.Model):
    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='invoices',
    )
    number = models.CharField(max_length=30, unique=True)
    month = models.CharField(max_length=7, help_text='YYYY-MM')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    issued_on = models.DateField()
    due_on = models.DateField()
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateField(null=True, blank=True)
    pay_method = models.CharField(max_length=30, blank=True)
    pay_reference = models.CharField(max_length=100, blank=True)


class ClientNote(models.Model):
    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='notes',
    )
    at = models.DateTimeField()
    by_name = models.CharField(max_length=200)
    text = models.TextField()
    is_auto = models.BooleanField(default=False)


class PlatformSupportVisit(models.Model):
    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='support_visits',
    )
    by_name = models.CharField(max_length=200)
    reason = models.TextField()
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    changes_count = models.PositiveIntegerField(default=0)