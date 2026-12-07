import calendar
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import admin_required, get_dashboard_url_name, role_required
from accounts.models import CustomUser

from .forms import (
    AttendanceFilterForm,
    LeaveRequestForm,
    MeetingRoomForm,
    RoomBookingForm,
    TaskForm,
    TaskStatusForm,
)
from .models import Attendance, LeaveRequest, MeetingRoom, RoomBooking, Task

ADMIN = CustomUser.Role.ADMIN
HR = CustomUser.Role.HR
EMPLOYEE = CustomUser.Role.EMPLOYEE


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def staff_queryset():
    """Active HR and Employee users (the people who check in every day)."""
    return CustomUser.objects.filter(is_active=True, role__in=[HR, EMPLOYEE])


def missed_checkouts_for(user, before_date):
    """Attendance rows before a date where the user never checked out."""
    return Attendance.objects.filter(
        user=user,
        date__lt=before_date,
        check_out__isnull=True,
    ).order_by("-date")


def today_office_summary():
    """Numbers about today's office that both Admin and HR dashboards use."""
    today = timezone.localdate()
    staff = staff_queryset()
    today_attendance = Attendance.objects.filter(date=today, user__in=staff)
    on_leave_ids = set(
        LeaveRequest.objects.filter(
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
        ).values_list("employee_id", flat=True)
    )
    checked_in_ids = set(today_attendance.values_list("user_id", flat=True))
    total_staff = staff.count()
    not_checked_in = staff.exclude(id__in=checked_in_ids).exclude(id__in=on_leave_ids).count()

    return {
        "today": today,
        "total_staff": total_staff,
        "checked_in": len(checked_in_ids),
        "present": today_attendance.filter(status=Attendance.Status.PRESENT).count(),
        "late": today_attendance.filter(status=Attendance.Status.LATE).count(),
        "on_leave": len(on_leave_ids),
        "not_checked_in": not_checked_in,
        "missed_checkouts_yesterday": Attendance.objects.filter(
            date=today - timedelta(days=1),
            check_out__isnull=True,
        ).count(),
    }


def task_summary(queryset):
    today = timezone.localdate()
    return {
        "total": queryset.count(),
        "pending": queryset.filter(status=Task.Status.PENDING).count(),
        "in_progress": queryset.filter(status=Task.Status.IN_PROGRESS).count(),
        "done": queryset.filter(status=Task.Status.DONE).count(),
        "overdue": queryset.exclude(status=Task.Status.DONE).filter(deadline__lt=today).count(),
    }


def redirect_to_dashboard(request):
    return redirect(get_dashboard_url_name(request.user))


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------
@role_required(ADMIN)
def admin_dashboard(request):
    today = timezone.localdate()
    summary = today_office_summary()

    department_stats = []
    for code, label in CustomUser.Department.choices:
        members = staff_queryset().filter(department=code)
        late_today = Attendance.objects.filter(
            date=today,
            user__in=members,
            status=Attendance.Status.LATE,
        ).count()
        department_stats.append(
            {"name": label, "members": members.count(), "late_today": late_today}
        )

    context = {
        "summary": summary,
        "total_users": CustomUser.objects.filter(is_active=True).count(),
        "hr_count": CustomUser.objects.filter(is_active=True, role=HR).count(),
        "employee_count": CustomUser.objects.filter(is_active=True, role=EMPLOYEE).count(),
        "rooms_total": MeetingRoom.objects.count(),
        "rooms_available": MeetingRoom.objects.filter(is_available=True).count(),
        "bookings_today": RoomBooking.objects.filter(date=today)
        .select_related("room", "booked_by")
        .order_by("start_time"),
        "pending_leaves": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING).count(),
        "tasks": task_summary(Task.objects.all()),
        "department_stats": department_stats,
        "recent_users": CustomUser.objects.order_by("-date_joined")[:5],
    }
    return render(request, "office/admin_dashboard.html", context)


@role_required(HR)
def hr_dashboard(request):
    today = timezone.localdate()
    context = {
        "summary": today_office_summary(),
        "my_attendance": Attendance.objects.filter(user=request.user, date=today).first(),
        "missed_checkouts": missed_checkouts_for(request.user, today)[:5],
        "today_attendance": Attendance.objects.filter(date=today)
        .select_related("user")
        .order_by("check_in"),
        "pending_leaves": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING)
        .exclude(employee=request.user)
        .select_related("employee")
        .order_by("created_at")[:5],
        "pending_leave_count": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING)
        .exclude(employee=request.user)
        .count(),
        "tasks": task_summary(Task.objects.all()),
        "overdue_tasks": Task.objects.exclude(status=Task.Status.DONE)
        .filter(deadline__lt=today)
        .select_related("assigned_to")
        .order_by("deadline")[:5],
    }
    return render(request, "office/hr_dashboard.html", context)


