import calendar

from django import forms
from django.utils import timezone

from accounts.forms import TailwindFormMixin
from accounts.models import CustomUser

from .models import LeaveRequest, MeetingRoom, RoomBooking, Task


class AttendanceFilterForm(TailwindFormMixin, forms.Form):
    month = forms.TypedChoiceField(
        coerce=int,
        choices=[(number, calendar.month_name[number]) for number in range(1, 13)],
    )
    year = forms.TypedChoiceField(coerce=int, choices=[])
    employee = forms.ModelChoiceField(
        queryset=CustomUser.objects.none(),
        required=False,
        empty_label="All staff",
    )

    def __init__(self, *args, show_employee=False, **kwargs):
        super().__init__(*args, **kwargs)
        this_year = timezone.localdate().year
        self.fields["year"].choices = [
            (year, year) for year in range(this_year - 3, this_year + 1)
        ]
        if show_employee:
            self.fields["employee"].queryset = CustomUser.objects.filter(
                is_active=True,
                role__in=[CustomUser.Role.HR, CustomUser.Role.EMPLOYEE],
            ).order_by("first_name", "username")
        else:
            del self.fields["employee"]


class MeetingRoomForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = MeetingRoom
        fields = ["name", "capacity", "is_available"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Conference Room A"}),
        }


class RoomBookingForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = RoomBooking
        fields = ["room", "date", "start_time", "end_time", "purpose"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "purpose": forms.TextInput(attrs={"placeholder": "e.g. Weekly team meeting"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = MeetingRoom.objects.filter(is_available=True)
        self.fields["room"].empty_label = "Select a room"

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get("date")
        start_time = cleaned_data.get("start_time")
        now = timezone.localtime()

        if date and date < now.date():
            self.add_error("date", "You cannot book a room for a past date.")
        elif date and start_time and date == now.date() and start_time <= now.time():
            self.add_error("start_time", "The start time has already passed today.")
        return cleaned_data


class TaskForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "assigned_to", "deadline", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Prepare Q4 marketing report"}),
            "deadline": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = CustomUser.objects.filter(
            is_active=True,
            role=CustomUser.Role.EMPLOYEE,
        ).order_by("first_name", "username")
        self.fields["assigned_to"].empty_label = "Select an employee"

    def clean_title(self):
        return " ".join(self.cleaned_data["title"].split())

    def clean_deadline(self):
        deadline = self.cleaned_data["deadline"]
        if deadline < timezone.localdate():
            raise forms.ValidationError("The deadline cannot be in the past.")
        return deadline


class TaskStatusForm(TailwindFormMixin, forms.Form):
    status = forms.ChoiceField(choices=Task.Status.choices)


class LeaveRequestForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = LeaveRequest
        fields = ["leave_type", "start_date", "end_date", "reason"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "reason": forms.Textarea(
                attrs={"rows": 6, "placeholder": "Write the reason for your leave"}
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()
        if len(reason) < 5:
            raise forms.ValidationError("Please write a short reason (at least 5 characters).")
        if len(reason) > 3000:
            raise forms.ValidationError("The reason is too long (maximum 3000 characters).")
        return reason

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if not start_date or not end_date:
            return cleaned_data

        if start_date < timezone.localdate():
            self.add_error("start_date", "The start date cannot be in the past.")
            return cleaned_data
        if end_date < start_date:
            self.add_error("end_date", "The end date cannot be before the start date.")
            return cleaned_data

        days = (end_date - start_date).days + 1
        if self.user is not None:
            if days > self.user.leave_balance:
                raise forms.ValidationError(
                    f"You asked for {days} day(s), but your leave balance is only "
                    f"{self.user.leave_balance} day(s)."
                )
            overlapping = LeaveRequest.objects.filter(
                employee=self.user,
                status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
                start_date__lte=end_date,
                end_date__gte=start_date,
            )
            if overlapping.exists():
                raise forms.ValidationError(
                    "You already have a pending or approved leave request for these dates."
                )
        return cleaned_data
