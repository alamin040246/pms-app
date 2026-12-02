from django.contrib import admin

from apps.finance.models import BusinessDay, CashDrop, CashShift, Expense, ExpenseHistory


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('number', 'category', 'amount', 'date', 'is_paid')


@admin.register(CashShift)
class CashShiftAdmin(admin.ModelAdmin):
    list_display = ('number', 'user', 'status', 'opened_at')


admin.site.register(CashDrop)
admin.site.register(BusinessDay)
admin.site.register(ExpenseHistory)