from django.urls import path

from apps.accounts import views
from apps.accounts.views import administration, auth, join

app_name = "accounts"

urlpatterns = [
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("join/", join.join_property, name="join_property"),
    path("administration/", administration.administration_index, name="administration"),
    path(
        "administration/invite/",
        administration.administration_invite,
        name="administration_invite",
    ),
    path(
        "administration/users/<int:membership_id>/resend/",
        administration.administration_resend_invite,
        name="administration_resend_invite",
    ),
    path(
        "administration/users/<int:membership_id>/role/",
        administration.administration_change_role,
        name="administration_change_role",
    ),
    path(
        "administration/users/<int:membership_id>/toggle/",
        administration.administration_toggle_active,
        name="administration_toggle_active",
    ),
    path(
        "administration/roles/new/",
        administration.administration_create_role,
        name="administration_create_role",
    ),
    path(
        "administration/settings/",
        administration.administration_save_settings,
        name="administration_save_settings",
    ),
    path("", views.home, name="home"),
]