from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Organization, OrganizationEvent, PlanPackage, User


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "plan", "status", "onboarding_completed", "created_at")
    list_filter = ("plan", "status")
    search_fields = ("name", "website")


@admin.register(OrganizationEvent)
class OrganizationEventAdmin(admin.ModelAdmin):
    list_display = ("organization", "action", "summary", "actor", "created_at")
    search_fields = ("summary", "organization__name")


@admin.register(PlanPackage)
class PlanPackageAdmin(admin.ModelAdmin):
    list_display = ("key", "name", "price_label", "daily_send_cap", "weekly_scrape_cap", "mail", "scrape", "ai", "team")


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("email", "username", "role", "organization", "is_staff", "recipient_cooldown_days")
    fieldsets = UserAdmin.fieldsets + (
        (
            "Campaign settings",
            {
                "fields": ("recipient_cooldown_days",),
                "description": (
                    "Same recipient is not emailed again by this account within "
                    "this many days. Set 0 to disable the cooldown."
                ),
            },
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Campaign settings", {"fields": ("recipient_cooldown_days",)}),
    )
