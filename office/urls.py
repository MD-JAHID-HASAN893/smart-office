from django.urls import path

from . import views
from .ai import views_ai

urlpatterns = [
    # Dashboards
    path("dashboard/admin/", views.admin_dashboard, name="admin_dashboard"),
    path("dashboard/hr/", views.hr_dashboard, name="hr_dashboard"),
    path("dashboard/employee/", views.employee_dashboard, name="employee_dashboard"),
    # Attendance
    path("attendance/check-in/", views.check_in_view, name="check_in"),
    path("attendance/check-out/", views.check_out_view, name="check_out"),
    path("attendance/history/", views.attendance_history_view, name="attendance_history"),
    # Meeting rooms
    path("rooms/add/", views.add_room_view, name="add_room"),
    path("rooms/book/", views.book_room_view, name="book_room"),
    # Tasks and leaves
    path("tasks/", views.manage_tasks_view, name="manage_tasks"),
    path("leaves/", views.manage_leaves_view, name="manage_leaves"),
    # AI endpoints (POST, JSON)
    path("ai/task-draft/", views_ai.task_draft_view, name="ai_task_draft"),
    path("ai/leave-letter/", views_ai.leave_letter_view, name="ai_leave_letter"),
    path("ai/daily-insight/", views_ai.daily_insight_view, name="ai_daily_insight"),
]
