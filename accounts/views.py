from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from .decorators import admin_required, get_dashboard_url_name
from .forms import AddUserForm, ChangePasswordForm, LoginForm
from .models import CustomUser


@require_http_methods(["GET", "POST"])
def login_view(request):
    """One login page for everyone. After login, each role goes to its own dashboard."""
    if request.user.is_authenticated:
        return redirect(get_dashboard_url_name(request.user))

    next_url = request.POST.get("next") or request.GET.get("next", "")
    form = LoginForm(request, data=request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f"Welcome, {user.get_full_name() or user.username}!")
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect(get_dashboard_url_name(user))

    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@login_required
def home_view(request):
    """The site root sends each user to the right dashboard."""
    return redirect(get_dashboard_url_name(request.user))


@require_http_methods(["GET", "POST"])
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


@login_required
@require_http_methods(["GET", "POST"])
def change_password_view(request):
    form = ChangePasswordForm(user=request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)  # keeps the user logged in
        messages.success(request, "Your password has been changed successfully.")
        return redirect(get_dashboard_url_name(user))
    return render(request, "accounts/change_password.html", {"form": form})


@admin_required
@require_http_methods(["GET", "POST"])
def add_user_view(request):
    """Admin only: create HR or Employee accounts. There is no public sign-up."""
    form = AddUserForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        new_user = form.save()
        messages.success(
            request,
            f"{new_user.get_role_display()} account '{new_user.username}' was created successfully.",
        )
        return redirect("add_user")

    users = CustomUser.objects.all().order_by("role", "first_name", "username")
    return render(request, "accounts/add_user.html", {"form": form, "users": users})
