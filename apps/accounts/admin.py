from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.models import CustomRole, ModulePermission, PropertyMembership, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal', {'fields': ('display_name', 'first_name', 'last_name')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('email', 'display_name', 'password1', 'password2'),
            },
        ),
    )
    list_display = ('email', 'display_name', 'is_staff', 'is_active')
    search_fields = ('email', 'display_name')
    ordering = ('email',)
    filter_horizontal = ('groups', 'user_permissions')


class ModulePermissionInline(admin.TabularInline):
    model = ModulePermission
    extra = 0


@admin.register(CustomRole)
class CustomRoleAdmin(admin.ModelAdmin):
    list_display = ('name', 'property')
    inlines = [ModulePermissionInline]


@admin.register(PropertyMembership)
class PropertyMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'property', 'builtin_role', 'custom_role', 'is_active')
    list_filter = ('builtin_role', 'is_active')