@role_required(EMPLOYEE)
def employee_dashboard(request):
    today = timezone.localdate()
    user = request.user
    month_records = Attendance.objects.filter(
        user=user, date__year=today.year, date__month=today.month
    )
    my_tasks = Task.objects.filter(assigned_to=user)

    context = {
        "today": today,
        "my_attendance": Attendance.objects.filter(user=user, date=today).first(),
        "missed_checkouts": missed_checkouts_for(user, today)[:5],
        "month_present": month_records.filter(status=Attendance.Status.PRESENT).count(),
        "month_late": month_records.filter(status=Attendance.Status.LATE).count(),
        "tasks": task_summary(my_tasks),
        "open_tasks": my_tasks.exclude(status=Task.Status.DONE).order_by("deadline")[:5],
        "recent_leaves": LeaveRequest.objects.filter(employee=user)[:5],
        "upcoming_bookings": RoomBooking.objects.filter(booked_by=user, date__gte=today)
        .select_related("room")
        .order_by("date", "start_time")[:5],
    }
    return render(request, "office/employee_dashboard.html", context)


# ---------------------------------------------------------------------------
# Smart Attendance
# ---------------------------------------------------------------------------
@role_required(HR, EMPLOYEE)
@require_POST
def check_in_view(request):
    today = timezone.localdate()

    if Attendance.objects.filter(user=request.user, date=today).exists():
        messages.warning(request, "You have already checked in today.")
        return redirect_to_dashboard(request)

    missed = list(missed_checkouts_for(request.user, today)[:5])

    try:
        attendance = Attendance.objects.create(user=request.user, check_in=timezone.now())
    except IntegrityError:
        messages.warning(request, "You have already checked in today.")
        return redirect_to_dashboard(request)

    check_in_text = timezone.localtime(attendance.check_in).strftime("%I:%M %p")
    if attendance.status == Attendance.Status.LATE:
        messages.warning(
            request,
            f"Checked in at {check_in_text}. You are marked Late (office starts at "
            f"{Attendance.office_start_time().strftime('%I:%M %p')}).",
        )
    else:
        messages.success(request, f"Checked in at {check_in_text}. You are on time. Have a great day!")

    if missed:
        dates = ", ".join(record.date.strftime("%d %b %Y") for record in missed)
        messages.info(
            request,
            f"You forgot to check out on: {dates}. Those days are kept as missed check-outs.",
        )
    return redirect_to_dashboard(request)


@role_required(HR, EMPLOYEE)
@require_POST
def check_out_view(request):
    today = timezone.localdate()
    attendance = Attendance.objects.filter(user=request.user, date=today).first()

    if attendance is None:
        last_missed = missed_checkouts_for(request.user, today).first()
        if last_missed:
            messages.error(
                request,
                f"You have not checked in today. Your open record from "
                f"{last_missed.date.strftime('%d %b %Y')} is kept as a missed check-out. "
                f"Please check in for today first.",
            )
        else:
            messages.error(request, "You have not checked in today, so you cannot check out.")
        return redirect_to_dashboard(request)

    if attendance.check_out:
        check_out_text = timezone.localtime(attendance.check_out).strftime("%I:%M %p")
        messages.warning(request, f"You already checked out today at {check_out_text}.")
        return redirect_to_dashboard(request)

    attendance.check_out = timezone.now()
    attendance.save()
    check_out_text = timezone.localtime(attendance.check_out).strftime("%I:%M %p")
    messages.success(
        request,
        f"Checked out at {check_out_text}. You worked {attendance.duration_display} today.",
    )
    return redirect_to_dashboard(request)


