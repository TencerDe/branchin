
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .forms import AccountChangeForm, AccountCreationForm
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    model = User

    form = AccountChangeForm
    add_form = AccountCreationForm

    list_display = (
        "email",
        "full_name",
        "is_active",
        "is_verified",
        "is_staff",
    )

    list_filter = (
        "is_active",
        "is_verified",
        "is_staff",
    )

    search_fields = (
        "email",
        "full_name",
    )

    ordering = ("email",)

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "last_login",
    )

    fieldsets = (
        ("Account Information", {
            "fields": ("id", "email", "full_name", "password")
        }),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_verified",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Timestamps", {
            "fields": ("last_login", "created_at", "updated_at")
        }),
    )

    add_fieldsets = (
        ("Create Account", {
            "classes": ("wide",),
            "fields": (
                "email",
                "full_name",
                "password1",
                "password2",
                "is_active",
                "is_verified",
                "is_staff",
                "is_superuser",
            ),
        }),
    )

    filter_horizontal = ("groups", "user_permissions")
