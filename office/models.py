from datetime import time

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attendances",
    )
    date = models.DateField(default=timezone.localdate)
    check_in = models.DateTimeField(default=timezone.now)
    check_out = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PRESENT,
    )

    class Meta:
        unique_together = ("user", "date")
        ordering = ["-date", "-check_in"]
        verbose_name = "Attendance"
        verbose_name_plural = "Attendance"

    def __str__(self):
        return f"{self.user} - {self.date} ({self.get_status_display()})"

    @staticmethod
    def office_start_time():
        """Office start time in Asia/Dhaka. Checking in after this is Late."""
        return time(
            getattr(settings, "OFFICE_START_HOUR", 9),
            getattr(settings, "OFFICE_START_MINUTE", 30),
        )

    def calculate_status(self):
        local_check_in = timezone.localtime(self.check_in).time()
        if local_check_in > self.office_start_time():
            return self.Status.LATE
        return self.Status.PRESENT

    def clean(self):
        if self.check_in and self.check_out and self.check_out <= self.check_in:
            raise ValidationError({"check_out": "Check-out time must be after check-in time."})

    def save(self, *args, **kwargs):
        if self.check_in:
            self.date = timezone.localtime(self.check_in).date()
            self.status = self.calculate_status()
        super().save(*args, **kwargs)

    @property
    def duration(self):
        """Time worked as a timedelta, or None if the user has not checked out yet."""
        if self.check_in and self.check_out:
            return self.check_out - self.check_in
        return None

    @property
    def duration_hours(self):
        """Time worked in hours (for example 8.25), or None if not checked out."""
        if self.duration is None:
            return None
        return round(max(self.duration.total_seconds(), 0) / 3600, 2)

    @property
    def duration_display(self):
        """Time worked as text, for example '8h 15m'."""
        if self.duration is None:
            return "-"
        total_minutes = int(max(self.duration.total_seconds(), 0) // 60)
        hours, minutes = divmod(total_minutes, 60)
        return f"{hours}h {minutes}m"


class MeetingRoom(models.Model):
    name = models.CharField(max_length=100, unique=True)
    capacity = models.PositiveIntegerField(default=6)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} (capacity {self.capacity})"


class RoomBooking(models.Model):
    room = models.ForeignKey(
        MeetingRoom,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="room_bookings",
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    purpose = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "start_time"]

    def __str__(self):
        return (
            f"{self.room.name} | {self.date} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M} | {self.purpose}"
        )

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be after start time."})

        if self.room_id and self.date and self.start_time and self.end_time:
            overlapping = RoomBooking.objects.filter(
                room_id=self.room_id,
                date=self.date,
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            if overlapping.exists():
                raise ValidationError("This room is already booked during the selected time.")


class Task(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In-Progress"
        DONE = "DONE", "Done"

    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    deadline = models.DateField()
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["deadline", "-created_at"]

    def __str__(self):
        return f"{self.title} -> {self.assigned_to}"

    @property
    def is_overdue(self):
        return self.status != self.Status.DONE and self.deadline < timezone.localdate()


class LeaveRequest(models.Model):
    class LeaveType(models.TextChoices):
        SICK = "SICK", "Sick"
        CASUAL = "CASUAL", "Casual"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="leave_requests",
    )
    leave_type = models.CharField(
        max_length=10,
        choices=LeaveType.choices,
        default=LeaveType.CASUAL,
    )
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.employee} - {self.get_leave_type_display()} "
            f"({self.start_date} to {self.end_date})"
        )

    @property
    def total_days(self):
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return 0

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})


class AIRequestLog(models.Model):
    class Feature(models.TextChoices):
        TASK_DRAFT = "TASK_DRAFT", "Task Description & Checklist"
        LEAVE_LETTER = "LEAVE_LETTER", "Formal Leave Application"
        DAILY_INSIGHT = "DAILY_INSIGHT", "Daily Office Insight"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_requests",
    )
    feature = models.CharField(max_length=20, choices=Feature.choices)
    prompt_version = models.CharField(max_length=20, default="v1")
    model_name = models.CharField(max_length=100)
    latency_ms = models.PositiveIntegerField(default=0)
    success = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "AI Request Log"
        verbose_name_plural = "AI Request Logs"

    def __str__(self):
        result = "OK" if self.success else "FAILED"
        return f"{self.get_feature_display()} | {self.model_name} | {result} | {self.latency_ms} ms"
