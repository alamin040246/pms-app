from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField('email address', unique=True)
    display_name = models.CharField(max_length=200, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.display_name or self.email


class BuiltinRole(models.TextChoices):
    ADMIN = 'admin', 'Admin'
    MANAGER = 'manager', 'Manager'
    FRONTDESK = 'frontdesk', 'Front Desk'
    HOUSEKEEPING = 'housekeeping', 'Housekeeping'


class ModuleAccessLevel(models.TextChoices):
    NONE = 'none', 'No access'
    VIEW = 'view', 'View'
    OPERATIONAL = 'operational', 'Operational'
    OPERATIONAL_ONLY = 'operational_only', 'Operational only'
    FULL = 'full', 'Full'
    CREATE_EDIT = 'create_edit', 'Create / Edit'
    VIEW_USERS = 'view_users', 'View users'
    ALL_SHIFTS = 'all_shifts', 'All shifts'
    OWN_SHIFT = 'own_shift', 'Own shift'
    MORNING_CHECK = 'morning_check', 'Morning check'


# Module codes aligned with Bedlu MODS (plan M1–M18 subset)
class ModuleCode(models.TextChoices):
    RESERVATIONS = 'M1', 'Reservations'
    STAY = 'M2', 'Stay'
    ROOMS = 'M3', 'Rooms'
    DASHBOARD = 'M4', 'Dashboard'
    ANALYTICS = 'M5', 'Analytics'
    STOCK = 'M6', 'Stock'
    PURCHASES = 'M7', 'Purchases'
    REPORTS = 'M8', 'Reports'
    ADMIN = 'M9', 'Admin'
    GUESTS = 'M10', 'Guests'
    MAINTENANCE = 'M11', 'Maintenance'
    EXPENSES = 'M12', 'Expenses'
    PNL = 'M13', 'Profit & loss'
    ROOM_BOARD = 'M14', 'Room board'
    DAY_CLOSE = 'M17', 'Day close'
    CASH = 'M18', 'Cash'


class CustomRole(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='custom_roles',
    )
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('property', 'name')]

    def __str__(self):
        return f'{self.name} ({self.property.name})'


class ModulePermission(models.Model):
    custom_role = models.ForeignKey(
        CustomRole,
        on_delete=models.CASCADE,
        related_name='module_permissions',
    )
    module_code = models.CharField(max_length=4, choices=ModuleCode.choices)
    level = models.CharField(max_length=32, choices=ModuleAccessLevel.choices)

    class Meta:
        unique_together = [('custom_role', 'module_code')]


class PropertyMembership(models.Model):
    property = models.ForeignKey(
        'properties.Property',
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='property_memberships',
    )
    builtin_role = models.CharField(
        max_length=20,
        choices=BuiltinRole.choices,
        blank=True,
    )
    custom_role = models.ForeignKey(
        CustomRole,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='memberships',
    )
    is_active = models.BooleanField(default=True)
    last_active_at = models.DateTimeField(null=True, blank=True)
    invite_sent_at = models.DateTimeField(null=True, blank=True)
    invite_accepted_at = models.DateTimeField(null=True, blank=True)
    # Gated permissions (prototype role().can)
    can_book = models.BooleanField(default=False)
    can_edit_reservation = models.BooleanField(default=False)
    can_manage_rooms = models.BooleanField(default=False)
    can_rate_override = models.BooleanField(default=False)
    can_discount = models.BooleanField(default=False)
    can_refund = models.BooleanField(default=False)
    can_purchase_approve = models.BooleanField(default=False)
    can_inv_edit = models.BooleanField(default=False)
    can_reveal_id = models.BooleanField(default=False)
    can_merge_guests = models.BooleanField(default=False)
    can_admin = models.BooleanField(default=False)
    can_guest_edit = models.BooleanField(default=False)
    can_report = models.BooleanField(default=False)
    can_fix = models.BooleanField(default=False)
    can_spend = models.BooleanField(default=False)
    can_room_board = models.BooleanField(default=False)

    class Meta:
        unique_together = [('property', 'user')]

    def __str__(self):
        role = self.custom_role or self.get_builtin_role_display()
        return f'{self.user} · {role} @ {self.property}'