from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from .models import CustomUser


def get_dashboard_url_name(user):
    """Return the URL name of the dashboard that belongs to the user's role."""
    if user.role == CustomUser.Role.ADMIN:
        return "admin_dashboard"
    if user.role == CustomUser.Role.HR:
        return "hr_dashboard"
    return "employee_dashboard"


def role_required(*allowed_roles):
    """
    Allow a view only for logged-in users whose role is in allowed_roles.
    Anyone else is sent back to their own dashboard with an error message.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped_view(request, *args, **kwargs):
            if request.user.role not in allowed_roles:
                messages.error(request, "You do not have permission to open that page.")
                return redirect(get_dashboard_url_name(request.user))
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator


admin_required = role_required(CustomUser.Role.ADMIN)
hr_required = role_required(CustomUser.Role.HR)
employee_required = role_required(CustomUser.Role.EMPLOYEE)