@role_required(ADMIN, HR, EMPLOYEE)
def attendance_history_view(request):
    today = timezone.localdate()
    can_see_everyone = request.user.role in (ADMIN, HR)

    data = request.GET.copy()
    data.setdefault("month", str(today.month))
    data.setdefault("year", str(today.year))
    form = AttendanceFilterForm(data, show_employee=can_see_everyone)

    selected_employee = None
    if form.is_valid():
        month = form.cleaned_data["month"]
        year = form.cleaned_data["year"]
        if can_see_everyone:
            selected_employee = form.cleaned_data.get("employee")
    else:
        month, year = today.month, today.year

    records = Attendance.objects.filter(date__year=year, date__month=month).select_related("user")
    if not can_see_everyone:
        records = records.filter(user=request.user)
    elif selected_employee:
        records = records.filter(user=selected_employee)
    records = records.order_by("-date", "user__first_name", "user__username")

    total_seconds = 0
    missed_count = 0
    for record in records:
        if record.duration is not None:
            total_seconds += max(record.duration.total_seconds(), 0)
        elif record.date < today:
            missed_count += 1
    total_minutes = int(total_seconds // 60)

    context = {
        "form": form,
        "records": records,
        "today": today,
        "can_see_everyone": can_see_everyone,
        "period_label": f"{calendar.month_name[month]} {year}",
        "stats": {
            "total": records.count(),
            "present": records.filter(status=Attendance.Status.PRESENT).count(),
            "late": records.filter(status=Attendance.Status.LATE).count(),
            "missed_checkouts": missed_count,
            "total_hours": f"{total_minutes // 60}h {total_minutes % 60}m",
        },
    }
    return render(request, "office/attendance_history.html", context)


# ---------------------------------------------------------------------------
# Meeting rooms
# ---------------------------------------------------------------------------
@admin_required
@require_http_methods(["GET", "POST"])
def add_room_view(request):
    today = timezone.localdate()

    if request.method == "POST" and request.POST.get("action") == "toggle":
        room = get_object_or_404(MeetingRoom, pk=request.POST.get("room_id"))
        room.is_available = not room.is_available
        room.save(update_fields=["is_available"])
        state = "available" if room.is_available else "unavailable"
        messages.success(request, f"'{room.name}' is now {state}.")
        return redirect("add_room")

    form = MeetingRoomForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        room = form.save()
        messages.success(request, f"Meeting room '{room.name}' was added.")
        return redirect("add_room")

    rooms = MeetingRoom.objects.annotate(
        upcoming_bookings=Count("bookings", filter=Q(bookings__date__gte=today))
    ).order_by("name")
    return render(request, "office/room_booking.html", {
        "mode": "admin",
        "form": form,
        "rooms": rooms,
        "upcoming_bookings": RoomBooking.objects.filter(date__gte=today)
        .select_related("room", "booked_by")
        .order_by("date", "start_time")[:50],
    })


@role_required(HR, EMPLOYEE)
@require_http_methods(["GET", "POST"])
def book_room_view(request):
    today = timezone.localdate()

    if request.method == "POST" and request.POST.get("action") == "cancel":
        booking = get_object_or_404(
            RoomBooking, pk=request.POST.get("booking_id"), booked_by=request.user
        )
        if booking.date < today:
            messages.error(request, "You cannot cancel a booking from a past date.")
        else:
            booking.delete()
            messages.success(request, "Your booking was cancelled.")
        return redirect("book_room")

    form = RoomBookingForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        booking = form.save(commit=False)
        booking.booked_by = request.user
        try:
            with transaction.atomic():
                # Check the time slot again right before saving (no double booking).
                booking.full_clean()
                booking.save()
        except ValidationError as error:
            for message in error.messages:
                form.add_error(None, message)
        else:
            messages.success(
                request,
                f"'{booking.room.name}' is booked on {booking.date.strftime('%d %b %Y')} from "
                f"{booking.start_time.strftime('%I:%M %p')} to {booking.end_time.strftime('%I:%M %p')}.",
            )
            return redirect("book_room")

    return render(request, "office/room_booking.html", {
        "mode": "book",
        "form": form,
        "rooms": MeetingRoom.objects.filter(is_available=True).order_by("name"),
        "upcoming_bookings": RoomBooking.objects.filter(date__gte=today)
        .select_related("room", "booked_by")
        .order_by("date", "start_time")[:50],
        "my_bookings": RoomBooking.objects.filter(booked_by=request.user, date__gte=today)
        .select_related("room")
        .order_by("date", "start_time"),
    })


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
@role_required(ADMIN, HR, EMPLOYEE)
@require_http_methods(["GET", "POST"])
def manage_tasks_view(request):
    role = request.user.role
    form = None

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create" and role == HR:
            form = TaskForm(request.POST)
            if form.is_valid():
                task = form.save(commit=False)
                task.assigned_by = request.user
                task.save()
                messages.success(
                    request, f"Task '{task.title}' was assigned to {task.assigned_to}."
                )
                return redirect("manage_tasks")

        elif action == "delete" and role == HR:
            task = get_object_or_404(Task, pk=request.POST.get("task_id"))
            title = task.title
            task.delete()
            messages.success(request, f"Task '{title}' was deleted.")
            return redirect("manage_tasks")

        elif action == "update_status" and role == EMPLOYEE:
            task = get_object_or_404(Task, pk=request.POST.get("task_id"), assigned_to=request.user)
            status_form = TaskStatusForm(request.POST)
            if status_form.is_valid():
                task.status = status_form.cleaned_data["status"]
                task.save(update_fields=["status", "updated_at"])
                messages.success(
                    request, f"'{task.title}' is now {task.get_status_display()}."
                )
            else:
                messages.error(request, "Please choose a valid status.")
            return redirect("manage_tasks")

        else:
            messages.error(request, "You are not allowed to do that.")
            return redirect("manage_tasks")

    if role == HR and form is None:
        form = TaskForm()

    if role == EMPLOYEE:
        tasks = Task.objects.filter(assigned_to=request.user)
    else:
        tasks = Task.objects.all()

    status_filter = request.GET.get("status", "")
    if status_filter in Task.Status.values:
        tasks = tasks.filter(status=status_filter)
    elif status_filter == "OVERDUE":
        tasks = tasks.exclude(status=Task.Status.DONE).filter(deadline__lt=timezone.localdate())

    context = {
        "form": form,
        "tasks": tasks.select_related("assigned_to", "assigned_by").order_by("deadline"),
        "status_choices": Task.Status.choices,
        "status_filter": status_filter,
        "summary": task_summary(
            Task.objects.filter(assigned_to=request.user) if role == EMPLOYEE else Task.objects.all()
        ),
    }
    return render(request, "office/tasks.html", context)


# ---------------------------------------------------------------------------
# Leaves
# ---------------------------------------------------------------------------
@role_required(ADMIN, HR, EMPLOYEE)
@require_http_methods(["GET", "POST"])
def manage_leaves_view(request):
    role = request.user.role
    can_apply = role in (HR, EMPLOYEE)
    can_review = role in (HR, ADMIN)
    form = None

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "apply" and can_apply:
            form = LeaveRequestForm(request.POST, user=request.user)
            if form.is_valid():
                leave = form.save(commit=False)
                leave.employee = request.user
                leave.save()
                messages.success(
                    request,
                    f"Your {leave.get_leave_type_display().lower()} leave request for "
                    f"{leave.total_days} day(s) was sent to HR.",
                )
                return redirect("manage_leaves")

        elif action in ("approve", "reject") and can_review:
            with transaction.atomic():
                leave = get_object_or_404(
                    LeaveRequest.objects.select_for_update(),
                    pk=request.POST.get("leave_id"),
                )
                if leave.status != LeaveRequest.Status.PENDING:
                    messages.warning(request, "This leave request has already been reviewed.")
                elif leave.employee_id == request.user.id:
                    messages.error(request, "You cannot review your own leave request.")
                elif action == "reject":
                    leave.status = LeaveRequest.Status.REJECTED
                    leave.save(update_fields=["status"])
                    messages.info(request, f"Leave request from {leave.employee} was rejected.")
                else:
                    employee = CustomUser.objects.select_for_update().get(pk=leave.employee_id)
                    days = leave.total_days
                    if employee.leave_balance < days:
                        messages.error(
                            request,
                            f"{employee} has only {employee.leave_balance} day(s) left, but this "
                            f"request needs {days} day(s). Please reject it instead.",
                        )
                    else:
                        employee.leave_balance -= days
                        employee.save(update_fields=["leave_balance"])
                        leave.status = LeaveRequest.Status.APPROVED
                        leave.save(update_fields=["status"])
                        messages.success(
                            request,
                            f"Approved {days} day(s) for {employee}. "
                            f"New balance: {employee.leave_balance} day(s).",
                        )
            return redirect("manage_leaves")

        else:
            messages.error(request, "You are not allowed to do that.")
            return redirect("manage_leaves")

    if can_apply and form is None:
        form = LeaveRequestForm(user=request.user)

    status_filter = request.GET.get("status", "")
    all_leaves = LeaveRequest.objects.select_related("employee")
    if status_filter in LeaveRequest.Status.values:
        all_leaves = all_leaves.filter(status=status_filter)

    context = {
        "form": form,
        "can_apply": can_apply,
        "can_review": can_review,
        "my_leaves": LeaveRequest.objects.filter(employee=request.user) if can_apply else [],
        "pending_reviews": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING)
        .exclude(employee=request.user)
        .select_related("employee")
        .order_by("created_at")
        if can_review
        else [],
        "all_leaves": all_leaves.order_by("-created_at") if can_review else [],
        "status_choices": LeaveRequest.Status.choices,
        "status_filter": status_filter,
    }
    return render(request, "office/leaves.html", context)
