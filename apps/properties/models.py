from django.db import models


class Property(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=100, unique=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    owner_name = models.CharField(max_length=200, blank=True)
    owner_phone = models.CharField(max_length=50, blank=True)
    owner_email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'properties'

    def __str__(self):
        return self.name


class PropertySettings(models.Model):
    class FlashLanguage(models.TextChoices):
        EN = 'en', 'English'
        BN = 'bn', 'Bangla'

    property = models.OneToOneField(
        Property,
        on_delete=models.CASCADE,
        related_name='settings',
    )
    currency_code = models.CharField(max_length=3, default='BDT')
    timezone = models.CharField(max_length=63, default='Asia/Dhaka')
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=15)
    day_close_time = models.TimeField(default='02:00')
    flash_time = models.TimeField(default='07:00')
    flash_recipients = models.TextField(
        blank=True,
        help_text='Comma-separated email addresses',
    )
    flash_language = models.CharField(
        max_length=2,
        choices=FlashLanguage.choices,
        default=FlashLanguage.BN,
    )
    flash_include_exceptions = models.BooleanField(default=True)
    housekeeping_inspection_enabled = models.BooleanField(default=False)

    def __str__(self):
        return f'Settings · {self.property.name}'