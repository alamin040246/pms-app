from django.db import models


class IdType(models.TextChoices):
    NID = 'NID', 'NID'
    DRIVING_LICENCE = 'Driving licence', 'Driving licence'
    PASSPORT = 'Passport', 'Passport'
    OTHER = 'Other', 'Other'


class CompanyPays(models.TextChoices):
    ROOM = 'room', 'Room only'
    ALL = 'all', 'All charges'
    NONE = 'none', 'None'


class Guest(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='guests',
    )
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    nationality = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    id_type = models.CharField(
        max_length=20,
        choices=IdType.choices,
        default=IdType.NID,
    )
    id_number = models.CharField(max_length=100, blank=True)
    company = models.CharField(max_length=200, blank=True)
    company_pays = models.CharField(
        max_length=10,
        choices=CompanyPays.choices,
        blank=True,
    )
    merged_into = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='merged_from',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['property', 'name']),
            models.Index(fields=['property', 'phone']),
        ]

    def __str__(self):
        return self.name


class GuestPreference(models.Model):
    guest = models.ForeignKey(
        Guest,
        on_delete=models.CASCADE,
        related_name='preferences',
    )
    category = models.CharField(max_length=50)
    value = models.CharField(max_length=200)
    pinned = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)


class GuestNote(models.Model):
    guest = models.ForeignKey(
        Guest,
        on_delete=models.CASCADE,
        related_name='notes',
    )
    body = models.TextField()
    pinned = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)


class GuestIdDocument(models.Model):
    class Side(models.TextChoices):
        FRONT = 'front', 'Front'
        BACK = 'back', 'Back'

    guest = models.ForeignKey(
        Guest,
        on_delete=models.CASCADE,
        related_name='id_documents',
    )
    file = models.FileField(upload_to='guest_ids/%Y/%m/', blank=True)
    side = models.CharField(max_length=10, choices=Side.choices, default=Side.FRONT)
    id_type = models.CharField(max_length=20, choices=IdType.choices)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )