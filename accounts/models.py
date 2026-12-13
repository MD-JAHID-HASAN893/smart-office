from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models
from django.utils import timezone

# Every user gets this many leave days at the start of each year.
ANNUAL_LEAVE_DAYS = 15


def current_year():
    """Used as the default for leave_balance_year (a new user starts in this year)."""
    return timezone.localdate().year


class CustomUserManager(DjangoUserManager):
    """
    User manager that makes sure every superuser created with
    `python manage.py createsuperuser` gets the ADMIN role.
    """

    def create_user(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", CustomUser.Role.EMPLOYEE)
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields["role"] = CustomUser.Role.ADMIN
        extra_fields.setdefault("department", CustomUser.Department.HR_ADMIN)
        extra_fields.setdefault("designation", "System Administrator")
        return super().create_superuser(username, email, password, **extra_fields)


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        HR = "HR", "HR"
        EMPLOYEE = "EMPLOYEE", "Employee"

    class Department(models.TextChoices):
        IT = "IT", "IT"
        HR_ADMIN = "HR_ADMIN", "HR & Admin"
        MARKETING = "MARKETING", "Marketing"
        FINANCE = "FINANCE", "Finance"
        OPERATIONS = "OPERATIONS", "Operations"

    class BloodGroup(models.TextChoices):
        A_POS = "A+", "A+"
        A_NEG = "A-", "A-"
        B_POS = "B+", "B+"
        B_NEG = "B-", "B-"
        AB_POS = "AB+", "AB+"
        AB_NEG = "AB-", "AB-"
        O_POS = "O+", "O+"
        O_NEG = "O-", "O-"

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.EMPLOYEE,
    )
    department = models.CharField(
        max_length=20,
        choices=Department.choices,
        blank=True,
    )
    designation = models.CharField(max_length=100, blank=True)
    leave_balance = models.PositiveIntegerField(default=ANNUAL_LEAVE_DAYS)
    # The year leave_balance belongs to. When a new year starts, the balance
    # goes back to ANNUAL_LEAVE_DAYS (see accounts/leave_reset.py).
    leave_balance_year = models.PositiveIntegerField(default=current_year, editable=False)

    # Profile page details (the user can edit these himself)
    phone = models.CharField(max_length=20, blank=True)
    bio = models.CharField(max_length=255, blank=True)
    photo = models.ImageField(upload_to="profile_photos/", blank=True)
    blood_group = models.CharField(max_length=3, choices=BloodGroup.choices, blank=True)

    objects = CustomUserManager()

    class Meta:
        ordering = ["first_name", "last_name", "username"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        full_name = self.get_full_name()
        return f"{full_name} ({self.username})" if full_name else self.username

    @property
    def initials(self):
        """Two letters for the round avatar when there is no photo, e.g. "JH"."""
        first = (self.first_name or self.username or "?")[:1]
        last = (self.last_name or "")[:1]
        return (first + last).upper()

    @property
    def profile_completion(self):
        """How much of the profile is filled in, as a percentage (0-100)."""
        items = [self.photo, self.phone, self.blood_group, self.bio]
        filled = sum(1 for item in items if item)
        return round(filled * 100 / len(items))

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_hr(self):
        return self.role == self.Role.HR

    @property
    def is_employee(self):
        return self.role == self.Role.EMPLOYEE
