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


MAX_PHOTO_SIZE = 2 * 1024 * 1024  # 2 MB


class ProfileForm(TailwindFormMixin, forms.ModelForm):
    """Lets a logged-in user edit his own profile details and photo."""

    remove_photo = forms.BooleanField(required=False, label="Remove current photo")

    class Meta:
        model = CustomUser
        fields = (
            "photo",
            "first_name",
            "last_name",
            "phone",
            "blood_group",
            "bio",
        )
        labels = {
            "photo": "Profile photo",
            "phone": "Phone",
            "blood_group": "Blood group",
            "bio": "Bio",
        }
        widgets = {
            "photo": forms.FileInput(attrs={"accept": "image/*"}),
            "bio": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["phone"].widget.attrs["placeholder"] = "e.g. 01712345678"
        self.fields["bio"].widget.attrs["placeholder"] = "A short line about you"
        self.fields["blood_group"].choices = [("", "Select")] + list(CustomUser.BloodGroup.choices)
        # The photo input is hidden and opened by a nice button in the template
        self.fields["photo"].widget.attrs["class"] = "hidden"
        self.fields["photo"].widget.attrs["id"] = "id_photo"

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size") and photo.size > MAX_PHOTO_SIZE:
            raise forms.ValidationError("Photo is too big. Please choose an image under 2 MB.")
        return photo


class PhotoForm(forms.ModelForm):
    """Used by the camera button on the profile page (photo only)."""

    class Meta:
        model = CustomUser
        fields = ("photo",)

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if not photo:
            raise forms.ValidationError("Please choose a photo.")
        if hasattr(photo, "size") and photo.size > MAX_PHOTO_SIZE:
            raise forms.ValidationError("Photo is too big. Please choose an image under 2 MB.")
        return photo
