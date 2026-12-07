from django.contrib import admin

from .models import (
    AIRequestLog,
    Attendance,
    LeaveRequest,
    MeetingRoom,
    RoomBooking,
    Task,
)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "check_in", "check_out", "status", "duration_display")
    list_filter = ("status", "date", "user__department")
    search_fields = ("user__username", "user__first_name", "user__last_name")
    date_hierarchy = "date"
    readonly_fields = ("date", "status")

    @admin.display(description="Duration")
    def duration_display(self, obj):
        return obj.duration_display


@admin.register(MeetingRoom)
class MeetingRoomAdmin(admin.ModelAdmin):
    list_display = ("name", "capacity", "is_available")
    list_filter = ("is_available",)
    search_fields = ("name",)


@admin.register(RoomBooking)
class RoomBookingAdmin(admin.ModelAdmin):
    list_display = ("room", "booked_by", "date", "start_time", "end_time", "purpose")
    list_filter = ("room", "date")
    search_fields = ("purpose", "room__name", "booked_by__username")
    date_hierarchy = "date"


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "assigned_to", "assigned_by", "deadline", "status", "is_overdue")
    list_filter = ("status", "deadline", "assigned_to__department")
    search_fields = ("title", "description", "assigned_to__username")
    date_hierarchy = "deadline"

    @admin.display(boolean=True, description="Overdue")
    def is_overdue(self, obj):
        return obj.is_overdue


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "leave_type",
        "start_date",
        "end_date",
        "total_days",
        "status",
        "created_at",
    )
    list_filter = ("status", "leave_type", "employee__department")
    search_fields = ("employee__username", "employee__first_name", "reason")
    date_hierarchy = "start_date"

    @admin.display(description="Days")
    def total_days(self, obj):
        return obj.total_days


@admin.register(AIRequestLog)
class AIRequestLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "user",
        "feature",
        "model_name",
        "prompt_version",
        "latency_ms",
        "success",
    )
    list_filter = ("feature", "success", "model_name", "prompt_version")
    search_fields = ("user__username", "error_message")
    readonly_fields = (
        "user",
        "feature",
        "prompt_version",
        "model_name",
        "latency_ms",
        "success",
        "error_message",
        "created_at",
    )

    def has_add_permission(self, request):
        return False
