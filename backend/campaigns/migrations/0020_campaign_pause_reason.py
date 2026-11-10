from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("campaigns", "0019_trackedclick_campaign_enable_intent_followup_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="pause_reason",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
    ]
