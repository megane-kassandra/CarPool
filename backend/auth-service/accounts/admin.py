from django.contrib import admin
from .models import AuthUser


@admin.register(AuthUser)
class AuthUserAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "phone_number",
        "account_type",
        "individual_role",
        "phone_verified",
        "is_active",
        "is_staff",
        "date_joined",
    )

    list_filter = (
        "account_type",
        "individual_role",
        "phone_verified",
        "is_active",
        "is_staff",
    )

    search_fields = ("phone_number",)

    ordering = ("-date_joined",)

    readonly_fields = (
        "id",
        "last_login",
        "date_joined",
    )
