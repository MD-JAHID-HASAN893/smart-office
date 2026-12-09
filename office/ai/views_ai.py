"""
Three POST JSON endpoints used by the frontend (fetch + X-CSRFToken):

    /office/ai/task-draft/      HR only
    /office/ai/leave-letter/    HR and Employee
    /office/ai/daily-insight/   Admin and HR
"""
import json
from datetime import date
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import CustomUser
from office.models import LeaveRequest

from .client import AIServiceError
from .context import LEAVE_REASON_MAX_LENGTH, TASK_TITLE_MAX_LENGTH, clean_text
from .services import generate_daily_insight, generate_leave_letter, generate_task_draft

ADMIN = CustomUser.Role.ADMIN
HR = CustomUser.Role.HR
EMPLOYEE = CustomUser.Role.EMPLOYEE


def json_error(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


def ai_endpoint(*allowed_roles, feature):
    """Login check, role check and per-user rate limit for JSON endpoints."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return json_error("Please log in first.", status=401)
            if request.user.role not in allowed_roles:
                return json_error("You do not have permission to use this AI feature.", status=403)

            limit = settings.AI_RATE_LIMIT_PER_MINUTE
            minute = timezone.now().strftime("%Y%m%d%H%M")
            key = f"ai-rate:{request.user.pk}:{feature}:{minute}"
            cache.add(key, 0, timeout=70)
            try:
                count = cache.incr(key)
            except ValueError:
                cache.set(key, 1, timeout=70)
                count = 1
            if count > limit:
                return json_error(
                    f"Too many AI requests. Please wait a minute (limit: {limit} per minute).",
                    status=429,
                )
            return view_func(request, *args, **kwargs)

        return require_POST(_wrapped)

    return decorator


def read_json(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def parse_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


@ai_endpoint(HR, feature="task-draft")
def task_draft_view(request):
    data = read_json(request)
    if data is None:
        return json_error("Invalid request.")

    title = clean_text(data.get("title"), TASK_TITLE_MAX_LENGTH)
    if len(title) < 3:
        return json_error("Please type a task title first (at least 3 characters).")

    try:
        assignee = CustomUser.objects.get(
            pk=int(data.get("assigned_to")),
            role=EMPLOYEE,
            is_active=True,
        )
    except (TypeError, ValueError, CustomUser.DoesNotExist):
        return json_error("Please select the employee first.")

    deadline = parse_date(data.get("deadline"))
    if deadline is None:
        return json_error("Please choose a deadline first.")
    if deadline < timezone.localdate():
        return json_error("The deadline cannot be in the past.")

    try:
        result = generate_task_draft(request.user, title, assignee, deadline)
    except AIServiceError as error:
        return json_error(str(error), status=503)
    return JsonResponse({"ok": True, **result})


@ai_endpoint(HR, EMPLOYEE, feature="leave-letter")
def leave_letter_view(request):
    data = read_json(request)
    if data is None:
        return json_error("Invalid request.")

    leave_type = data.get("leave_type")
    if leave_type not in LeaveRequest.LeaveType.values:
        return json_error("Please choose a leave type.")

    start_date = parse_date(data.get("start_date"))
    end_date = parse_date(data.get("end_date"))
    if start_date is None or end_date is None:
        return json_error("Please choose the start and end dates first.")
    if start_date < timezone.localdate():
        return json_error("The start date cannot be in the past.")
    if end_date < start_date:
        return json_error("The end date cannot be before the start date.")

    reason = clean_text(data.get("reason"), LEAVE_REASON_MAX_LENGTH)
    if len(reason) < 3:
        return json_error("Please write a short reason first, in any language.")

    # Plain Python check before spending an AI call.
    days = (end_date - start_date).days + 1
    if days > request.user.leave_balance:
        return json_error(
            f"You asked for {days} day(s) but your balance is only "
            f"{request.user.leave_balance} day(s). Please change the dates."
        )

    try:
        result = generate_leave_letter(request.user, leave_type, start_date, end_date, reason)
    except AIServiceError as error:
        return json_error(str(error), status=503)
    return JsonResponse({"ok": True, **result})


@ai_endpoint(ADMIN, HR, feature="daily-insight")
def daily_insight_view(request):
    result = generate_daily_insight(request.user)
    return JsonResponse({"ok": True, **result})
