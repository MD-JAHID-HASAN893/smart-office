"""
Context builders. They turn database rows into small, clean dictionaries.
Only the fields the model needs are included (no emails, usernames or IDs).
All dates use the office time zone (settings.TIME_ZONE = Asia/Dhaka).
"""
import re
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import CustomUser
from office.models import Attendance, LeaveRequest, Task

from .prompts import USER_INPUT_END, USER_INPUT_START

TASK_TITLE_MAX_LENGTH = 150
LEAVE_REASON_MAX_LENGTH = 500


def clean_text(text, max_length):
    """Trim, collapse repeated spaces, remove our delimiters and cut to max_length."""
    text = str(text or "")
    text = text.replace(USER_INPUT_START, " ").replace(USER_INPUT_END, " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_length].strip()


def human_date(value):
    """date(2026, 12, 2) -> '2 December 2026'."""
    return f"{value.day} {value.strftime('%B %Y')}"


def _staff():
    return CustomUser.objects.filter(
        is_active=True,
        role__in=[CustomUser.Role.HR, CustomUser.Role.EMPLOYEE],
    )


# ---------------------------------------------------------------------------
# Feature 1: Task draft
# ---------------------------------------------------------------------------
def build_task_context(title, assignee, deadline):
    today = timezone.localdate()
    return {
        "title": clean_text(title, TASK_TITLE_MAX_LENGTH),
        "department": assignee.get_department_display() or "Not specified",
        "designation": assignee.designation or "Employee",
        "deadline": human_date(deadline),
        "days_left": max((deadline - today).days, 0),
    }


# ---------------------------------------------------------------------------
# Feature 2: Leave letter
# ---------------------------------------------------------------------------
def build_leave_context(user, leave_type, start_date, end_date, reason):
    leave_type_label = dict(LeaveRequest.LeaveType.choices).get(leave_type, "Casual")
    return {
        "full_name": user.get_full_name() or user.username,
        "designation": user.designation or "Employee",
        "department": user.get_department_display() or "Not specified",
        "leave_type": f"{leave_type_label} Leave",
        "start_date": human_date(start_date),
        "end_date": human_date(end_date),
        "days": (end_date - start_date).days + 1,
        "leave_balance": user.leave_balance,
        "reason": clean_text(reason, LEAVE_REASON_MAX_LENGTH),
    }


# ---------------------------------------------------------------------------
# Feature 3: Daily insight
# ---------------------------------------------------------------------------
def _attendance_numbers(day):
    staff = _staff()
    records = Attendance.objects.filter(date=day, user__in=staff)
    on_leave_ids = set(
        LeaveRequest.objects.filter(
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=day,
            end_date__gte=day,
            employee__in=staff,
        ).values_list("employee_id", flat=True)
    )
    checked_in_ids = set(records.values_list("user_id", flat=True))
    checked_in = len(checked_in_ids)
    late = records.filter(status=Attendance.Status.LATE).count()
    return {
        "total_staff": staff.count(),
        "checked_in": checked_in,
        "present_on_time": records.filter(status=Attendance.Status.PRESENT).count(),
        "late": late,
        "on_approved_leave": len(on_leave_ids),
        "not_checked_in": staff.exclude(id__in=checked_in_ids).exclude(id__in=on_leave_ids).count(),
        "late_rate_percent": round(late * 100 / checked_in) if checked_in else 0,
    }


def _average_check_in(day):
    times = [
        timezone.localtime(value)
        for value in Attendance.objects.filter(date=day).values_list("check_in", flat=True)
    ]
    if not times:
        return "No check-ins yet"
    average_minutes = round(sum(t.hour * 60 + t.minute for t in times) / len(times))
    hours, minutes = divmod(average_minutes, 60)
    suffix = "AM" if hours < 12 else "PM"
    display_hour = hours % 12 or 12
    return f"{display_hour}:{minutes:02d} {suffix}"


def build_insight_context(day=None):
    """Aggregated numbers only. No names, emails or IDs are sent to the model."""
    today = day or timezone.localdate()
    yesterday = today - timedelta(days=1)

    late_by_department = {}
    for code, label in CustomUser.Department.choices:
        count = Attendance.objects.filter(
            date=today,
            status=Attendance.Status.LATE,
            user__department=code,
            user__is_active=True,
        ).count()
        late_by_department[label] = count

    open_tasks = Task.objects.exclude(status=Task.Status.DONE)
    task_counts = Task.objects.aggregate(
        pending=Count("id", filter=Q(status=Task.Status.PENDING)),
        in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
    )

    pending_leaves = LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING)
    oldest_pending = pending_leaves.order_by("created_at").first()
    oldest_pending_age_days = (
        (today - timezone.localtime(oldest_pending.created_at).date()).days if oldest_pending else 0
    )

    return {
        "date": human_date(today),
        "weekday": today.strftime("%A"),
        "office_start_time": Attendance.office_start_time().strftime("%I:%M %p").lstrip("0"),
        "today": _attendance_numbers(today),
        "average_check_in_time_today": _average_check_in(today),
        "late_by_department_today": late_by_department,
        "missed_check_outs_yesterday": Attendance.objects.filter(
            date=yesterday, check_out__isnull=True
        ).count(),
        "yesterday": _attendance_numbers(yesterday),
        "tasks": {
            "pending": task_counts["pending"],
            "in_progress": task_counts["in_progress"],
            "overdue": open_tasks.filter(deadline__lt=today).count(),
            "due_today": open_tasks.filter(deadline=today).count(),
        },
        "leave_requests": {
            "pending": pending_leaves.count(),
            "oldest_pending_age_days": oldest_pending_age_days,
        },
    }
