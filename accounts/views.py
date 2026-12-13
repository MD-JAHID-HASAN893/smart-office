from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from .decorators import admin_required, get_dashboard_url_name
from .forms import AddUserForm, ChangePasswordForm, LoginForm, PhotoForm, ProfileForm
from .leave_reset import reset_all_now
from .models import ANNUAL_LEAVE_DAYS, CustomUser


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


@login_required
def profile_view(request):
    """Shows the logged-in user's own profile."""
    return render(request, "accounts/profile.html", {"profile_user": request.user})


@login_required
@require_http_methods(["GET", "POST"])
def edit_profile_view(request):
    """The user can change his photo, name, phone, blood group and bio.
    Email and role stay locked (only the Admin can change them)."""
    user = request.user
    old_photo_name = user.photo.name if user.photo else ""
    form = ProfileForm(request.POST or None, request.FILES or None, instance=user)

    if request.method == "POST" and form.is_valid():
        new_photo_uploaded = "photo" in request.FILES
        profile = form.save(commit=False)
        if form.cleaned_data.get("remove_photo") and not new_photo_uploaded:
            profile.photo = None
        profile.save()

        # Delete the old picture file so the media folder does not fill up
        if old_photo_name and (new_photo_uploaded or not profile.photo):
            profile.photo.storage.delete(old_photo_name)

        messages.success(request, "Your profile has been updated.")
        return redirect("profile")
    return render(request, "accounts/edit_profile.html", {"form": form})


@login_required
@require_http_methods(["POST"])
def profile_photo_view(request):
    """Camera button on the profile page: upload a new photo, or remove it."""
    user = request.user
    old_photo_name = user.photo.name if user.photo else ""

    if request.POST.get("action") == "remove":
        if old_photo_name:
            user.photo.storage.delete(old_photo_name)
            user.photo = None
            user.save(update_fields=["photo"])
            messages.success(request, "Your profile photo was removed.")
        return redirect("profile")

    form = PhotoForm(request.POST, request.FILES, instance=user)
    if form.is_valid():
        form.save()
        if old_photo_name and old_photo_name != user.photo.name:
            user.photo.storage.delete(old_photo_name)
        messages.success(request, "Your profile photo was updated.")
    else:
        error = form.errors.get("photo")
        messages.error(request, error[0] if error else "Could not upload that photo.")
    return redirect("profile")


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
    return render(
        request,
        "accounts/add_user.html",
        {"form": form, "users": users, "annual_leave_days": ANNUAL_LEAVE_DAYS},
    )


@admin_required
@require_http_methods(["POST"])
def reset_leave_view(request):
    """Admin only: set every user's leave balance back to 15 days.
    Leave history (old requests) is kept."""
    count = reset_all_now()
    messages.success(request, f"Leave balance reset: {count} user(s) now have {ANNUAL_LEAVE_DAYS} days.")
    return redirect("add_user")
