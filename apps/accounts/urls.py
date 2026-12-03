from django.urls import path

from apps.accounts import views
from apps.accounts.views import auth, join

app_name = "accounts"

urlpatterns = [
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("join/", join.join_property, name="join_property"),
    path("", views.home, name="home"),
]