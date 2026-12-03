from django.contrib.auth import logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.shortcuts import redirect
from django.views.decorators.http import require_POST


class EmailAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Email"
        self.fields["username"].widget.attrs.setdefault("autocomplete", "email")
        self.fields["username"].widget.attrs.setdefault("inputmode", "email")
        self.fields["username"].widget.attrs.setdefault("class", "inp")
        self.fields["username"].widget.attrs.setdefault("placeholder", "you@hotel.com")
        self.fields["password"].widget.attrs.setdefault("class", "inp")
        self.fields["password"].widget.attrs.setdefault("placeholder", "••••••••")
        self.fields["password"].widget.attrs.setdefault("autocomplete", "current-password")


class LoginView(DjangoLoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


@require_POST
def logout_view(request):
    logout(request)
    return redirect("accounts:login")