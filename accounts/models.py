from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models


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
    leave_balance = models.PositiveIntegerField(default=15)

    objects = CustomUserManager()

    class Meta:
        ordering = ["first_name", "last_name", "username"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        full_name = self.get_full_name()
        return f"{full_name} ({self.username})" if full_name else self.username

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_hr(self):
        return self.role == self.Role.HR

    @property
    def is_employee(self):
        return self.role == self.Role.EMPLOYEE
