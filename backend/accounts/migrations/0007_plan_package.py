from django.db import migrations, models


def seed_packages(apps, schema_editor):
    PlanPackage = apps.get_model("accounts", "PlanPackage")
    rows = [
        ("basic", "Basic", "Mail only", "Upload contacts and send. 100 emails a day. No scraping and no AI.", True, False, False, False, 100, 0),
        ("standard", "Standard", "Mail + scrape", "Mail plus weekly scraping. 300 emails a day and 200 scraped contacts a week.", True, True, False, False, 300, 200),
        ("professional", "Professional", "Mail, scrape, AI", "Mail, scraping, and AI. 1,000 emails a day and 2,000 scraped contacts a week.", True, True, True, False, 1000, 2000),
        ("enterprise", "Enterprise", "Custom", "Everything in Professional, with team seats. Default cap is 5,000 emails a day.", True, True, True, True, 5000, 10000),
    ]
    for key, name, price, summary, mail, scrape, ai, team, daily, weekly in rows:
        PlanPackage.objects.get_or_create(
            key=key,
            defaults={
                "name": name,
                "price_label": price,
                "summary": summary,
                "mail": mail,
                "scrape": scrape,
                "ai": ai,
                "team": team,
                "daily_send_cap": daily,
                "weekly_scrape_cap": weekly,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_organization_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="PlanPackage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(max_length=20, unique=True)),
                ("name", models.CharField(max_length=40)),
                ("price_label", models.CharField(blank=True, default="", max_length=80)),
                ("summary", models.CharField(blank=True, default="", max_length=240)),
                ("mail", models.BooleanField(default=True)),
                ("scrape", models.BooleanField(default=False)),
                ("ai", models.BooleanField(default=False)),
                ("team", models.BooleanField(default=False)),
                ("daily_send_cap", models.PositiveIntegerField(default=0)),
                ("weekly_scrape_cap", models.PositiveIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "plan_packages", "ordering": ["id"]},
        ),
        migrations.RunPython(seed_packages, migrations.RunPython.noop),
    ]
