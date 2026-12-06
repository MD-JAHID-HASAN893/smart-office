from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserCreationForm,
)

from .models import CustomUser

INPUT_CLASSES = (
    "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 "
    "shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
)
CHECKBOX_CLASSES = "h-4 w-4 rounded border-slate-300 text-indigo-600"


class TailwindFormMixin:
    """Adds Tailwind CSS classes to every field of a form."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = CHECKBOX_CLASSES
            else:
                field.widget.attrs["class"] = INPUT_CLASSES


class LoginForm(TailwindFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["placeholder"] = "Enter your username"
        self.fields["password"].widget.attrs["placeholder"] = "Enter your password"


class AddUserForm(TailwindFormMixin, UserCreationForm):
    """Used by the Admin to create HR and Employee accounts."""

    role = forms.ChoiceField(
        choices=[
            (CustomUser.Role.HR, "HR"),
            (CustomUser.Role.EMPLOYEE, "Employee"),
        ],
        initial=CustomUser.Role.EMPLOYEE,
    )
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    department = forms.ChoiceField(choices=CustomUser.Department.choices)
    designation = forms.CharField(max_length=100)

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "department",
            "designation",
            "leave_balance",
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with this email already exists.")
        return email


class ChangePasswordForm(TailwindFormMixin, PasswordChangeForm):
    pass
