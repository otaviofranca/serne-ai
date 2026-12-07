from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "full_name", "email", "date_joined", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("Perfil", {"fields": ("full_name", "avatar", "bio")}),
    )
