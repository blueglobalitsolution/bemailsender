from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class Organization(models.Model):
    PLAN_CHOICES = [
        ("basic", "Basic"),
        ("standard", "Standard"),
        ("professional", "Professional"),
        ("enterprise", "Enterprise"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("active", "Active"),
        ("suspended", "Suspended"),
        ("rejected", "Rejected"),
    ]

    name = models.CharField(max_length=255, blank=True, default="")
    website = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    address = models.TextField(blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")
    use_case = models.TextField(blank=True, default="")
    expected_monthly_volume = models.PositiveIntegerField(null=True, blank=True)
    requested_plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default="basic")
    plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default="basic")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    onboarding_completed = models.BooleanField(default=False)
    custom_limits = models.JSONField(default=dict, blank=True)
    weekly_scrape_used = models.PositiveIntegerField(default=0)
    scrape_week_start = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_organizations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organizations"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name or f"Organization {self.pk}"


class OrganizationEvent(models.Model):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="organization_events",
    )
    action = models.CharField(max_length=40)
    summary = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "organization_events"
        ordering = ["-created_at"]

    def __str__(self):
        return self.summary


class PlanPackage(models.Model):
    key = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=40)
    price_label = models.CharField(max_length=80, blank=True, default="")
    summary = models.CharField(max_length=240, blank=True, default="")
    mail = models.BooleanField(default=True)
    scrape = models.BooleanField(default=False)
    ai = models.BooleanField(default=False)
    team = models.BooleanField(default=False)
    daily_send_cap = models.PositiveIntegerField(default=0)
    weekly_scrape_cap = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plan_packages"
        ordering = ["id"]

    def as_caps(self):
        return {
            "mail": self.mail,
            "scrape": self.scrape,
            "ai": self.ai,
            "team": self.team,
            "daily_send_cap": self.daily_send_cap,
            "weekly_scrape_cap": self.weekly_scrape_cap,
        }

    def __str__(self):
        return self.name


class PlatformAISetting(models.Model):
    model = models.CharField(max_length=150, default="auto")
    variant = models.CharField(max_length=60, default="standard")
    temperature = models.FloatField(default=0.7)
    custom_instructions = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platform_ai_settings"

    @classmethod
    def get_settings(cls):
        obj, _ = cls.objects.get_or_create(id=1)
        return obj

    def __str__(self):
        return f"AI Setting ({self.model} / {self.variant})"


class User(AbstractUser):
    ROLE_CHOICES = [
        ("super_admin", "Super Admin"),
        ("admin", "Admin"),
        ("member", "Member"),
    ]

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="admin")
    organization = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="members",
    )
    company_name = models.CharField(max_length=255, blank=True, default="")
    
    # Global Sending & Deliverability Safeguards
    # Recipient Cooldown Period (Days): Set to 0 to disable
    recipient_cooldown_days = models.PositiveIntegerField(default=30)
    # Business Hours / Sending Windows
    # List of active day indices [0=Sun, 1=Mon, 2=Tue, 3=Wed, 4=Thu, 5=Fri, 6=Sat]
    schedule_days = models.JSONField(default=list, blank=True)
    schedule_start_time = models.TimeField(null=True, blank=True)
    schedule_end_time = models.TimeField(null=True, blank=True)

    # Compliance & Default Unsubscribe Footer
    global_unsubscribe_text = models.TextField(
        blank=True,
        default="If you'd rather not hear from us, click here to unsubscribe.",
    )
    company_address = models.TextField(blank=True, default="")
    enforce_one_click_unsub = models.BooleanField(default=True)

    # Notifications & Alerts
    bounce_alert_threshold = models.FloatField(default=5.0)
    bounce_auto_pause = models.BooleanField(default=True)

    # AI Engine & OpenCode Configuration
    ai_model = models.CharField(max_length=150, default="auto", blank=True)
    ai_variant = models.CharField(max_length=60, default="standard", blank=True)
    ai_temperature = models.FloatField(default=0.7, blank=True)
    ai_custom_instructions = models.TextField(blank=True, default="")

    # Session & Security
    jwt_token_version = models.PositiveIntegerField(default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        db_table = "users"

