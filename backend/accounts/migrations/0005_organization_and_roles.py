from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def backfill_organizations(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Organization = apps.get_model("accounts", "Organization")
    for user in User.objects.filter(organization__isnull=True):
        org = Organization.objects.create(
            name=user.company_name or user.email,
            address=user.company_address or "",
            plan="professional",
            requested_plan="professional",
            status="active",
            onboarding_completed=True,
        )
        user.organization_id = org.id
        user.role = "admin"
        user.save(update_fields=["organization", "role"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_user_bounce_alert_threshold_user_bounce_auto_pause_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="Organization",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, default="", max_length=255)),
                ("website", models.CharField(blank=True, default="", max_length=255)),
                ("phone", models.CharField(blank=True, default="", max_length=50)),
                ("address", models.TextField(blank=True, default="")),
                ("country", models.CharField(blank=True, default="", max_length=100)),
                ("use_case", models.TextField(blank=True, default="")),
                ("expected_monthly_volume", models.PositiveIntegerField(blank=True, null=True)),
                ("requested_plan", models.CharField(choices=[("basic", "Basic"), ("standard", "Standard"), ("professional", "Professional"), ("enterprise", "Enterprise")], default="basic", max_length=20)),
                ("plan", models.CharField(choices=[("basic", "Basic"), ("standard", "Standard"), ("professional", "Professional"), ("enterprise", "Enterprise")], default="basic", max_length=20)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("active", "Active"), ("suspended", "Suspended")], default="pending", max_length=20)),
                ("onboarding_completed", models.BooleanField(default=False)),
                ("custom_limits", models.JSONField(blank=True, default=dict)),
                ("weekly_scrape_used", models.PositiveIntegerField(default=0)),
                ("scrape_week_start", models.DateField(blank=True, null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="approved_organizations", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "organizations",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddField(
            model_name="user",
            name="role",
            field=models.CharField(choices=[("super_admin", "Super Admin"), ("admin", "Admin"), ("member", "Member")], default="admin", max_length=20),
        ),
        migrations.AddField(
            model_name="user",
            name="organization",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="members", to="accounts.organization"),
        ),
        migrations.RunPython(backfill_organizations, migrations.RunPython.noop),
    ]
