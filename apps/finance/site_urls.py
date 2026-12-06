from django.urls import include, path

from apps.finance import dayclose_urls
from apps.finance import expense_urls
from apps.finance import pnl_urls
from apps.finance import urls as cash_urls

app_name = "finance"

urlpatterns = [
    path("day-close/", include(dayclose_urls)),
    path("cash/", include(cash_urls)),
    path("expenses/", include(expense_urls)),
    path("pnl/", include(pnl_urls)),
]