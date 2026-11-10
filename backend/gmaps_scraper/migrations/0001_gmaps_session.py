from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="GmapsSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("session_id", models.CharField(max_length=16, unique=True)),
                ("query", models.CharField(blank=True, default="", max_length=500)),
                ("target_count", models.PositiveIntegerField(default=50)),
                ("is_active", models.BooleanField(default=True)),
                ("leads", models.JSONField(blank=True, default=list)),
                ("seen_names", models.JSONField(blank=True, default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "gmaps_sessions"},
        ),
    ]
