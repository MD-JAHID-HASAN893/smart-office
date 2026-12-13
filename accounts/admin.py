from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    model = CustomUser

    readonly_fields = ("leave_balance_year",)

    list_display = (
        "username",
        "get_full_name",
        "email",
        "role",
        "department",
        "designation",
        "leave_balance",
        "is_active",
    )
    list_filter = ("role", "department", "is_active", "is_staff")
    search_fields = ("username", "first_name", "last_name", "email", "designation")
    ordering = ("username",)

    fieldsets = UserAdmin.fieldsets + (
        (
            "Office Information",
            {"fields": ("role", "department", "designation", "leave_balance", "leave_balance_year")},
        ),
        ("Profile", {"fields": ("photo", "phone", "blood_group", "bio")}),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Office Information",
            {
                "classes": ("wide",),
                "fields": (
                    "first_name",
                    "last_name",
                    "email",
                    "role",
                    "department",
                    "designation",
                    "leave_balance",
                ),
            },
        ),
    )

    @admin.display(description="Full name")
    def get_full_name(self, obj):
        return obj.get_full_name()
